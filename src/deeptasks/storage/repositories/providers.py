"""Provider repository backed by SQLite."""

from typing import Any

from deeptasks.storage.database import Database


class ProviderRepository:
    """Persistence operations for provider role assignments."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def set_role_default(self, role: str, provider_id: str, timestamp: str) -> None:
        """Assign a provider as the default for a role."""
        await self._db.conn.execute(
            """INSERT INTO provider_role_assignments (role, provider_id, created_at, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(role) DO UPDATE SET
                   provider_id = excluded.provider_id,
                   updated_at = excluded.updated_at""",
            (role, provider_id, timestamp, timestamp),
        )

    async def get_role_default(self, role: str) -> dict[str, Any] | None:
        """Return a role default assignment."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM provider_role_assignments WHERE role = ?",
            (role,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_role_defaults(self) -> list[dict[str, Any]]:
        """Return all role default assignments."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM provider_role_assignments ORDER BY role"
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
