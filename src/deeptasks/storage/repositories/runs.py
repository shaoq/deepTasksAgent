"""Run repository backed by SQLite."""

from typing import Any

from deeptasks.storage.database import Database


class RunRepository:
    """Persistence operations for plan-level runs."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, run: dict[str, Any]) -> None:
        """Insert a run."""
        await self._db.conn.execute(
            """INSERT INTO runs (id, plan_id, task_id, status, started_at, finished_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                run["id"],
                run.get("plan_id"),
                run.get("task_id"),
                run["status"],
                run.get("started_at"),
                run.get("finished_at"),
                run["created_at"],
            ),
        )

    async def find_by_id(self, run_id: str) -> dict[str, Any] | None:
        """Find a run by ID."""
        cursor = await self._db.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def find_by_plan(self, plan_id: str) -> list[dict[str, Any]]:
        """Find runs for a plan."""
        cursor = await self._db.conn.execute(
            """SELECT * FROM runs
               WHERE plan_id = ? OR task_id IN (SELECT id FROM tasks WHERE plan_id = ?)
               ORDER BY created_at DESC""",
            (plan_id, plan_id),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def update_status(
        self,
        run_id: str,
        status: str,
        started_at: str | None = None,
        finished_at: str | None = None,
    ) -> None:
        """Update run lifecycle fields."""
        await self._db.conn.execute(
            """UPDATE runs SET status = ?, started_at = COALESCE(?, started_at),
               finished_at = ? WHERE id = ?""",
            (status, started_at, finished_at, run_id),
        )
