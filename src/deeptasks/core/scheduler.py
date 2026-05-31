"""Dependency-aware DAG scheduler with configurable parallelism.

Resolves task dependencies to determine which tasks are ready to execute,
tracks running tasks, and enforces a maximum parallelism limit.
"""

import json
from datetime import datetime

from deeptasks.schemas.enums import EventType, RunStatus, StepStatus, TaskStatus
from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore


class SchedulingError(Exception):
    """Raised when scheduling cannot proceed."""


class DAGScheduler:
    """Schedules task execution based on dependency resolution and parallelism."""

    def __init__(
        self,
        db: Database,
        max_parallelism: int = 4,
    ) -> None:
        self._db = db
        self._max_parallelism = max(1, max_parallelism)
        self._event_store = SQLiteEventStore(db)

    async def get_ready_tasks(self, plan_id: str) -> list[dict]:
        """Return task records whose dependencies are all completed.

        A task is ready when:
        - Its status is PENDING or READY
        - All tasks in its dependency list have status COMPLETED

        Args:
            plan_id: The plan whose tasks to evaluate.

        Returns:
            List of task dicts that are ready for execution.
        """
        cursor = await self._db.conn.execute(
            "SELECT * FROM tasks WHERE plan_id = ? ORDER BY sort_order",
            (plan_id,),
        )
        all_tasks = await cursor.fetchall()
        if not all_tasks:
            return []

        task_map: dict[str, dict] = {}
        for row in all_tasks:
            task = dict(row)
            task_map[task["id"]] = task

        ready: list[dict] = []
        for task in task_map.values():
            status = task.get("status", TaskStatus.PENDING.value)
            if status not in (TaskStatus.PENDING.value, TaskStatus.READY.value):
                continue

            deps_raw = task.get("dependencies", "[]")
            deps = json.loads(deps_raw) if isinstance(deps_raw, str) else deps_raw

            if self._all_deps_completed(deps, task_map):
                ready.append(task)

        return ready

    async def get_ready_steps(self, run_id: str) -> list[dict]:
        """Return pending steps whose dependency steps are completed."""
        cursor = await self._db.conn.execute(
            """SELECT s.*, t.plan_id, t.dependencies
               FROM steps s
               JOIN tasks t ON t.id = s.task_id
               WHERE s.run_id = ?
               ORDER BY t.sort_order, s.created_at""",
            (run_id,),
        )
        rows = await cursor.fetchall()
        steps = [dict(row) for row in rows]
        if not steps:
            return []

        step_by_task_id = {step["task_id"]: step for step in steps}
        ready: list[dict] = []
        for step in steps:
            if step.get("status") != StepStatus.PENDING.value:
                continue
            dependency_task_ids = await self._dependency_task_ids(step)
            if all(
                step_by_task_id.get(task_id, {}).get("status") == StepStatus.COMPLETED.value
                for task_id in dependency_task_ids
            ):
                ready.append(step)
        return ready

    async def get_running_count(self, plan_id: str) -> int:
        """Count currently running tasks for a plan."""
        cursor = await self._db.conn.execute(
            """SELECT COUNT(*) as cnt FROM tasks
               WHERE plan_id = ? AND status = ?""",
            (plan_id, TaskStatus.RUNNING.value),
        )
        row = await cursor.fetchone()
        return dict(row)["cnt"] if row else 0

    async def get_running_step_count(self, run_id: str) -> int:
        """Count currently running steps for a run."""
        cursor = await self._db.conn.execute(
            "SELECT COUNT(*) as cnt FROM steps WHERE run_id = ? AND status = ?",
            (run_id, StepStatus.RUNNING.value),
        )
        row = await cursor.fetchone()
        return dict(row)["cnt"] if row else 0

    async def schedule_ready_steps(self, run_id: str, executor_name: str = "default") -> list[dict]:
        """Mark dependency-ready pending steps as running within parallelism limits."""
        running = await self.get_running_step_count(run_id)
        available_slots = self._max_parallelism - running
        if available_slots <= 0:
            return []

        ready = await self.get_ready_steps(run_id)
        to_schedule = ready[:available_slots]
        if not to_schedule:
            return []

        now = datetime.now().isoformat()
        scheduled: list[dict] = []
        for step in to_schedule:
            await self._db.conn.execute(
                """UPDATE steps
                   SET status = ?, started_at = COALESCE(started_at, ?), executor_name = ?
                   WHERE id = ?""",
                (StepStatus.RUNNING.value, now, executor_name, step["id"]),
            )
            await self._event_store.append(
                run_id=run_id,
                event_type=EventType.PROGRESS.value,
                payload={
                    "message": "Step scheduled",
                    "task_id": step["task_id"],
                    "step_id": step["id"],
                },
                step_id=step["id"],
            )
            scheduled.append(
                {
                    "run_id": run_id,
                    "task_id": step["task_id"],
                    "step_id": step["id"],
                    "status": StepStatus.RUNNING.value,
                }
            )

        await self._db.conn.commit()
        return scheduled

    async def schedule_next(
        self,
        plan_id: str,
        executor_name: str = "default",
    ) -> list[dict]:
        """Select and mark tasks ready for execution within parallelism limits.

        Args:
            plan_id: The plan to schedule tasks for.
            executor_name: The executor to assign to created steps.

        Returns:
            List of dicts with task_id, run_id, and step_id for scheduled tasks.
        """
        import uuid

        running = await self.get_running_count(plan_id)
        available_slots = self._max_parallelism - running
        if available_slots <= 0:
            return []

        ready = await self.get_ready_tasks(plan_id)
        to_schedule = ready[:available_slots]

        if not to_schedule:
            return []

        now = datetime.now().isoformat()
        scheduled: list[dict] = []

        for task in to_schedule:
            run_id = str(uuid.uuid4())
            step_id = str(uuid.uuid4())

            await self._db.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (TaskStatus.RUNNING.value, now, task["id"]),
            )

            await self._db.conn.execute(
                """INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    run_id,
                    task["id"],
                    RunStatus.RUNNING.value,
                    now,
                    None,
                    now,
                ),
            )

            await self._db.conn.execute(
                """INSERT INTO steps (id, run_id, executor_type, description, status, started_at, finished_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    step_id,
                    run_id,
                    executor_name,
                    f"Execute task: {task.get('title', '')}",
                    StepStatus.RUNNING.value,
                    now,
                    None,
                    now,
                ),
            )

            await self._event_store.append(
                run_id=run_id,
                event_type="progress",
                payload={
                    "message": "Task scheduled",
                    "task_id": task["id"],
                    "step_id": step_id,
                },
                step_id=step_id,
            )

            scheduled.append(
                {
                    "task_id": task["id"],
                    "run_id": run_id,
                    "step_id": step_id,
                }
            )

        await self._db.conn.commit()
        return scheduled

    async def complete_task(
        self,
        task_id: str,
        run_id: str,
        success: bool,
        error: str | None = None,
    ) -> dict | None:
        """Mark a task and its run as completed or failed.

        Args:
            task_id: The task to complete.
            run_id: The associated run.
            success: Whether execution succeeded.
            error: Error message if failed.

        Returns:
            Updated task dict, or None if not found.
        """
        now = datetime.now().isoformat()
        task_status = TaskStatus.COMPLETED.value if success else TaskStatus.FAILED.value
        run_status = RunStatus.COMPLETED.value if success else RunStatus.FAILED.value
        step_status = StepStatus.COMPLETED.value if success else StepStatus.FAILED.value

        cursor = await self._db.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        task_row = await cursor.fetchone()
        if not task_row:
            return None

        await self._db.conn.execute(
            "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
            (task_status, now, task_id),
        )

        await self._db.conn.execute(
            "UPDATE runs SET status = ?, finished_at = ? WHERE id = ?",
            (run_status, now, run_id),
        )

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ? WHERE run_id = ? AND status = ?",
            (step_status, now, run_id, StepStatus.RUNNING.value),
        )

        event_type = "completed" if success else "failed"
        payload: dict = {"task_id": task_id, "run_id": run_id}
        if error:
            payload["error"] = error

        await self._event_store.append(
            run_id=run_id,
            event_type=event_type,
            payload=payload,
        )
        await self._db.conn.commit()

        result = dict(task_row)
        result["status"] = task_status
        result["updated_at"] = now
        return result

    async def complete_step(
        self,
        run_id: str,
        step_id: str,
        success: bool,
        error: str | None = None,
    ) -> dict | None:
        """Mark a step and its task as completed or failed."""
        now = datetime.now().isoformat()
        step_status = StepStatus.COMPLETED.value if success else StepStatus.FAILED.value
        task_status = TaskStatus.COMPLETED.value if success else TaskStatus.FAILED.value

        cursor = await self._db.conn.execute("SELECT * FROM steps WHERE id = ?", (step_id,))
        step_row = await cursor.fetchone()
        if not step_row:
            return None
        step = dict(step_row)

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ?, error = ? WHERE id = ?",
            (step_status, now, error, step_id),
        )
        if step.get("task_id"):
            await self._db.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (task_status, now, step["task_id"]),
            )

        event_type = "completed" if success else "failed"
        payload: dict = {"task_id": step.get("task_id"), "step_id": step_id}
        if error:
            payload["error"] = error

        await self._event_store.append(
            run_id=run_id,
            event_type=event_type,
            payload=payload,
            step_id=step_id,
        )
        await self._db.conn.commit()

        step["status"] = step_status
        step["finished_at"] = now
        step["error"] = error
        return step

    async def is_run_complete(self, run_id: str) -> bool:
        """Check whether every step in a run is terminal."""
        cursor = await self._db.conn.execute("SELECT status FROM steps WHERE run_id = ?", (run_id,))
        rows = await cursor.fetchall()
        if not rows:
            return False
        terminal = {
            StepStatus.COMPLETED.value,
            StepStatus.FAILED.value,
            StepStatus.SKIPPED.value,
            StepStatus.CANCELLED.value,
        }
        return all(dict(row)["status"] in terminal for row in rows)

    async def _dependency_task_ids(self, step: dict) -> list[str]:
        """Return task IDs this step depends on."""
        cursor = await self._db.conn.execute(
            "SELECT from_task_id FROM task_dependencies WHERE to_task_id = ?",
            (step["task_id"],),
        )
        rows = await cursor.fetchall()
        if rows:
            return [dict(row)["from_task_id"] for row in rows]

        deps_raw = step.get("dependencies", "[]")
        deps = json.loads(deps_raw) if isinstance(deps_raw, str) else deps_raw
        return deps or []

    async def is_plan_complete(self, plan_id: str) -> bool:
        """Check whether all tasks in a plan have terminal statuses."""
        cursor = await self._db.conn.execute(
            "SELECT status FROM tasks WHERE plan_id = ?", (plan_id,)
        )
        rows = await cursor.fetchall()
        if not rows:
            return True

        terminal = {
            TaskStatus.COMPLETED.value,
            TaskStatus.FAILED.value,
            TaskStatus.SKIPPED.value,
            TaskStatus.CANCELLED.value,
        }
        return all(dict(row)["status"] in terminal for row in rows)

    @staticmethod
    def _all_deps_completed(deps: list[str], task_map: dict[str, dict]) -> bool:
        """Check whether all dependency tasks are completed."""
        if not deps:
            return True

        for dep_id in deps:
            dep_task = task_map.get(dep_id)
            if not dep_task:
                return False
            if dep_task.get("status") != TaskStatus.COMPLETED.value:
                return False

        return True
