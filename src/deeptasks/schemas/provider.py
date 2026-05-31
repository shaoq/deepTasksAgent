"""Model provider Pydantic schemas and storage models."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ProviderType(StrEnum):
    """Supported model provider types."""

    OPENAI_COMPATIBLE = "openai_compatible"
    ANTHROPIC = "anthropic"


class ProviderRole(StrEnum):
    """Roles a provider can serve as the default for."""

    INTENT = "intent"
    PLANNING = "planning"
    EXECUTION = "execution"
    EVALUATION = "evaluation"


class ProviderCreate(BaseModel):
    """Request body for creating a provider configuration."""

    name: str = Field(..., description="Human-readable provider name")
    provider_type: ProviderType
    default_model: str = Field(..., description="Default model identifier")
    api_key_env: str = Field(..., description="Environment variable name holding the API key")
    base_url: str | None = Field(
        default=None, description="Custom base URL (for OpenAI-compatible)"
    )
    timeout_seconds: int = Field(default=60, description="Request timeout in seconds")
    max_retries: int = Field(default=3, description="Maximum retry attempts")
    enabled: bool = Field(default=True)
    extra_params: dict[str, Any] = Field(default_factory=dict)


class ProviderUpdate(BaseModel):
    """Request body for updating a provider configuration."""

    name: str | None = None
    default_model: str | None = None
    api_key_env: str | None = None
    base_url: str | None = None
    timeout_seconds: int | None = None
    max_retries: int | None = None
    enabled: bool | None = None
    extra_params: dict[str, Any] | None = None


class Provider(ProviderCreate):
    """Persisted provider configuration."""

    id: str
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class ProviderResponse(BaseModel):
    """API response for a provider — secrets are masked."""

    id: str
    name: str
    provider_type: ProviderType
    default_model: str
    api_key_env: str
    api_key_set: bool = Field(..., description="Whether the referenced env var is set")
    base_url: str | None = None
    timeout_seconds: int = 60
    max_retries: int = 3
    enabled: bool = True
    extra_params: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ProviderRoleAssignment(BaseModel):
    """Default provider assignment for a role."""

    role: ProviderRole
    provider_id: str
