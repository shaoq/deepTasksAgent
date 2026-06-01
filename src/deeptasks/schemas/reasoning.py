"""Schemas for step-level reasoning evaluation, recovery routing, and task lineage.

Defines the four-state workflow status model, evaluator results, routing actions,
recovery metadata, and task lineage tracking used by the Deep Agents reasoning engine.
"""

from datetime import datetime, timezone
from enum import IntEnum, StrEnum
from typing import Any

from pydantic import BaseModel, Field


class WorkflowStatus(StrEnum):
    """Four-state workflow status for step-level evaluation."""

    SUCCESS = "success"
    EXECUTION_ERROR = "execution_error"
    INPUT_DATA_ERROR = "input_data_error"
    JOB_TOO_COMPLICATED_ERROR = "job_too_complicated_error"


class RoutingAction(StrEnum):
    """Recovery action selected after evaluation."""

    CONTINUE = "continue"
    RETRY = "retry"
    BACKTRACK = "backtrack"
    REDECOMPOSE = "re_decompose"
    FAIL = "fail"


class _WorkflowPriority(IntEnum):
    """Numeric priority for status ordering (lower = higher priority)."""

    EXECUTION_ERROR = 0
    INPUT_DATA_ERROR = 1
    JOB_TOO_COMPLICATED_ERROR = 2
    SUCCESS = 3


WORKFLOW_STATUS_PRIORITY: dict[WorkflowStatus, int] = {
    WorkflowStatus.EXECUTION_ERROR: _WorkflowPriority.EXECUTION_ERROR,
    WorkflowStatus.INPUT_DATA_ERROR: _WorkflowPriority.INPUT_DATA_ERROR,
    WorkflowStatus.JOB_TOO_COMPLICATED_ERROR: _WorkflowPriority.JOB_TOO_COMPLICATED_ERROR,
    WorkflowStatus.SUCCESS: _WorkflowPriority.SUCCESS,
}


class EvaluatorLesson(BaseModel):
    """Lesson produced by step-level evaluation for non-success statuses."""

    summary: str = Field(..., description="Concise lesson summary")
    details: str = Field(default="", description="Detailed explanation")
    suggested_fix: str = Field(default="", description="Suggested remediation")
    affected_upstream_step_ids: list[str] = Field(
        default_factory=list, description="Upstream steps implicated by input errors"
    )


class StepEvaluationResult(BaseModel):
    """Result from step-level reasoning evaluation."""

    step_id: str = Field(..., description="The evaluated step")
    run_id: str = Field(default="", description="The run this step belongs to")
    workflow_status: WorkflowStatus = Field(
        ..., description="Classified workflow status"
    )
    evaluation_text: str = Field(default="", description="Evaluation reasoning text")
    lesson: EvaluatorLesson | None = Field(
        default=None, description="Lesson for non-success statuses"
    )
    recommended_action: RoutingAction = Field(
        default=RoutingAction.CONTINUE, description="Suggested recovery action"
    )
    confidence: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Confidence in the evaluation"
    )
    evidence_references: list[str] = Field(
        default_factory=list, description="References to supporting evidence"
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RecoveryMetadata(BaseModel):
    """Recovery state persisted alongside step records."""

    attempt: int = Field(default=0, ge=0, description="Current retry attempt number")
    backtrack_cycle: int = Field(default=0, ge=0, description="Current backtrack cycle")
    redecompose_cycle: int = Field(default=0, ge=0, description="Current re-decomposition cycle")
    last_workflow_status: WorkflowStatus | None = Field(
        default=None, description="Last evaluator workflow status"
    )
    last_lesson: str = Field(default="", description="Last evaluator lesson summary")
    last_routing_action: RoutingAction | None = Field(
        default=None, description="Last routing action taken"
    )


class TaskLineage(BaseModel):
    """Lineage metadata for tasks replaced by re-decomposition."""

    original_task_id: str = Field(..., description="The replaced task")
    replacement_task_ids: list[str] = Field(
        default_factory=list, description="Tasks that replaced the original"
    )
    reason: str = Field(default="re_decomposition", description="Why replacement occurred")
    cycle: int = Field(default=0, description="Re-decomposition cycle number")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RecoveryEvent(BaseModel):
    """Event payload for evaluator-driven recovery decisions."""

    workflow_status: WorkflowStatus
    action: RoutingAction
    lesson: str = Field(default="")
    attempt: int = Field(default=0)
    step_id: str = Field(default="")
    task_id: str = Field(default="")
    affected_step_ids: list[str] = Field(default_factory=list)
    redecompose_cycle: int = Field(default=0)
    backtrack_cycle: int = Field(default=0)
