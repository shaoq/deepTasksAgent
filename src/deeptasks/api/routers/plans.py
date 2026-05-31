"""API routes for plan creation, retrieval, and approval."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from deeptasks.core.planning_service import DAGValidationError, PlanningService
from deeptasks.schemas.planning import (
    DependencyEdge,
    ExecutorHint,
    PlanApprovalRequest,
    PlanGenerationRequest,
    PlanResponse,
    TaskNode,
)

router = APIRouter(prefix="/plans", tags=["plans"])


def _get_service(request: Request) -> PlanningService:
    """Create a PlanningService from the request's database."""
    return PlanningService(request.app.state.db)


def _plan_row_to_response(plan_data: dict[str, Any]) -> PlanResponse:
    """Convert a persisted plan dict to a PlanResponse."""
    task_nodes = []
    for task_dict in plan_data.get("tasks", []):
        deps = _parse_json_field(task_dict.get("dependencies", []), [])
        executor_hint = _parse_json_field(task_dict.get("executor_hint"), None)
        task_nodes.append(
            TaskNode(
                id=task_dict.get("node_id") or task_dict["id"],
                title=task_dict["title"],
                description=task_dict.get("description", ""),
                task_type=task_dict.get("task_type", "generic"),
                executor_hint=ExecutorHint(**executor_hint) if executor_hint else None,
                inputs=_parse_json_field(task_dict.get("inputs", {}), {}),
                expected_outputs=_parse_json_field(task_dict.get("expected_outputs", []), []),
                acceptance_criteria=_parse_json_field(
                    task_dict.get("acceptance_criteria", []), []
                ),
                risk=_parse_json_field(task_dict.get("risk", {}), {}),
                dependencies=deps,
            )
        )

    tags = _parse_json_field(plan_data.get("tags", []), [])
    dependencies = [
        DependencyEdge(
            from_task_id=edge["from_task_id"],
            to_task_id=edge["to_task_id"],
        )
        for edge in plan_data.get("dependencies", [])
    ]

    return PlanResponse(
        id=plan_data["id"],
        title=plan_data["title"],
        description=plan_data.get("description", ""),
        status=plan_data.get("status", "draft"),
        original_input=plan_data.get("original_input", ""),
        intent_analysis=_parse_json_field(plan_data.get("intent_analysis"), None),
        assumptions=_parse_json_field(plan_data.get("assumptions", []), []),
        risk=_parse_json_field(plan_data.get("risk", {}), {}),
        task_nodes=task_nodes,
        dependencies=dependencies,
        approved=plan_data.get("approved", False),
        approval_notes=plan_data.get("approval_notes", ""),
        approved_at=plan_data.get("approved_at"),
        tags=tags,
        created_at=plan_data.get("created_at", ""),
        updated_at=plan_data.get("updated_at", ""),
    )


def _parse_json_field(value: Any, default: Any) -> Any:
    """Parse a JSON-encoded storage field if needed."""
    if value in (None, ""):
        return default
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


@router.post("/", response_model=PlanResponse, status_code=201)
async def create_plan(
    request: Request,
    data: PlanGenerationRequest,
) -> PlanResponse:
    """Generate and persist a task plan from user input."""
    svc = _get_service(request)
    try:
        plan = await svc.generate_plan(data)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DAGValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    intent_analysis = data.intent_analysis if data.intent_analysis else None
    persisted = await svc.persist_plan(
        plan,
        original_input=data.user_input,
        intent_analysis=intent_analysis,
    )

    plan_data = await svc.get_plan(persisted["plan_id"])
    if not plan_data:
        raise HTTPException(status_code=500, detail="Failed to retrieve persisted plan")

    plan_data["approved"] = False
    return _plan_row_to_response(plan_data)


@router.get("/{plan_id}", response_model=PlanResponse)
async def get_plan(request: Request, plan_id: str) -> PlanResponse:
    """Retrieve a persisted plan by ID."""
    svc = _get_service(request)
    plan_data = await svc.get_plan(plan_id)
    if not plan_data:
        raise HTTPException(status_code=404, detail="Plan not found")
    return _plan_row_to_response(plan_data)


@router.post("/{plan_id}/approve", response_model=PlanResponse)
async def approve_plan(
    request: Request,
    plan_id: str,
    data: PlanApprovalRequest,
) -> PlanResponse:
    """Approve or reject a plan."""
    svc = _get_service(request)
    result = await svc.approve_plan(plan_id, data.approved, data.notes)
    if not result:
        raise HTTPException(status_code=404, detail="Plan not found")

    plan_data = await svc.get_plan(plan_id)
    if not plan_data:
        raise HTTPException(status_code=500, detail="Failed to retrieve plan after approval")

    plan_data["approved"] = data.approved
    return _plan_row_to_response(plan_data)
