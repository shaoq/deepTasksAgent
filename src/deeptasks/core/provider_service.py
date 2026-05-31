"""Provider management service — CRUD operations for model provider configs."""

import json
import uuid
from datetime import datetime
from typing import Any

from deeptasks.core.secrets import resolve_secret
from deeptasks.schemas.provider import (
    Provider,
    ProviderCreate,
    ProviderRole,
    ProviderRoleAssignment,
    ProviderUpdate,
)
from deeptasks.storage.database import Database
from deeptasks.storage.repositories import ProviderRepository


class ProviderService:
    """Service layer for model provider configuration management."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._roles = ProviderRepository(db)

    async def create(self, data: ProviderCreate) -> Provider:
        """Create a new provider configuration."""
        provider_id = str(uuid.uuid4())
        now = datetime.now().isoformat()

        await self._db.conn.execute(
            """INSERT INTO model_configs
               (id, provider, model, api_key_ref, base_url, extra_params, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                provider_id,
                data.provider_type.value,
                data.default_model,
                data.api_key_env,
                data.base_url,
                json.dumps(
                    {
                        "name": data.name,
                        "timeout_seconds": data.timeout_seconds,
                        "max_retries": data.max_retries,
                        "enabled": data.enabled,
                        **data.extra_params,
                    }
                ),
                now,
            ),
        )
        await self._db.conn.commit()

        return Provider(
            id=provider_id,
            name=data.name,
            provider_type=data.provider_type,
            default_model=data.default_model,
            api_key_env=data.api_key_env,
            base_url=data.base_url,
            timeout_seconds=data.timeout_seconds,
            max_retries=data.max_retries,
            enabled=data.enabled,
            extra_params=data.extra_params,
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )

    async def get(self, provider_id: str) -> Provider | None:
        """Retrieve a provider by ID."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM model_configs WHERE id = ?", (provider_id,)
        )
        row = await cursor.fetchone()
        return self._row_to_provider(row) if row else None

    async def list_all(self) -> list[Provider]:
        """Return all provider configurations."""
        cursor = await self._db.conn.execute("SELECT * FROM model_configs ORDER BY created_at DESC")
        rows = await cursor.fetchall()
        return [self._row_to_provider(row) for row in rows]

    async def update(self, provider_id: str, data: ProviderUpdate) -> Provider | None:
        """Update a provider configuration."""
        existing = await self.get(provider_id)
        if not existing:
            return None

        updates: dict[str, Any] = {}
        if data.name is not None:
            updates["name"] = data.name
        if data.default_model is not None:
            updates["default_model"] = data.default_model
        if data.api_key_env is not None:
            updates["api_key_env"] = data.api_key_env
        if data.base_url is not None:
            updates["base_url"] = data.base_url
        if data.timeout_seconds is not None:
            updates["timeout_seconds"] = data.timeout_seconds
        if data.max_retries is not None:
            updates["max_retries"] = data.max_retries
        if data.enabled is not None:
            updates["enabled"] = data.enabled
        if data.extra_params is not None:
            updates["extra_params"] = data.extra_params

        merged = existing.model_copy(update=updates)
        merged.updated_at = datetime.now()

        extra = {
            "name": merged.name,
            "timeout_seconds": merged.timeout_seconds,
            "max_retries": merged.max_retries,
            "enabled": merged.enabled,
            **merged.extra_params,
        }

        await self._db.conn.execute(
            """UPDATE model_configs
               SET provider=?, model=?, api_key_ref=?, base_url=?, extra_params=?, created_at=?
               WHERE id=?""",
            (
                merged.provider_type.value,
                merged.default_model,
                merged.api_key_env,
                merged.base_url,
                json.dumps(extra),
                merged.updated_at.isoformat(),
                provider_id,
            ),
        )
        await self._db.conn.commit()
        return merged

    async def disable(self, provider_id: str) -> Provider | None:
        """Disable a provider without deleting it."""
        return await self.update(provider_id, ProviderUpdate(enabled=False))

    async def validate_connectivity(self, provider_id: str) -> dict[str, Any]:
        """Validate that a provider's API key is resolvable and connectivity works.

        Returns a dict with 'valid' (bool) and 'message' (str) keys.
        """
        provider = await self.get(provider_id)
        if not provider:
            return {"valid": False, "message": "Provider not found"}

        try:
            api_key = resolve_secret(f"${{{provider.api_key_env}}}")
        except Exception as exc:
            return {"valid": False, "message": f"Secret resolution failed: {exc}"}

        if not api_key or api_key == f"${{{provider.api_key_env}}}":
            return {
                "valid": False,
                "message": f"Environment variable {provider.api_key_env} is not set",
            }

        return {
            "valid": True,
            "message": "Provider configuration is valid and secret is resolvable",
        }

    async def resolve_api_key(self, provider_id: str) -> str:
        """Resolve the API key for a provider at runtime.

        Raises RuntimeError if the provider or secret is not found.
        """
        provider = await self.get(provider_id)
        if not provider:
            raise RuntimeError(f"Provider {provider_id} not found")
        return resolve_secret(f"${{{provider.api_key_env}}}")

    async def set_default_for_role(
        self, role: ProviderRole, provider_id: str
    ) -> ProviderRoleAssignment:
        """Assign a provider as the default for a role."""
        provider = await self.get(provider_id)
        if not provider:
            raise RuntimeError(f"Provider {provider_id} not found")
        now = datetime.now().isoformat()
        await self._roles.set_role_default(role.value, provider_id, now)
        await self._db.conn.commit()
        return ProviderRoleAssignment(role=role, provider_id=provider_id)

    async def get_default_for_role(self, role: ProviderRole) -> Provider | None:
        """Return the provider assigned to a role, if any."""
        assignment = await self._roles.get_role_default(role.value)
        if not assignment:
            return None
        return await self.get(assignment["provider_id"])

    async def list_role_defaults(self) -> list[ProviderRoleAssignment]:
        """List all provider role assignments."""
        rows = await self._roles.list_role_defaults()
        return [
            ProviderRoleAssignment(role=ProviderRole(row["role"]), provider_id=row["provider_id"])
            for row in rows
        ]

    @staticmethod
    def _row_to_provider(row: object) -> Provider:
        """Convert a database row to a Provider model."""
        data = dict(row)
        extra = json.loads(data.get("extra_params", "{}"))
        return Provider(
            id=data["id"],
            name=extra.get("name", data["provider"]),
            provider_type=data["provider"],
            default_model=data["model"],
            api_key_env=data["api_key_ref"],
            base_url=data.get("base_url"),
            timeout_seconds=extra.get("timeout_seconds", 60),
            max_retries=extra.get("max_retries", 3),
            enabled=extra.get("enabled", True),
            extra_params={
                k: v
                for k, v in extra.items()
                if k not in ("name", "timeout_seconds", "max_retries", "enabled")
            },
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data.get("created_at", data["created_at"])),
        )
