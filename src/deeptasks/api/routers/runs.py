"""API routes for run creation, detail, cancellation, approval, retry, and events."""

import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from deeptasks.core.progress import ProgressCalculator
from deeptasks.core.run_service import RunCreationError, RunService, RunStateError
from deeptasks.schemas.orchestration import (
    ApprovalRequest,
    EventListResponse,
    RetryRequest,
    RunCreateRequest,
    RunCreateResponse,
    RunResponse,
)
from deeptasks.storage.database import Database

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/runs", tags=["runs"])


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
    """Retrieve run details with steps, progress, and evaluation metadata."""
    svc = _get_run_service(request)
    run_data = await svc.get_run(run_id)
    if not run_data:
        raise HTTPException(status_code=404, detail="Run not found")

    progress_calc = _get_progress_calculator(request)
    progress = await progress_calc.calculate_run_progress(run_id)

    # Enrich steps with evaluation and recovery metadata (7.1)
    steps = await _enrich_steps_with_evaluations(
        request.app.state.db, run_data.get("steps", [])
    )

    return RunResponse(
        id=run_data["id"],
        plan_id=run_data.get("plan_id"),
        task_id=run_data.get("task_id"),
        status=run_data["status"],
        started_at=run_data.get("started_at"),
        finished_at=run_data.get("finished_at"),
        created_at=run_data["created_at"],
        steps=steps,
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


async def _enrich_steps_with_evaluations(db: Database, steps: list[dict]) -> list[dict]:
    """Enrich step records with evaluation and recovery metadata (7.1).

    Adds step_evaluation and recovery_metadata fields to each step
    without breaking existing clients.
    """
    from deeptasks.core.step_evaluator import StepEvaluatorService

    svc = StepEvaluatorService(db)
    enriched_steps = []

    for step in steps:
        step = {**step}  # shallow copy to avoid mutating input
        step_id = step.get("id", "")

        # Attach evaluation summary
        step["step_evaluation"] = await _get_step_evaluation_summary(svc, step_id)

        # Attach recovery metadata
        raw_metadata = step.get("recovery_metadata", "{}")
        if isinstance(raw_metadata, str):
            try:
                step["recovery_metadata"] = json.loads(raw_metadata)
            except (json.JSONDecodeError, TypeError):
                step["recovery_metadata"] = {}

        # Attach task lineage
        raw_lineage = step.get("task_lineage", "[]")
        if isinstance(raw_lineage, str):
            try:
                step["task_lineage"] = json.loads(raw_lineage)
            except (json.JSONDecodeError, TypeError):
                step["task_lineage"] = []

        enriched_steps.append(step)

    return enriched_steps


async def _get_step_evaluation_summary(svc: "StepEvaluatorService", step_id: str) -> dict | None:
    """Get the latest evaluation summary for a step."""
    from deeptasks.core.step_evaluator import StepEvaluatorService

    try:
        result = await svc.get_step_evaluation(step_id)
    except Exception:
        logger.exception("Failed to fetch evaluation for step %s", step_id)
        return None

    if not result:
        return None

    return {
        "workflow_status": result.workflow_status.value,
        "evaluation_text": result.evaluation_text,
        "lesson": result.lesson.model_dump() if result.lesson else None,
        "recommended_action": result.recommended_action.value,
        "confidence": result.confidence,
    }
