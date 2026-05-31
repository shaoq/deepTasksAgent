"""Step repository backed by SQLite."""

import json
from typing import Any

from deeptasks.storage.database import Database


class StepRepository:
    """Persistence operations for task execution steps."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, step: dict[str, Any]) -> None:
        """Insert a step."""
        await self._db.conn.execute(
            """INSERT INTO steps
               (id, run_id, task_id, executor_type, executor_name, description, status,
                attempt, approval_status, input, output, error, started_at, finished_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                step["id"],
                step["run_id"],
                step.get("task_id"),
                step["executor_type"],
                step.get("executor_name", "default"),
                step.get("description", ""),
                step["status"],
                step.get("attempt", 0),
                step.get("approval_status", ""),
                json.dumps(step.get("input", {})),
                json.dumps(step.get("output", {})),
                step.get("error"),
                step.get("started_at"),
                step.get("finished_at"),
                step["created_at"],
            ),
        )

    async def find_by_run(self, run_id: str) -> list[dict[str, Any]]:
        """Find all steps for a run."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM steps WHERE run_id = ? ORDER BY created_at, id",
            (run_id,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]

    async def update_status(
        self,
        step_id: str,
        status: str,
        started_at: str | None = None,
        finished_at: str | None = None,
        error: str | None = None,
    ) -> None:
        """Update step lifecycle fields."""
        await self._db.conn.execute(
            """UPDATE steps
               SET status = ?, started_at = COALESCE(?, started_at),
                   finished_at = ?, error = COALESCE(?, error)
               WHERE id = ?""",
            (status, started_at, finished_at, error, step_id),
        )

    async def cancel_active_for_run(self, run_id: str, finished_at: str) -> None:
        """Mark cancellable steps as cancelled."""
        await self._db.conn.execute(
            """UPDATE steps SET status = ?, finished_at = ?
               WHERE run_id = ? AND status IN (?, ?, ?)""",
            ("cancelled", finished_at, run_id, "pending", "running", "paused"),
        )

    async def reset_failed_for_run(self, run_id: str) -> None:
        """Reset failed or cancelled steps for retry."""
        await self._db.conn.execute(
            """UPDATE steps
               SET status = ?, finished_at = NULL, error = NULL, attempt = attempt + 1
               WHERE run_id = ? AND status IN (?, ?, ?)""",
            ("pending", run_id, "failed", "cancelled", "paused"),
        )

    async def resume_paused_for_run(self, run_id: str) -> None:
        """Move approval-paused steps back to pending."""
        await self._db.conn.execute(
            """UPDATE steps
               SET status = ?, approval_status = ?
               WHERE run_id = ? AND status = ?""",
            ("pending", "approved", run_id, "paused"),
        )

    @staticmethod
    def _row_to_dict(row: object) -> dict[str, Any]:
        data = dict(row)
        for key, default in (("input", {}), ("output", {})):
            value = data.get(key)
            if isinstance(value, str):
                try:
                    data[key] = json.loads(value)
                except json.JSONDecodeError:
                    data[key] = default
            elif value is None:
                data[key] = default
        return data
