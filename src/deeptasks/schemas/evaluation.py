"""Evaluation schemas for completion scoring, evidence, and recommendations.

Defines Pydantic models for deterministic and model-backed run evaluation,
including scores, evidence items, missing items, residual risks, and
the final recommendation action.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Recommendation(StrEnum):
    """Recommended next action after evaluation."""

    COMPLETE = "complete"
    CONTINUE = "continue"
    NEEDS_REVIEW = "needs_review"


class EvidenceItem(BaseModel):
    """A single piece of evidence supporting evaluation."""

    source: str = Field(..., description="Origin: task, artifact, fact, event, or model")
    source_id: str = Field(default="", description="ID of the source entity")
    description: str = Field(..., description="Human-readable evidence description")
    confidence: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Confidence in this evidence"
    )


class MissingItem(BaseModel):
    """An unmet acceptance criterion or expected output."""

    criterion: str = Field(..., description="The unmet acceptance criterion or expected output")
    category: str = Field(
        default="acceptance", description="Category: acceptance, output, or evidence"
    )
    severity: str = Field(default="medium", description="Severity: low, medium, high")


class ResidualRisk(BaseModel):
    """A remaining risk after evaluation."""

    description: str = Field(..., description="Description of the residual risk")
    severity: str = Field(default="medium", description="Severity: low, medium, high")
    category: str = Field(default="general", description="Risk category")
    mitigation: str = Field(default="", description="Suggested mitigation")


class EvaluationScore(BaseModel):
    """Scores produced by evaluation."""

    completion: float = Field(default=0.0, ge=0.0, le=1.0, description="Fraction of criteria met")
    quality: float = Field(default=0.0, ge=0.0, le=1.0, description="Overall quality assessment")


class EvaluationResult(BaseModel):
    """Full evaluation result for a run."""

    run_id: str
    evaluation_type: str = Field(
        default="deterministic", description="deterministic or model_backed"
    )
    scores: EvaluationScore
    evidence: list[EvidenceItem] = Field(default_factory=list)
    missing_items: list[MissingItem] = Field(default_factory=list)
    risks: list[ResidualRisk] = Field(default_factory=list)
    recommendation: Recommendation = Field(default=Recommendation.NEEDS_REVIEW)
    model_feedback: str | None = Field(default=None, description="Optional LLM review text")
    created_at: datetime = Field(default_factory=datetime.now)


class EvaluationRecord(BaseModel):
    """Immutable persisted evaluation record linked to a run."""

    id: str
    run_id: str
    plan_id: str = Field(default="")
    evaluation_type: str = Field(default="deterministic")
    scores: EvaluationScore
    evidence: list[EvidenceItem] = Field(default_factory=list)
    missing_items: list[MissingItem] = Field(default_factory=list)
    risks: list[ResidualRisk] = Field(default_factory=list)
    recommendation: Recommendation = Field(default=Recommendation.NEEDS_REVIEW)
    model_feedback: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)


class EvaluationRequest(BaseModel):
    """Request body for triggering a run evaluation."""

    run_id: str = Field(..., description="The run to evaluate")
    use_model: bool = Field(default=False, description="Whether to include model-backed review")
    provider_id: str | None = Field(default=None, description="Specific model provider to use")
