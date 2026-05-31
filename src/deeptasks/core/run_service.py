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


class RunCreationError(Exception):
    """Raised when a run cannot be created from a plan."""


class RunStateError(Exception):
    """Raised when a state transition is invalid for the current run status."""


class RunService:
    """Service for creating and managing execution runs."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._event_store = SQLiteEventStore(db)

    async def create_run_from_plan(self, plan_id: str) -> dict:
        """Create a run for every task in an approved or active plan.

        Args:
            plan_id: The plan to create runs from.

        Returns:
            A dict with the primary run ID and all created run records.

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
        run_records: list[dict] = []

        for task_row in task_rows:
            task_data = dict(task_row)
            run_id = str(uuid.uuid4())

            await self._db.conn.execute(
                """INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (run_id, task_data["id"], RunStatus.QUEUED.value, None, None, now),
            )

            run_records.append(
                {
                    "run_id": run_id,
                    "task_id": task_data["id"],
                    "status": RunStatus.QUEUED.value,
                    "created_at": now,
                }
            )

        run_records[0]["run_id"] if run_records else ""

        for record in run_records:
            await self._event_store.append(
                run_id=record["run_id"],
                event_type=EventType.PROGRESS.value,
                payload={"message": "Run created from plan", "plan_id": plan_id},
            )

        await self._db.conn.commit()

        return {
            "plan_id": plan_id,
            "runs": run_records,
            "primary_run_id": run_records[0]["run_id"] if run_records else None,
            "created_at": now,
        }

    async def get_run(self, run_id: str) -> dict | None:
        """Retrieve a run by ID with its steps."""
        cursor = await self._db.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        run_row = await cursor.fetchone()
        if not run_row:
            return None

        run_data = dict(run_row)

        cursor = await self._db.conn.execute(
            "SELECT * FROM steps WHERE run_id = ? ORDER BY created_at",
            (run_id,),
        )
        step_rows = await cursor.fetchall()
        run_data["steps"] = [dict(row) for row in step_rows]

        return run_data

    async def list_runs_by_plan(self, plan_id: str) -> list[dict]:
        """List all runs for tasks belonging to a plan."""
        cursor = await self._db.conn.execute(
            """SELECT r.* FROM runs r
               JOIN tasks t ON r.task_id = t.id
               WHERE t.plan_id = ?
               ORDER BY r.created_at DESC""",
            (plan_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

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
        cursor = await self._db.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        run_row = await cursor.fetchone()
        if not run_row:
            return None

        run_data = dict(run_row)
        current = RunStatus(run_data["status"])

        self._validate_transition(current, new_status)

        now = datetime.now().isoformat()
        updates: dict = {"status": new_status.value, "finished_at": None}
        if new_status == RunStatus.RUNNING:
            updates["started_at"] = now
        elif new_status in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED):
            updates["finished_at"] = now

        await self._db.conn.execute(
            """UPDATE runs SET status = ?, started_at = COALESCE(?, started_at),
               finished_at = COALESCE(?, finished_at) WHERE id = ?""",
            (
                updates["status"],
                updates.get("started_at"),
                updates.get("finished_at"),
                run_id,
            ),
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

        await self._db.conn.execute(
            "UPDATE runs SET status = ?, finished_at = ? WHERE id = ?",
            (RunStatus.CANCELLED.value, now, run_id),
        )

        cancellable = (StepStatus.PENDING.value, StepStatus.RUNNING.value)
        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ? WHERE run_id = ? AND status IN (?, ?)",
            (StepStatus.FAILED.value, now, run_id, *cancellable),
        )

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

        await self._db.conn.execute(
            "UPDATE runs SET status = ?, finished_at = ? WHERE id = ?",
            (RunStatus.FAILED.value, now, run_id),
        )

        await self._event_store.append(
            run_id=run_id,
            event_type=EventType.APPROVAL_DENIED.value,
            payload={"message": "Run denied", "reason": reason},
        )
        await self._db.conn.commit()

        run_data["status"] = RunStatus.FAILED.value
        run_data["finished_at"] = now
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
