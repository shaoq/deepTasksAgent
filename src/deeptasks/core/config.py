"""Typed application settings with file and env-var loading."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Database configuration."""

    model_config = SettingsConfigDict(env_prefix="DEEPTASKS_DB_")

    url: str = Field(
        default="sqlite+aiosqlite:///./deeptasks.db", description="Database connection URL"
    )


class ServiceSettings(BaseSettings):
    """Top-level application settings.

    Loads from:
    - Environment variables with ``DEEPTASKS_`` prefix
    - ``.env`` file at the project root
    - Optional YAML/JSON config file via ``DEEPTASKS_CONFIG_FILE``
    """

    model_config = SettingsConfigDict(
        env_prefix="DEEPTASKS_",
        env_file=".env",
        env_file_encoding="utf-8",
    )

    config_file: Path | None = Field(
        default=None, description="Path to optional YAML/JSON config file"
    )
    debug: bool = Field(default=False, description="Enable debug logging")
    host: str = Field(default="127.0.0.1", description="Service bind host")
    port: int = Field(default=8000, description="Service bind port")
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)


@lru_cache(maxsize=1)
def get_settings() -> ServiceSettings:
    """Return cached application settings."""
    return ServiceSettings()
