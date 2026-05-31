"""API routes for run creation, detail, cancellation, approval, retry, and events."""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field

from deeptasks.core.progress import ProgressCalculator
from deeptasks.core.run_service import RunCreationError, RunService, RunStateError

router = APIRouter(prefix="/runs", tags=["runs"])


class RunCreateRequest(BaseModel):
    """Request body for creating runs from a plan."""

    plan_id: str = Field(..., description="ID of the approved plan to run")


class ApprovalRequest(BaseModel):
    """Request body for approving or denying a paused execution."""

    approved: bool = Field(..., description="Whether to approve the execution")
    reason: str = Field(default="", description="Reason for approval or denial")


class RetryRequest(BaseModel):
    """Request body for retrying a failed step."""

    executor_name: str = Field(default="default", description="Executor to use for retry")


class RunResponse(BaseModel):
    """API response for a run."""

    id: str
    plan_id: str | None = None
    task_id: str | None = None
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    created_at: str
    steps: list[dict] = Field(default_factory=list)
    progress: dict | None = None


class RunListResponse(BaseModel):
    """API response listing runs."""

    plan_id: str
    runs: list[dict]


class RunCreateResponse(BaseModel):
    """API response for run creation."""

    run_id: str
    plan_id: str
    task_id: str | None = None
    status: str
    runs: list[dict]
    primary_run_id: str | None = None
    steps: list[dict] = Field(default_factory=list)
    created_at: str


class EventListResponse(BaseModel):
    """API response for run events."""

    run_id: str
    events: list[dict]


def _get_run_service(request: Request) -> RunService:
    return RunService(request.app.state.db)


def _get_progress_calculator(request: Request) -> ProgressCalculator:
    return ProgressCalculator(request.app.state.db)


@router.post("/", response_model=RunCreateResponse, status_code=201)
async def create_run(
    request: Request,
    data: RunCreateRequest,
    background_tasks: BackgroundTasks,
) -> RunCreateResponse:
    """Create runs from an approved plan."""
    svc = _get_run_service(request)
    try:
        result = await svc.create_run_from_plan(data.plan_id)
    except RunCreationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    from deeptasks.workers.local_runner import run_once

    background_tasks.add_task(run_once, request.app.state.db, result["run_id"])
    return RunCreateResponse(**result)


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(request: Request, run_id: str) -> RunResponse:
    """Retrieve run details with steps and progress."""
    svc = _get_run_service(request)
    run_data = await svc.get_run(run_id)
    if not run_data:
        raise HTTPException(status_code=404, detail="Run not found")

    progress_calc = _get_progress_calculator(request)
    progress = await progress_calc.calculate_run_progress(run_id)

    return RunResponse(
        id=run_data["id"],
        plan_id=run_data.get("plan_id"),
        task_id=run_data.get("task_id"),
        status=run_data["status"],
        started_at=run_data.get("started_at"),
        finished_at=run_data.get("finished_at"),
        created_at=run_data["created_at"],
        steps=run_data.get("steps", []),
        progress=progress,
    )


@router.post("/{run_id}/cancel", response_model=RunResponse)
async def cancel_run(request: Request, run_id: str) -> RunResponse:
    """Cancel a running or queued run."""
    svc = _get_run_service(request)
    try:
        result = await svc.cancel_run(run_id)
    except RunStateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not result:
        raise HTTPException(status_code=404, detail="Run not found")

    return RunResponse(
        id=result["id"],
        plan_id=result.get("plan_id"),
        task_id=result.get("task_id"),
        status=result["status"],
        started_at=result.get("started_at"),
        finished_at=result.get("finished_at"),
        created_at=result["created_at"],
    )


@router.post("/{run_id}/approve", response_model=RunResponse)
async def approve_run(request: Request, run_id: str, data: ApprovalRequest) -> RunResponse:
    """Approve or deny a paused execution."""
    svc = _get_run_service(request)
    run_data = await svc.get_run(run_id)
    if not run_data:
        raise HTTPException(status_code=404, detail="Run not found")

    if not data.approved:
        result = await svc.deny_run(run_id, reason=data.reason)
        if not result:
            raise HTTPException(status_code=404, detail="Run not found")
        return RunResponse(
            id=result["id"],
            plan_id=result.get("plan_id"),
            task_id=result.get("task_id"),
            status=result.get("status", ""),
            started_at=result.get("started_at"),
            finished_at=result.get("finished_at"),
            created_at=result["created_at"],
        )
    else:
        result = await svc.approve_run(run_id)

    if not result:
        raise HTTPException(status_code=404, detail="Run not found")

    return RunResponse(
        id=result["id"],
        plan_id=result.get("plan_id"),
        task_id=result.get("task_id"),
        status=result.get("status", ""),
        started_at=result.get("started_at"),
        finished_at=result.get("finished_at"),
        created_at=result["created_at"],
    )


@router.post("/{run_id}/retry", response_model=RunResponse)
async def retry_run(request: Request, run_id: str, data: RetryRequest) -> RunResponse:
    """Retry a failed run by transitioning it back to queued."""
    svc = _get_run_service(request)
    try:
        result = await svc.retry_run(run_id)
    except RunStateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not result:
        raise HTTPException(status_code=404, detail="Run not found")

    return RunResponse(
        id=result["id"],
        plan_id=result.get("plan_id"),
        task_id=result.get("task_id"),
        status=result["status"],
        started_at=result.get("started_at"),
        finished_at=result.get("finished_at"),
        created_at=result["created_at"],
    )


@router.get("/{run_id}/events", response_model=EventListResponse)
async def get_run_events(
    request: Request,
    run_id: str,
    after: str | None = None,
) -> EventListResponse:
    """Retrieve events for a run, optionally after a timestamp."""
    svc = _get_run_service(request)
    run_data = await svc.get_run(run_id)
    if not run_data:
        raise HTTPException(status_code=404, detail="Run not found")

    progress_calc = _get_progress_calculator(request)
    events = await progress_calc.get_run_events(run_id, after)

    return EventListResponse(run_id=run_id, events=events)
