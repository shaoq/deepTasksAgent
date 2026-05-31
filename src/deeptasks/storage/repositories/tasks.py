"""Task repository backed by SQLite."""

import json
from typing import Any

from deeptasks.storage.database import Database


class TaskRepository:
    """Persistence operations for task nodes."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, task: dict[str, Any]) -> None:
        """Insert a new task record."""
        await self._db.conn.execute(
            """INSERT INTO tasks
               (id, plan_id, title, description, parent_task_id, node_id, task_type,
                executor_hint, inputs, expected_outputs, acceptance_criteria, risk,
                dependencies, status, sort_order, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task["id"],
                task["plan_id"],
                task["title"],
                task.get("description", ""),
                task.get("parent_task_id"),
                task["node_id"],
                task.get("task_type", "generic"),
                _json_dump(task.get("executor_hint")),
                _json_dump(task.get("inputs", {})),
                _json_dump(task.get("expected_outputs", [])),
                _json_dump(task.get("acceptance_criteria", [])),
                _json_dump(task.get("risk", {})),
                _json_dump(task.get("dependencies", [])),
                task["status"],
                task.get("sort_order", 0),
                task["created_at"],
                task["updated_at"],
            ),
        )

    async def find_by_plan(self, plan_id: str) -> list[dict[str, Any]]:
        """Return all tasks for a plan."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM tasks WHERE plan_id = ? ORDER BY sort_order",
            (plan_id,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]

    @staticmethod
    def _row_to_dict(row: object) -> dict[str, Any]:
        data = dict(row)
        data["node_id"] = data.get("node_id") or data["id"]
        for key, default in (
            ("executor_hint", None),
            ("inputs", {}),
            ("expected_outputs", []),
            ("acceptance_criteria", []),
            ("risk", {}),
            ("dependencies", []),
        ):
            data[key] = _json_load(data.get(key), default)
        return data


def _json_dump(value: Any) -> str:
    return json.dumps(value)


def _json_load(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return default
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default
