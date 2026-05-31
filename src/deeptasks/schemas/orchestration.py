"""Orchestration API schemas for plan-level runs and steps."""

from typing import Any

from pydantic import BaseModel, Field


class RunCreateRequest(BaseModel):
    """Request body for creating a plan-level run."""

    plan_id: str = Field(..., description="ID of the approved plan to run")


class ApprovalRequest(BaseModel):
    """Request body for approving or denying a paused execution."""

    approved: bool = Field(..., description="Whether to approve the execution")
    reason: str = Field(default="", description="Reason for approval or denial")


class RetryRequest(BaseModel):
    """Request body for retrying failed or cancelled steps."""

    executor_name: str = Field(default="default", description="Executor to use for retry")


class RunResponse(BaseModel):
    """API response for a run with initialized steps and progress."""

    id: str
    plan_id: str | None = None
    task_id: str | None = None
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    created_at: str
    steps: list[dict[str, Any]] = Field(default_factory=list)
    progress: dict[str, Any] | None = None


class RunListResponse(BaseModel):
    """API response listing runs for a plan."""

    plan_id: str
    runs: list[dict[str, Any]]


class RunCreateResponse(BaseModel):
    """API response for plan-level run creation."""

    run_id: str
    plan_id: str
    task_id: str | None = None
    status: str
    runs: list[dict[str, Any]]
    primary_run_id: str | None = None
    steps: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str


class EventListResponse(BaseModel):
    """API response for run events."""

    run_id: str
    events: list[dict[str, Any]]
