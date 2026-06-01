"""Shared command context for CLI commands."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from deeptasks.core.config import ServiceSettings, get_settings
from deeptasks.storage.database import Database


class OutputMode(StrEnum):
    """CLI output format."""

    HUMAN = "human"
    JSON = "json"


@dataclass(frozen=True)
class CommandContext:
    """Shared context passed to all CLI command handlers.

    Owns the Database lifecycle and provides access to settings and output mode.
    Use ``init_db()`` + ``with_db()`` to inject a database from outside.
    """

    settings: ServiceSettings
    output_mode: OutputMode
    _db: Database | None = field(default=None, repr=False)

    @property
    def db(self) -> Database:
        """Return the database instance (must call init_db first)."""
        if self._db is None:
            msg = "Database not initialized. Call init_db() first."
            raise RuntimeError(msg)
        return self._db

    @property
    def db_or_none(self) -> Database | None:
        """Return the database instance or None if not initialized."""
        return self._db

    def with_db(self, db: Database) -> CommandContext:
        """Return a new context with the given database instance."""
        return CommandContext(
            settings=self.settings,
            output_mode=self.output_mode,
            _db=db,
        )


def make_context(
    output_mode: OutputMode = OutputMode.HUMAN,
    settings: ServiceSettings | None = None,
) -> CommandContext:
    """Create a CommandContext with resolved settings and no DB yet."""
    return CommandContext(
        settings=settings or get_settings(),
        output_mode=output_mode,
        _db=None,
    )


def _resolve_db_path(settings: ServiceSettings) -> str:
    """Extract a file path from the configured database URL."""
    url = settings.database.url
    for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
        if url.startswith(prefix):
            return url[len(prefix):]
    return url


async def init_db(ctx: CommandContext) -> CommandContext:
    """Initialize a Database and return a new context with it injected."""
    db_path = _resolve_db_path(ctx.settings)
    db = Database(db_path=db_path)
    await db.initialize()
    return ctx.with_db(db)


async def close_db(ctx: CommandContext) -> None:
    """Close the database if present."""
    db = ctx.db_or_none
    if db is not None:
        await db.close()
