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
    """

    settings: ServiceSettings
    output_mode: OutputMode
    _db: Database | None = field(default=None, repr=False)

    @property
    def db(self) -> Database:
        """Return the database instance (must call ensure_db first)."""
        if self._db is None:
            msg = "Database not initialized. Call ensure_db() first."
            raise RuntimeError(msg)
        return self._db

    async def ensure_db(self) -> Database:
        """Initialize the database if not already done."""
        if self._db is None:
            raise RuntimeError("Database not injectable on frozen dataclass.")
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


async def init_db(ctx: CommandContext) -> CommandContext:
    """Initialize a Database and return a new context with it injected."""
    db = Database()
    await db.initialize()
    return ctx.with_db(db)


async def close_db(ctx: CommandContext) -> None:
    """Close the database if present."""
    if ctx._db is not None:
        await ctx._db.close()
