"""Shared domain schemas for core entities.

Provides Pydantic models for plans, tasks, runs, steps, events, facts,
artifacts, model/tool/MCP/skill config records.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from deeptasks.schemas.enums import EventType, PlanStatus, RunStatus, StepStatus, TaskStatus

# --- Plans ---


class PlanCreate(BaseModel):
    """Request body for creating a plan."""

    title: str = Field(..., description="Human-readable plan title")
    description: str = Field(default="", description="Detailed plan description")
    tags: list[str] = Field(default_factory=list, description="Freeform tags")


class Plan(PlanCreate):
    """Persisted plan entity."""

    id: str
    status: PlanStatus = Field(default=PlanStatus.DRAFT)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


# --- Tasks ---


class TaskCreate(BaseModel):
    """Request body for creating a task within a plan."""

    plan_id: str
    title: str
    description: str = ""
    parent_task_id: str | None = Field(
        default=None, description="Parent task for hierarchical decomposition"
    )
    dependencies: list[str] = Field(
        default_factory=list, description="IDs of tasks that must complete first"
    )
    order: int = Field(default=0, description="Execution order within the plan")


class Task(TaskCreate):
    """Persisted task entity."""

    id: str
    status: TaskStatus = Field(default=TaskStatus.PENDING)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


# --- Runs ---


class RunCreate(BaseModel):
    """Request body for creating a run."""

    task_id: str


class Run(BaseModel):
    """Persisted run entity — a single execution attempt of a task."""

    id: str
    task_id: str
    status: RunStatus = Field(default=RunStatus.QUEUED)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=datetime.now)


# --- Steps ---


class StepCreate(BaseModel):
    """Request body for creating a step within a run."""

    run_id: str
    executor_type: str = Field(..., description="Type of executor handling this step")
    description: str = ""


class Step(StepCreate):
    """Persisted step entity."""

    id: str
    status: StepStatus = Field(default=StepStatus.PENDING)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=datetime.now)


# --- Events ---


class EventCreate(BaseModel):
    """Request body for recording an event."""

    run_id: str
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)
    step_id: str | None = None


class Event(BaseModel):
    """Persisted append-only event."""

    id: str
    run_id: str
    step_id: str | None = None
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)


# --- Facts ---


class FactCreate(BaseModel):
    """Request body for recording a fact."""

    run_id: str
    key: str
    value: Any
    source: str = Field(default="agent", description="Origin of the fact")


class Fact(BaseModel):
    """Persisted fact discovered during execution."""

    id: str
    run_id: str
    key: str
    value: Any
    source: str = "agent"
    created_at: datetime = Field(default_factory=datetime.now)


# --- Artifacts ---


class ArtifactCreate(BaseModel):
    """Request body for creating an artifact."""

    run_id: str
    name: str
    artifact_type: str = Field(..., description="MIME type or custom type tag")
    content: str = Field(default="", description="Inline content or storage path")
    metadata: dict[str, Any] = Field(default_factory=dict)


class Artifact(BaseModel):
    """Persisted artifact produced during execution."""

    id: str
    run_id: str
    name: str
    artifact_type: str
    content: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)


# --- Config Records ---


class ModelConfig(BaseModel):
    """LLM model provider configuration."""

    id: str
    provider: str = Field(..., description="Provider name (e.g. openai, anthropic)")
    model: str = Field(..., description="Model identifier")
    api_key_ref: str = Field(..., description="Environment variable name holding the API key")
    base_url: str | None = None
    extra_params: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)


class ToolConfig(BaseModel):
    """External tool configuration."""

    id: str
    name: str
    tool_type: str = Field(..., description="Tool type category")
    config: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)


class McpServerConfig(BaseModel):
    """MCP server configuration record."""

    id: str
    name: str
    command: str = Field(..., description="Command to start the MCP server")
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)


class SkillRecord(BaseModel):
    """SKILL.md metadata record."""

    id: str
    name: str
    file_path: str = Field(..., description="Path to the SKILL.md file")
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
