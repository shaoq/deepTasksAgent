"""Executor metadata, permission, and result schemas.

Defines the common abstractions used by the executor registry:
executor types, metadata records, permission requirements,
availability status, and execution results.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ExecutorType(StrEnum):
    """Supported executor backend types."""

    TOOL = "tool"
    MCP = "mcp"
    SKILL = "skill"
    LLM = "llm"
    DEEP_AGENT = "deep_agent"


class Permission(StrEnum):
    """Permission capabilities an executor may require."""

    SHELL = "shell"
    FS_READ = "fs_read"
    FS_WRITE = "fs_write"
    NETWORK = "network"
    EXTERNAL_WRITE = "external_write"


class ExecutorMetadata(BaseModel):
    """Metadata describing a registered executor."""

    executor_type: ExecutorType = Field(..., description="Backend type of this executor")
    name: str = Field(..., description="Unique human-readable executor name")
    enabled: bool = Field(default=True, description="Whether the executor is active")
    capabilities: list[str] = Field(default_factory=list, description="Capability tags for lookup")
    permissions: list[Permission] = Field(default_factory=list, description="Required permissions")
    description: str = Field(default="", description="Human-readable description")
    config_id: str | None = Field(
        default=None, description="Reference to stored configuration record"
    )
    validation_status: str = Field(default="unknown", description="Last validation result")
    validation_error: str | None = Field(default=None, description="Error from last validation")
    execution_status: str = Field(
        default="executable",
        description="Runtime support status: executable, configured, unsupported, or blocked",
    )


class ExecutorAvailability(BaseModel):
    """Availability status for an executor, incorporating policy checks."""

    name: str = Field(..., description="Executor name")
    available: bool = Field(..., description="Whether the executor can be used now")
    requires_approval: bool = Field(default=False, description="Whether user approval is needed")
    approval_reasons: list[str] = Field(
        default_factory=list, description="Reasons approval is required"
    )
    blocked_reasons: list[str] = Field(
        default_factory=list, description="Reasons the executor is blocked"
    )
    metadata: ExecutorMetadata


class ExecutorResult(BaseModel):
    """Result returned from an executor invocation."""

    executor_name: str = Field(..., description="Name of the executor that produced this result")
    success: bool = Field(..., description="Whether execution succeeded")
    output: Any = Field(default=None, description="Primary output data")
    error: str | None = Field(default=None, description="Error message if execution failed")
    artifacts: list[dict[str, Any]] = Field(default_factory=list, description="Produced artifacts")
    facts: list[dict[str, Any]] = Field(default_factory=list, description="Produced facts")
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional execution metadata"
    )
    started_at: datetime | None = None
    finished_at: datetime | None = None


class ToolConfigCreate(BaseModel):
    """Request body for creating a tool configuration."""

    name: str = Field(..., description="Human-readable tool name")
    tool_type: str = Field(..., description="Tool type category")
    command: str | None = Field(default=None, description="Command to invoke the tool")
    args: list[str] = Field(default_factory=list, description="Arguments for the tool command")
    env: dict[str, str] = Field(default_factory=dict, description="Environment variable references")
    enabled: bool = Field(default=True, description="Whether the tool is active")
    capabilities: list[str] = Field(default_factory=list, description="Capability tags")
    permissions: list[Permission] = Field(default_factory=list, description="Required permissions")
    config: dict[str, Any] = Field(default_factory=dict, description="Extra tool configuration")


class ToolConfigUpdate(BaseModel):
    """Request body for updating a tool configuration."""

    name: str | None = None
    tool_type: str | None = None
    command: str | None = None
    args: list[str] | None = None
    env: dict[str, str] | None = None
    enabled: bool | None = None
    capabilities: list[str] | None = None
    permissions: list[Permission] | None = None
    config: dict[str, Any] | None = None


class ToolConfigResponse(BaseModel):
    """API response for a tool configuration."""

    id: str
    name: str
    tool_type: str
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    capabilities: list[str] = Field(default_factory=list)
    permissions: list[Permission] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class McpServerCreate(BaseModel):
    """Request body for creating an MCP server configuration."""

    name: str = Field(..., description="Human-readable MCP server name")
    command: str = Field(..., description="Command to start the MCP server")
    args: list[str] = Field(default_factory=list, description="Command arguments")
    env: dict[str, str] = Field(default_factory=dict, description="Environment variable references")
    enabled: bool = Field(default=True, description="Whether the server is active")
    capabilities: list[str] = Field(default_factory=list, description="Capability tags")
    permissions: list[Permission] = Field(default_factory=list, description="Required permissions")


class McpServerUpdate(BaseModel):
    """Request body for updating an MCP server configuration."""

    name: str | None = None
    command: str | None = None
    args: list[str] | None = None
    env: dict[str, str] | None = None
    enabled: bool | None = None
    capabilities: list[str] | None = None
    permissions: list[Permission] | None = None


class McpServerResponse(BaseModel):
    """API response for an MCP server configuration."""

    id: str
    name: str
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    capabilities: list[str] = Field(default_factory=list)
    permissions: list[Permission] = Field(default_factory=list)
    created_at: datetime
