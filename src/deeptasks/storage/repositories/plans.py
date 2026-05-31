"""Plan repository backed by SQLite."""

import json
from typing import Any

from deeptasks.storage.database import Database


class PlanRepository:
    """Persistence operations for plans."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, plan: dict[str, Any]) -> None:
        """Insert a new plan record."""
        await self._db.conn.execute(
            """INSERT INTO plans
               (id, title, description, status, original_input, intent_analysis,
                assumptions, risk, approval_notes, approved_at, tags, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                plan["id"],
                plan["title"],
                plan.get("description", ""),
                plan["status"],
                plan.get("original_input", ""),
                _json_dump(plan.get("intent_analysis", {})),
                _json_dump(plan.get("assumptions", [])),
                _json_dump(plan.get("risk", {})),
                plan.get("approval_notes", ""),
                plan.get("approved_at"),
                _json_dump(plan.get("tags", [])),
                plan["created_at"],
                plan["updated_at"],
            ),
        )

    async def find_by_id(self, plan_id: str) -> dict[str, Any] | None:
        """Find a plan by ID."""
        cursor = await self._db.conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,))
        row = await cursor.fetchone()
        return self._row_to_dict(row) if row else None

    async def update_approval(
        self,
        plan_id: str,
        status: str,
        updated_at: str,
        approval_notes: str = "",
        approved_at: str | None = None,
    ) -> None:
        """Update plan approval state."""
        await self._db.conn.execute(
            """UPDATE plans
               SET status = ?, updated_at = ?, approval_notes = ?, approved_at = ?
               WHERE id = ?""",
            (status, updated_at, approval_notes, approved_at, plan_id),
        )

    @staticmethod
    def _row_to_dict(row: object) -> dict[str, Any]:
        data = dict(row)
        for key, default in (
            ("intent_analysis", {}),
            ("assumptions", []),
            ("risk", {}),
            ("tags", []),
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
