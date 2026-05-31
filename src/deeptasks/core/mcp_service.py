"""MCP server configuration service — CRUD operations for MCP server records."""

import json
import uuid
from datetime import datetime

from deeptasks.schemas.executor import (
    McpServerCreate,
    McpServerResponse,
    McpServerUpdate,
    Permission,
)
from deeptasks.storage.database import Database


class McpServerService:
    """Service layer for MCP server configuration management."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, data: McpServerCreate) -> McpServerResponse:
        """Create a new MCP server configuration without starting the server."""
        server_id = str(uuid.uuid4())
        now = datetime.now().isoformat()

        await self._db.conn.execute(
            """INSERT INTO mcp_server_configs
               (id, name, command, args, env, enabled,
                capabilities, permissions, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                server_id,
                data.name,
                data.command,
                json.dumps(data.args),
                json.dumps(data.env),
                1 if data.enabled else 0,
                json.dumps(data.capabilities),
                json.dumps([p.value for p in data.permissions]),
                now,
            ),
        )
        await self._db.conn.commit()

        return McpServerResponse(
            id=server_id,
            name=data.name,
            command=data.command,
            args=data.args,
            env=data.env,
            enabled=data.enabled,
            capabilities=data.capabilities,
            permissions=data.permissions,
            created_at=datetime.fromisoformat(now),
        )

    async def get(self, server_id: str) -> McpServerResponse | None:
        """Retrieve an MCP server configuration by ID."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM mcp_server_configs WHERE id = ?", (server_id,)
        )
        row = await cursor.fetchone()
        return self._row_to_response(row) if row else None

    async def list_all(self) -> list[McpServerResponse]:
        """Return all MCP server configurations."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM mcp_server_configs ORDER BY created_at DESC"
        )
        rows = await cursor.fetchall()
        return [self._row_to_response(row) for row in rows]

    async def update(self, server_id: str, data: McpServerUpdate) -> McpServerResponse | None:
        """Update an MCP server configuration."""
        existing = await self.get(server_id)
        if not existing:
            return None

        updates: dict = {}
        if data.name is not None:
            updates["name"] = data.name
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

        merged = existing.model_copy(update=updates)

        await self._db.conn.execute(
            """UPDATE mcp_server_configs
               SET name=?, command=?, args=?, env=?,
                   enabled=?, capabilities=?, permissions=?
               WHERE id=?""",
            (
                merged.name,
                merged.command,
                json.dumps(merged.args),
                json.dumps(merged.env),
                1 if merged.enabled else 0,
                json.dumps(merged.capabilities),
                json.dumps([p.value for p in merged.permissions]),
                server_id,
            ),
        )
        await self._db.conn.commit()
        return merged

    async def delete(self, server_id: str) -> bool:
        """Delete an MCP server configuration. Returns True if found and deleted."""
        cursor = await self._db.conn.execute(
            "DELETE FROM mcp_server_configs WHERE id = ?", (server_id,)
        )
        await self._db.conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_response(row: object) -> McpServerResponse:
        """Convert a database row to an McpServerResponse."""
        data = dict(row)
        return McpServerResponse(
            id=data["id"],
            name=data["name"],
            command=data["command"],
            args=json.loads(data.get("args", "[]")),
            env=json.loads(data.get("env", "{}")),
            enabled=bool(data.get("enabled", 1)),
            capabilities=json.loads(data.get("capabilities", "[]")),
            permissions=[Permission(p) for p in json.loads(data.get("permissions", "[]"))],
            created_at=datetime.fromisoformat(data["created_at"]),
        )
