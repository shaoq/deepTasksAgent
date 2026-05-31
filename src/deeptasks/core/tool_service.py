"""Tool configuration service — CRUD operations for tool config records."""

import json
import uuid
from datetime import datetime

from deeptasks.schemas.executor import (
    Permission,
    ToolConfigCreate,
    ToolConfigResponse,
    ToolConfigUpdate,
)
from deeptasks.storage.database import Database


class ToolService:
    """Service layer for tool configuration management."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, data: ToolConfigCreate) -> ToolConfigResponse:
        """Create a new tool configuration."""
        tool_id = str(uuid.uuid4())
        now = datetime.now().isoformat()

        await self._db.conn.execute(
            """INSERT INTO tool_configs
               (id, name, tool_type, command, args, env, enabled,
                capabilities, permissions, config, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tool_id,
                data.name,
                data.tool_type,
                data.command,
                json.dumps(data.args),
                json.dumps(data.env),
                1 if data.enabled else 0,
                json.dumps(data.capabilities),
                json.dumps([p.value for p in data.permissions]),
                json.dumps(data.config),
                now,
            ),
        )
        await self._db.conn.commit()

        return ToolConfigResponse(
            id=tool_id,
            name=data.name,
            tool_type=data.tool_type,
            command=data.command,
            args=data.args,
            env=data.env,
            enabled=data.enabled,
            capabilities=data.capabilities,
            permissions=data.permissions,
            config=data.config,
            created_at=datetime.fromisoformat(now),
        )

    async def get(self, tool_id: str) -> ToolConfigResponse | None:
        """Retrieve a tool configuration by ID."""
        cursor = await self._db.conn.execute("SELECT * FROM tool_configs WHERE id = ?", (tool_id,))
        row = await cursor.fetchone()
        return self._row_to_response(row) if row else None

    async def list_all(self) -> list[ToolConfigResponse]:
        """Return all tool configurations."""
        cursor = await self._db.conn.execute("SELECT * FROM tool_configs ORDER BY created_at DESC")
        rows = await cursor.fetchall()
        return [self._row_to_response(row) for row in rows]

    async def update(self, tool_id: str, data: ToolConfigUpdate) -> ToolConfigResponse | None:
        """Update a tool configuration."""
        existing = await self.get(tool_id)
        if not existing:
            return None

        updates: dict = {}
        if data.name is not None:
            updates["name"] = data.name
        if data.tool_type is not None:
            updates["tool_type"] = data.tool_type
        if data.command is not None:
            updates["command"] = data.command
        if data.args is not None:
            updates["args"] = data.args
        if data.env is not None:
            updates["env"] = data.env
        if data.enabled is not None:
            updates["enabled"] = data.enabled
        if data.capabilities is not None:
            updates["capabilities"] = data.capabilities
        if data.permissions is not None:
            updates["permissions"] = data.permissions
        if data.config is not None:
            updates["config"] = data.config

        merged = existing.model_copy(update=updates)

        await self._db.conn.execute(
            """UPDATE tool_configs
               SET name=?, tool_type=?, command=?, args=?, env=?,
                   enabled=?, capabilities=?, permissions=?, config=?
               WHERE id=?""",
            (
                merged.name,
                merged.tool_type,
                merged.command,
                json.dumps(merged.args),
                json.dumps(merged.env),
                1 if merged.enabled else 0,
                json.dumps(merged.capabilities),
                json.dumps([p.value for p in merged.permissions]),
                json.dumps(merged.config),
                tool_id,
            ),
        )
        await self._db.conn.commit()
        return merged

    async def delete(self, tool_id: str) -> bool:
        """Delete a tool configuration. Returns True if found and deleted."""
        cursor = await self._db.conn.execute("DELETE FROM tool_configs WHERE id = ?", (tool_id,))
        await self._db.conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_response(row: object) -> ToolConfigResponse:
        """Convert a database row to a ToolConfigResponse."""
        data = dict(row)
        return ToolConfigResponse(
            id=data["id"],
            name=data["name"],
            tool_type=data["tool_type"],
            command=data.get("command"),
            args=json.loads(data.get("args", "[]")),
            env=json.loads(data.get("env", "{}")),
            enabled=bool(data.get("enabled", 1)),
            capabilities=json.loads(data.get("capabilities", "[]")),
            permissions=[Permission(p) for p in json.loads(data.get("permissions", "[]"))],
            config=json.loads(data.get("config", "{}")),
            created_at=datetime.fromisoformat(data["created_at"]),
        )
