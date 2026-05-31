"""Intent analysis schemas for structured user input classification.

Defines models for intent categories, confidence thresholds, risk metadata,
clarification handling, and the full intent analysis result.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class IntentCategory(StrEnum):
    """Classification categories for user input."""

    TASKABLE = "taskable"
    QUESTION = "question"
    CONFIG_REQUEST = "config_request"
    MANAGEMENT_QUERY = "management_query"
    AMBIGUOUS = "ambiguous"
    UNSAFE = "unsafe"


class RiskLevel(StrEnum):
    """Risk severity levels for side-effecting operations."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExecutionRecommendation(StrEnum):
    """Recommended next action based on confidence analysis."""

    CLARIFY = "clarify"
    DRAFT_PLAN = "draft_plan"
    CREATE_PLAN = "create_plan"
    EXECUTION_READY = "execution_ready"


class RiskIndicator(StrEnum):
    """Specific risk indicators detected in user input."""

    FILESYSTEM_WRITE = "filesystem_write"
    SHELL_EXECUTION = "shell_execution"
    EXTERNAL_WRITE = "external_write"
    DESTRUCTIVE_OPERATION = "destructive_operation"
    UNCLEAR_SCOPE = "unclear_scope"


class ConfidenceThresholds(BaseModel):
    """Configurable thresholds that control intent-based behavior.

    - Below clarification: ask questions, do not plan.
    - At or above draft: create a draft plan.
    - At or above formal: create a formal plan.
    - At or above execution: mark plan as execution-ready (subject to policy).
    """

    clarification: float = Field(default=0.4, ge=0.0, le=1.0)
    draft_plan: float = Field(default=0.55, ge=0.0, le=1.0)
    formal_plan: float = Field(default=0.7, ge=0.0, le=1.0)
    execution_ready: float = Field(default=0.85, ge=0.0, le=1.0)


class RiskMetadata(BaseModel):
    """Risk assessment metadata for side-effecting operations."""

    level: RiskLevel = Field(default=RiskLevel.NONE)
    indicators: list[RiskIndicator] = Field(default_factory=list)
    details: list[str] = Field(default_factory=list)
    requires_approval: bool = Field(default=False)

    @model_validator(mode="after")
    def _sync_approval_from_level(self) -> "RiskMetadata":
        """Auto-set requires_approval when level is HIGH or CRITICAL."""
        if self.level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            self.requires_approval = True
        return self


class IntentAnalysisRequest(BaseModel):
    """Request body for intent analysis."""

    user_input: str = Field(..., min_length=1, description="Raw user input text")
    context: dict[str, Any] = Field(default_factory=dict, description="Optional context metadata")


class IntentAnalysisResult(BaseModel):
    """Structured output from intent analysis."""

    category: IntentCategory
    goal: str = Field(default="", description="Normalized goal statement")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score 0-1")
    constraints: list[str] = Field(default_factory=list)
    expected_outputs: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    risk: RiskMetadata = Field(default_factory=RiskMetadata)
    recommendation: ExecutionRecommendation
    clarification_questions: list[str] = Field(default_factory=list)
    original_input: str = Field(default="", description="Preserved original user input")


def determine_recommendation(
    confidence: float,
    thresholds: ConfidenceThresholds,
    risk: RiskMetadata,
) -> ExecutionRecommendation:
    """Determine the execution recommendation from confidence and risk.

    Args:
        confidence: The confidence score from intent analysis.
        thresholds: Configurable confidence thresholds.
        risk: Risk metadata for the operation.

    Returns:
        The recommended next action.
    """
    if confidence < thresholds.clarification:
        return ExecutionRecommendation.CLARIFY
    if confidence < thresholds.draft_plan:
        return ExecutionRecommendation.CLARIFY
    if confidence < thresholds.formal_plan:
        return ExecutionRecommendation.DRAFT_PLAN
    if risk.requires_approval or risk.level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
        return ExecutionRecommendation.CREATE_PLAN
    if confidence >= thresholds.execution_ready:
        return ExecutionRecommendation.EXECUTION_READY
    return ExecutionRecommendation.CREATE_PLAN
