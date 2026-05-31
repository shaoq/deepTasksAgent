"""Task planning schemas for DAG-based plan generation.

Defines models for task nodes, dependency edges, executor hints,
acceptance criteria, and the full plan generation result.
"""

from typing import Any

from pydantic import BaseModel, Field

from deeptasks.schemas.enums import PlanStatus
from deeptasks.schemas.intent import RiskMetadata


class DependencyEdge(BaseModel):
    """A directed dependency between two task nodes."""

    from_task_id: str = Field(..., description="Source task ID (must complete first)")
    to_task_id: str = Field(..., description="Target task ID (depends on source)")


class ExecutorHint(BaseModel):
    """Hint for executor selection, resolved at run time."""

    executor_type: str = Field(
        ..., description="Suggested executor type (tool, mcp, skill, llm, deep_agent)"
    )
    name: str | None = Field(default=None, description="Specific executor name if known")
    capabilities: list[str] = Field(default_factory=list, description="Required capability tags")
    reason: str = Field(default="", description="Why this executor is suggested")


class AcceptanceCriteria(BaseModel):
    """Conditions that must be met for a task to be considered complete."""

    description: str = Field(..., description="Human-readable criterion")
    validation_method: str = Field(
        default="manual", description="How to verify: manual, automated, llm_review"
    )


class TaskNode(BaseModel):
    """A single task node within a plan DAG."""

    id: str = Field(..., description="Unique task node identifier within the plan")
    title: str = Field(..., description="Human-readable task title")
    description: str = Field(default="", description="Detailed task description")
    task_type: str = Field(default="generic", description="Task type classification")
    executor_hint: ExecutorHint | None = Field(default=None)
    inputs: dict[str, Any] = Field(default_factory=dict, description="Required inputs")
    expected_outputs: list[str] = Field(
        default_factory=list, description="Expected output descriptions"
    )
    acceptance_criteria: list[AcceptanceCriteria] = Field(default_factory=list)
    risk: RiskMetadata = Field(default_factory=RiskMetadata)
    dependencies: list[str] = Field(
        default_factory=list, description="IDs of tasks that must complete first"
    )


class PlanGenerationRequest(BaseModel):
    """Request body for generating a plan from analyzed intent."""

    user_input: str = Field(..., min_length=1, description="Original user input")
    intent_analysis: dict[str, Any] | None = Field(
        default=None, description="Prior intent analysis result"
    )
    context: dict[str, Any] = Field(default_factory=dict, description="Additional planning context")


class GeneratedPlan(BaseModel):
    """Output of model-backed task DAG generation."""

    title: str = Field(..., description="Human-readable plan title")
    description: str = Field(default="", description="Plan overview")
    task_nodes: list[TaskNode] = Field(
        default_factory=list, description="All task nodes in the DAG"
    )
    dependencies: list[DependencyEdge] = Field(
        default_factory=list, description="Directed dependency edges"
    )
    risk: RiskMetadata = Field(
        default_factory=RiskMetadata, description="Plan-level risk assessment"
    )
    assumptions: list[str] = Field(
        default_factory=list, description="Assumptions made during planning"
    )


class PlanResponse(BaseModel):
    """API response for a persisted plan with its task nodes."""

    id: str
    title: str
    description: str = ""
    status: PlanStatus = PlanStatus.DRAFT
    original_input: str = ""
    intent_analysis: dict[str, Any] | None = None
    assumptions: list[str] = Field(default_factory=list)
    risk: RiskMetadata = Field(default_factory=RiskMetadata)
    task_nodes: list[TaskNode] = Field(default_factory=list)
    dependencies: list[DependencyEdge] = Field(default_factory=list)
    approved: bool = False
    approval_notes: str = ""
    approved_at: str | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class PlanApprovalRequest(BaseModel):
    """Request body for approving a plan."""

    approved: bool = Field(..., description="Whether the plan is approved")
    notes: str = Field(default="", description="Optional approval or rejection notes")
