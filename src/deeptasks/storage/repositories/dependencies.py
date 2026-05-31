"""Task dependency repository backed by SQLite."""

import uuid
from typing import Any

from deeptasks.storage.database import Database


class TaskDependencyRepository:
    """Persistence operations for task dependency edges."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create_many(
        self,
        plan_id: str,
        edges: list[dict[str, str]],
        task_id_by_node_id: dict[str, str],
        created_at: str,
    ) -> None:
        """Insert dependency edges for a plan."""
        for edge in edges:
            await self._db.conn.execute(
                """INSERT INTO task_dependencies
                   (id, plan_id, from_task_id, to_task_id, from_node_id, to_node_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()),
                    plan_id,
                    task_id_by_node_id[edge["from_node_id"]],
                    task_id_by_node_id[edge["to_node_id"]],
                    edge["from_node_id"],
                    edge["to_node_id"],
                    created_at,
                ),
            )

    async def find_by_plan(self, plan_id: str) -> list[dict[str, Any]]:
        """Return dependency edges for a plan."""
        cursor = await self._db.conn.execute(
            """SELECT * FROM task_dependencies
               WHERE plan_id = ?
               ORDER BY created_at, id""",
            (plan_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
