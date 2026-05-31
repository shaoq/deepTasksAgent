"""Run creation and lifecycle management service.

Creates execution runs from approved plans, manages run state transitions,
and coordinates with the scheduler for DAG-based task execution.
"""

import uuid
from datetime import datetime

from deeptasks.schemas.enums import (
    EventType,
    PlanStatus,
    RunStatus,
    StepStatus,
)
from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore
from deeptasks.storage.repositories import RunRepository, StepRepository


class RunCreationError(Exception):
    """Raised when a run cannot be created from a plan."""


class RunStateError(Exception):
    """Raised when a state transition is invalid for the current run status."""


class RunService:
    """Service for creating and managing execution runs."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._event_store = SQLiteEventStore(db)
        self._runs = RunRepository(db)
        self._steps = StepRepository(db)

    async def create_run_from_plan(self, plan_id: str) -> dict:
        """Create one plan-level run and initialize one step per task.

        Args:
            plan_id: The plan to create runs from.

        Returns:
            A dict with the run ID and initialized step records.

        Raises:
            RunCreationError: If the plan is not approved or active, or not found.
        """
        cursor = await self._db.conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,))
        plan_row = await cursor.fetchone()
        if not plan_row:
            raise RunCreationError(f"Plan {plan_id} not found")

        plan_data = dict(plan_row)
        status = plan_data.get("status", "")
        if status not in (PlanStatus.ACTIVE.value,):
            raise RunCreationError(f"Plan status is '{status}', must be 'active' to create runs")

        cursor = await self._db.conn.execute(
            "SELECT * FROM tasks WHERE plan_id = ? ORDER BY sort_order",
            (plan_id,),
        )
        task_rows = await cursor.fetchall()
        if not task_rows:
            raise RunCreationError(f"Plan {plan_id} has no tasks")

        now = datetime.now().isoformat()
        run_id = str(uuid.uuid4())
        primary_task_id = dict(task_rows[0])["id"]

        await self._runs.create(
            {
                "id": run_id,
                "plan_id": plan_id,
                "task_id": primary_task_id,
                "status": RunStatus.QUEUED.value,
                "created_at": now,
            }
        )

        step_records: list[dict] = []
        for task_row in task_rows:
            task_data = dict(task_row)
            step_id = str(uuid.uuid4())
            step = {
                "id": step_id,
                "run_id": run_id,
                "task_id": task_data["id"],
                "executor_type": "default",
                "executor_name": "default",
                "description": f"Execute task: {task_data.get('title', '')}",
                "status": StepStatus.PENDING.value,
                "attempt": 0,
                "created_at": now,
            }
            await self._steps.create(step)
            step_records.append(
                {
                    "step_id": step_id,
                    "task_id": task_data["id"],
                    "status": StepStatus.PENDING.value,
                    "created_at": now,
                }
            )

        await self._event_store.append(
            run_id=run_id,
            event_type=EventType.PROGRESS.value,
            payload={
                "message": "Run created from plan",
                "plan_id": plan_id,
                "step_count": len(step_records),
            },
        )

        await self._db.conn.commit()

        return {
            "run_id": run_id,
            "plan_id": plan_id,
            "task_id": primary_task_id,
            "status": RunStatus.QUEUED.value,
            "steps": step_records,
            "runs": [
                {
                    "run_id": run_id,
                    "plan_id": plan_id,
                    "task_id": primary_task_id,
                    "status": RunStatus.QUEUED.value,
                    "created_at": now,
                }
            ],
            "primary_run_id": run_id,
            "created_at": now,
        }

    async def get_run(self, run_id: str) -> dict | None:
        """Retrieve a run by ID with its steps."""
        run_data = await self._runs.find_by_id(run_id)
        if not run_data:
            return None

        run_data["steps"] = await self._steps.find_by_run(run_id)

        return run_data

    async def list_runs_by_plan(self, plan_id: str) -> list[dict]:
        """List all plan-level runs for a plan."""
        return await self._runs.find_by_plan(plan_id)

    async def transition_run(self, run_id: str, new_status: RunStatus) -> dict | None:
        """Transition a run to a new status with validation.

        Args:
            run_id: The run to transition.
            new_status: The target status.

        Returns:
            Updated run dict, or None if run not found.

        Raises:
            RunStateError: If the transition is invalid.
        """
        run_data = await self._runs.find_by_id(run_id)
        if not run_data:
            return None

        current = RunStatus(run_data["status"])

        self._validate_transition(current, new_status)

        now = datetime.now().isoformat()
        updates: dict = {"status": new_status.value, "finished_at": None}
        if new_status == RunStatus.RUNNING:
            updates["started_at"] = now
        elif new_status in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED):
            updates["finished_at"] = now

        await self._runs.update_status(
            run_id,
            updates["status"],
            started_at=updates.get("started_at"),
            finished_at=updates.get("finished_at"),
        )

        event_type = self._status_to_event_type(new_status)
        if event_type:
            await self._event_store.append(
                run_id=run_id,
                event_type=event_type.value,
                payload={"from_status": current.value, "to_status": new_status.value},
            )

        await self._db.conn.commit()

        run_data.update(updates)
        return run_data

    async def cancel_run(self, run_id: str) -> dict | None:
        """Cancel a running or queued run.

        Marks all pending/running steps as cancelled.
        """
        run_data = await self.get_run(run_id)
        if not run_data:
            return None

        current = RunStatus(run_data["status"])
        if current not in (RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.PAUSED):
            raise RunStateError(f"Cannot cancel run in '{current.value}' status")

        now = datetime.now().isoformat()

        await self._runs.update_status(run_id, RunStatus.CANCELLED.value, finished_at=now)

        await self._steps.cancel_active_for_run(run_id, now)

        await self._event_store.append(
            run_id=run_id,
            event_type=EventType.CANCELLED.value,
            payload={"message": "Run cancelled by user"},
        )
        await self._db.conn.commit()

        run_data["status"] = RunStatus.CANCELLED.value
        run_data["finished_at"] = now
        return run_data

    async def deny_run(self, run_id: str, reason: str = "") -> dict | None:
        """Deny approval and mark the run as failed from any active state.

        Unlike transition_run, this bypasses normal state validation to allow
        denial from queued, running, or paused states.

        Args:
            run_id: The run to deny.
            reason: Reason for denial.

        Returns:
            Updated run dict, or None if not found.
        """
        run_data = await self.get_run(run_id)
        if not run_data:
            return None

        now = datetime.now().isoformat()

        await self._runs.update_status(run_id, RunStatus.FAILED.value, finished_at=now)

        await self._event_store.append(
            run_id=run_id,
            event_type=EventType.APPROVAL_DENIED.value,
            payload={"message": "Run denied", "reason": reason},
        )
        await self._db.conn.commit()

        run_data["status"] = RunStatus.FAILED.value
        run_data["finished_at"] = now
        return run_data

    async def approve_run(self, run_id: str) -> dict | None:
        """Approve a paused run and make blocked steps schedulable again."""
        run_data = await self.get_run(run_id)
        if not run_data:
            return None

        current = RunStatus(run_data["status"])
        if current == RunStatus.PAUSED:
            await self._steps.resume_paused_for_run(run_id)
            await self._runs.update_status(run_id, RunStatus.RUNNING.value)
            await self._event_store.append(
                run_id=run_id,
                event_type=EventType.APPROVAL_GRANTED.value,
                payload={"message": "Run approved"},
            )
            await self._db.conn.commit()
            run_data["status"] = RunStatus.RUNNING.value
        return run_data

    async def retry_run(self, run_id: str) -> dict | None:
        """Retry a failed or cancelled run by resetting failed steps."""
        run_data = await self.get_run(run_id)
        if not run_data:
            return None

        current = RunStatus(run_data["status"])
        if current not in (RunStatus.FAILED, RunStatus.CANCELLED):
            raise RunStateError(f"Cannot retry run in '{current.value}' status")

        await self._steps.reset_failed_for_run(run_id)
        await self._runs.update_status(run_id, RunStatus.QUEUED.value)
        await self._event_store.append(
            run_id=run_id,
            event_type=EventType.PROGRESS.value,
            payload={"message": "Run queued for retry"},
        )
        await self._db.conn.commit()

        run_data["status"] = RunStatus.QUEUED.value
        run_data["finished_at"] = None
        return run_data

    @staticmethod
    def _validate_transition(current: RunStatus, target: RunStatus) -> None:
        """Validate that a state transition is allowed."""
        valid: dict[RunStatus, set[RunStatus]] = {
            RunStatus.QUEUED: {RunStatus.RUNNING, RunStatus.CANCELLED},
            RunStatus.RUNNING: {
                RunStatus.COMPLETED,
                RunStatus.FAILED,
                RunStatus.CANCELLED,
                RunStatus.PAUSED,
            },
            RunStatus.PAUSED: {
                RunStatus.RUNNING,
                RunStatus.FAILED,
                RunStatus.CANCELLED,
            },
            RunStatus.COMPLETED: set(),
            RunStatus.FAILED: {RunStatus.QUEUED},
            RunStatus.CANCELLED: {RunStatus.QUEUED},
        }
        allowed = valid.get(current, set())
        if target not in allowed:
            raise RunStateError(f"Cannot transition run from '{current.value}' to '{target.value}'")

    @staticmethod
    def _status_to_event_type(status: RunStatus) -> EventType | None:
        """Map a run status to the corresponding event type."""
        mapping = {
            RunStatus.COMPLETED: EventType.COMPLETED,
            RunStatus.FAILED: EventType.FAILED,
            RunStatus.CANCELLED: EventType.CANCELLED,
        }
        return mapping.get(status)
