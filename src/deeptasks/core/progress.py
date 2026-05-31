"""Event emission and derived progress calculation.

Provides helpers to emit lifecycle events and compute run progress
from task step statuses and recorded events.
"""

from deeptasks.schemas.enums import EventType, StepStatus, TaskStatus
from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore


class ProgressCalculator:
    """Computes derived progress from task steps and events."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._event_store = SQLiteEventStore(db)

    async def calculate_run_progress(self, run_id: str) -> dict:
        """Calculate progress metrics for a single run.

        Returns a dict with total_steps, completed_steps, failed_steps,
        running_steps, pending_steps, and percentage.
        """
        cursor = await self._db.conn.execute("SELECT status FROM steps WHERE run_id = ?", (run_id,))
        step_rows = await cursor.fetchall()

        if not step_rows:
            return {
                "run_id": run_id,
                "total_steps": 0,
                "completed_steps": 0,
                "failed_steps": 0,
                "running_steps": 0,
                "pending_steps": 0,
                "percentage": 0.0,
            }

        counts: dict[str, int] = {}
        for row in step_rows:
            status = dict(row)["status"]
            counts[status] = counts.get(status, 0) + 1

        total = len(step_rows)
        completed = counts.get(StepStatus.COMPLETED.value, 0)
        failed = counts.get(StepStatus.FAILED.value, 0)
        running = counts.get(StepStatus.RUNNING.value, 0)
        pending = counts.get(StepStatus.PENDING.value, 0)
        paused = counts.get(StepStatus.PAUSED.value, 0)
        cancelled = counts.get(StepStatus.CANCELLED.value, 0)
        skipped = counts.get(StepStatus.SKIPPED.value, 0)

        finished = completed + failed + skipped + cancelled
        percentage = round((finished / total) * 100, 1) if total > 0 else 0.0

        latest_events = await self._event_store.find_by_run(run_id)
        latest_event = latest_events[-1] if latest_events else None

        return {
            "run_id": run_id,
            "total_steps": total,
            "completed_steps": completed,
            "failed_steps": failed,
            "running_steps": running,
            "pending_steps": pending,
            "paused_steps": paused,
            "cancelled_steps": cancelled,
            "percentage": percentage,
            "latest_event": latest_event,
        }

    async def calculate_plan_progress(self, plan_id: str) -> dict:
        """Calculate aggregate progress for all tasks in a plan.

        Returns a dict with total_tasks, completed_tasks, failed_tasks,
        running_tasks, pending_tasks, and percentage.
        """
        cursor = await self._db.conn.execute(
            "SELECT status FROM tasks WHERE plan_id = ?", (plan_id,)
        )
        task_rows = await cursor.fetchall()

        if not task_rows:
            return {
                "plan_id": plan_id,
                "total_tasks": 0,
                "completed_tasks": 0,
                "failed_tasks": 0,
                "running_tasks": 0,
                "pending_tasks": 0,
                "percentage": 0.0,
            }

        counts: dict[str, int] = {}
        for row in task_rows:
            status = dict(row)["status"]
            counts[status] = counts.get(status, 0) + 1

        total = len(task_rows)
        completed = counts.get(TaskStatus.COMPLETED.value, 0)
        failed = counts.get(TaskStatus.FAILED.value, 0)
        running = counts.get(TaskStatus.RUNNING.value, 0)
        pending = counts.get(TaskStatus.PENDING.value, 0)
        ready = counts.get(TaskStatus.READY.value, 0)
        skipped = counts.get(TaskStatus.SKIPPED.value, 0)
        cancelled = counts.get(TaskStatus.CANCELLED.value, 0)

        finished = completed + failed + skipped + cancelled
        percentage = round((finished / total) * 100, 1) if total > 0 else 0.0

        return {
            "plan_id": plan_id,
            "total_tasks": total,
            "completed_tasks": completed,
            "failed_tasks": failed,
            "running_tasks": running,
            "pending_tasks": pending + ready,
            "percentage": percentage,
        }

    async def get_run_events(self, run_id: str, after_timestamp: str | None = None) -> list[dict]:
        """Retrieve events for a run, optionally after a given timestamp.

        Args:
            run_id: The run to get events for.
            after_timestamp: If provided, only return events after this time.

        Returns:
            List of event dicts ordered by timestamp.
        """
        if after_timestamp:
            return await self._event_store.find_by_run_since(run_id, after_timestamp)
        return await self._event_store.find_by_run(run_id)


class LifecycleEventEmitter:
    """Emits structured events for run and step lifecycle changes."""

    def __init__(self, db: Database) -> None:
        self._event_store = SQLiteEventStore(db)

    async def emit_run_started(self, run_id: str, plan_id: str | None = None) -> dict:
        """Emit a run started event."""
        payload: dict = {"message": "Run started"}
        if plan_id:
            payload["plan_id"] = plan_id
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.PROGRESS.value,
            payload=payload,
        )

    async def emit_run_completed(self, run_id: str) -> dict:
        """Emit a run completed event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.COMPLETED.value,
            payload={"message": "Run completed"},
        )

    async def emit_run_failed(self, run_id: str, error: str) -> dict:
        """Emit a run failed event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.FAILED.value,
            payload={"message": "Run failed", "error": error},
        )

    async def emit_run_cancelled(self, run_id: str) -> dict:
        """Emit a run cancelled event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.CANCELLED.value,
            payload={"message": "Run cancelled"},
        )

    async def emit_step_started(self, run_id: str, step_id: str, executor_type: str) -> dict:
        """Emit a step started event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.PROGRESS.value,
            payload={
                "message": "Step started",
                "executor_type": executor_type,
            },
            step_id=step_id,
        )

    async def emit_step_completed(self, run_id: str, step_id: str) -> dict:
        """Emit a step completed event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.COMPLETED.value,
            payload={"message": "Step completed"},
            step_id=step_id,
        )

    async def emit_step_failed(self, run_id: str, step_id: str, error: str) -> dict:
        """Emit a step failed event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.FAILED.value,
            payload={"message": "Step failed", "error": error},
            step_id=step_id,
        )

    async def emit_approval_requested(self, run_id: str, step_id: str, reasons: list[str]) -> dict:
        """Emit an approval requested event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.APPROVAL_REQUESTED.value,
            payload={"message": "Approval required", "reasons": reasons},
            step_id=step_id,
        )

    async def emit_approval_granted(self, run_id: str, step_id: str) -> dict:
        """Emit an approval granted event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.APPROVAL_GRANTED.value,
            payload={"message": "Approval granted"},
            step_id=step_id,
        )

    async def emit_approval_denied(self, run_id: str, step_id: str, reason: str = "") -> dict:
        """Emit an approval denied event."""
        return await self._event_store.append(
            run_id=run_id,
            event_type=EventType.APPROVAL_DENIED.value,
            payload={"message": "Approval denied", "reason": reason},
            step_id=step_id,
        )
