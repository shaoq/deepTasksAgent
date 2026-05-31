"""Management API router for listing tasks, plans, runs, steps, and progress.

Provides endpoints for inspecting run state, progress summaries,
fact/artifact retrieval, and result summaries.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from deeptasks.core.evaluation_service import EvaluationService
from deeptasks.storage.evaluation_store import ensure_evaluation_table
from deeptasks.storage.repositories import EvaluationRecordRepository

router = APIRouter(prefix="/management", tags=["management"])


def _get_db(request: Request) -> Any:
    """Extract the database from app state."""
    return request.app.state.db


async def _get_service(request: Request) -> EvaluationService:
    """Create an EvaluationService and ensure tables exist."""
    db = _get_db(request)
    await ensure_evaluation_table(db)
    return EvaluationService(db)


# --- Task 2.1: Listing endpoints ---


@router.get("/plans", response_model=list[dict[str, Any]])
async def list_plans(request: Request) -> list[dict[str, Any]]:
    """List all plans."""
    db = _get_db(request)
    cursor = await db.conn.execute("SELECT * FROM plans ORDER BY created_at DESC")
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


@router.get("/plans/{plan_id}/tasks", response_model=list[dict[str, Any]])
async def list_tasks_by_plan(request: Request, plan_id: str) -> list[dict[str, Any]]:
    """List all tasks for a plan."""
    db = _get_db(request)
    cursor = await db.conn.execute(
        "SELECT * FROM tasks WHERE plan_id = ? ORDER BY sort_order ASC",
        (plan_id,),
    )
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


@router.get("/tasks", response_model=list[dict[str, Any]])
async def list_all_tasks(request: Request) -> list[dict[str, Any]]:
    """List all tasks across plans."""
    db = _get_db(request)
    cursor = await db.conn.execute("SELECT * FROM tasks ORDER BY created_at DESC")
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


@router.get("/runs", response_model=list[dict[str, Any]])
async def list_runs(request: Request, status: str | None = None) -> list[dict[str, Any]]:
    """List runs, optionally filtered by status."""
    db = _get_db(request)
    if status:
        cursor = await db.conn.execute(
            "SELECT * FROM runs WHERE status = ? ORDER BY created_at DESC",
            (status,),
        )
    else:
        cursor = await db.conn.execute("SELECT * FROM runs ORDER BY created_at DESC")
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


@router.get("/runs/{run_id}/steps", response_model=list[dict[str, Any]])
async def list_steps(request: Request, run_id: str) -> list[dict[str, Any]]:
    """List all steps for a run."""
    db = _get_db(request)
    cursor = await db.conn.execute(
        "SELECT * FROM steps WHERE run_id = ? ORDER BY created_at ASC",
        (run_id,),
    )
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


# --- Task 2.2: Progress summary ---


@router.get("/runs/{run_id}/progress", response_model=dict[str, Any])
async def get_run_progress(request: Request, run_id: str) -> dict[str, Any]:
    """Get summarized progress for a run."""
    db = _get_db(request)

    cursor = await db.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
    run_row = await cursor.fetchone()
    if not run_row:
        raise HTTPException(status_code=404, detail="Run not found")
    run = dict(run_row)

    cursor = await db.conn.execute(
        "SELECT * FROM steps WHERE run_id = ? ORDER BY created_at ASC",
        (run_id,),
    )
    steps = [dict(row) for row in await cursor.fetchall()]

    cursor = await db.conn.execute(
        "SELECT * FROM events WHERE run_id = ? ORDER BY timestamp DESC LIMIT 1",
        (run_id,),
    )
    latest_event_row = await cursor.fetchone()
    latest_event = _serialize_event(dict(latest_event_row) if latest_event_row else None)

    total_steps = len(steps)
    completed_steps = sum(1 for s in steps if s.get("status") == "completed")
    failed_steps = sum(1 for s in steps if s.get("status") == "failed")
    running_steps = sum(1 for s in steps if s.get("status") == "running")
    pending_steps = sum(1 for s in steps if s.get("status") == "pending")
    paused_steps = sum(1 for s in steps if s.get("status") == "paused")
    cancelled_steps = sum(1 for s in steps if s.get("status") == "cancelled")

    current_step = None
    for step in steps:
        if step.get("status") in ("running", "paused"):
            current_step = step
            break

    blocked_reason = None
    if latest_event and latest_event.get("event_type") == "approval_requested":
        payload = latest_event.get("payload", {})
        reasons = payload.get("reasons") if isinstance(payload, dict) else None
        blocked_reason = ", ".join(reasons) if reasons else "Approval pending"

    progress_ratio = completed_steps / total_steps if total_steps > 0 else 0.0

    return {
        "run_id": run_id,
        "status": run.get("status", "unknown"),
        "total_steps": total_steps,
        "completed_steps": completed_steps,
        "failed_steps": failed_steps,
        "running_steps": running_steps,
        "pending_steps": pending_steps,
        "paused_steps": paused_steps,
        "cancelled_steps": cancelled_steps,
        "progress_ratio": round(progress_ratio, 3),
        "current_step": current_step,
        "latest_event": latest_event,
        "blocked_reason": blocked_reason,
    }


# --- Task 2.3: Fact and artifact retrieval ---


@router.get("/runs/{run_id}/facts", response_model=list[dict[str, Any]])
async def get_run_facts(request: Request, run_id: str) -> list[dict[str, Any]]:
    """Retrieve all facts for a run."""
    db = _get_db(request)
    cursor = await db.conn.execute(
        "SELECT * FROM facts WHERE run_id = ? ORDER BY created_at ASC",
        (run_id,),
    )
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


@router.get("/runs/{run_id}/artifacts", response_model=list[dict[str, Any]])
async def get_run_artifacts(request: Request, run_id: str) -> list[dict[str, Any]]:
    """Retrieve artifact metadata and references for a run."""
    db = _get_db(request)
    cursor = await db.conn.execute(
        "SELECT id, run_id, name, artifact_type, metadata, created_at FROM artifacts WHERE run_id = ? ORDER BY created_at ASC",
        (run_id,),
    )
    rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


@router.get("/facts/{fact_id}", response_model=dict[str, Any])
async def get_fact(request: Request, fact_id: str) -> dict[str, Any]:
    """Retrieve a single fact by ID."""
    db = _get_db(request)
    cursor = await db.conn.execute("SELECT * FROM facts WHERE id = ?", (fact_id,))
    row = await cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Fact not found")
    return dict(row)


@router.get("/artifacts/{artifact_id}", response_model=dict[str, Any])
async def get_artifact(request: Request, artifact_id: str) -> dict[str, Any]:
    """Retrieve an artifact by ID including content."""
    db = _get_db(request)
    cursor = await db.conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,))
    row = await cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return dict(row)


# --- Task 2.4: Result summary and evaluation retrieval ---


@router.get("/runs/{run_id}/summary", response_model=dict[str, Any])
async def get_run_summary(request: Request, run_id: str) -> dict[str, Any]:
    """Get a final result summary for a run.

    Returns final status, produced artifacts, key facts, evaluation
    recommendation, and remaining risks.
    """
    db = _get_db(request)
    svc = await _get_service(request)

    cursor = await db.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
    run_row = await cursor.fetchone()
    if not run_row:
        raise HTTPException(status_code=404, detail="Run not found")
    run = dict(run_row)

    cursor = await db.conn.execute(
        "SELECT id, run_id, name, artifact_type, metadata, created_at FROM artifacts WHERE run_id = ?",
        (run_id,),
    )
    artifacts = [_row_to_dict(row) for row in await cursor.fetchall()]

    cursor = await db.conn.execute(
        "SELECT * FROM facts WHERE run_id = ?",
        (run_id,),
    )
    facts = [_row_to_dict(row) for row in await cursor.fetchall()]

    evaluation = await svc.get_evaluation(run_id)

    result: dict[str, Any] = {
        "run_id": run_id,
        "status": run.get("status", "unknown"),
        "artifacts": artifacts,
        "key_facts": facts,
        "started_at": run.get("started_at"),
        "finished_at": run.get("finished_at"),
    }

    if evaluation:
        result["evaluation"] = {
            "recommendation": evaluation.recommendation.value,
            "completion_score": evaluation.scores.completion,
            "quality_score": evaluation.scores.quality,
            "missing_items": [m.model_dump() for m in evaluation.missing_items],
            "risks": [r.model_dump() for r in evaluation.risks],
            "model_feedback": evaluation.model_feedback,
        }
    else:
        result["evaluation"] = None

    return result


@router.get("/runs/{run_id}/evaluation", response_model=dict[str, Any])
async def get_evaluation(request: Request, run_id: str) -> dict[str, Any]:
    """Retrieve the evaluation for a run.

    Returns the stored evaluation if available, otherwise computes
    a new deterministic evaluation and persists it.
    """
    svc = await _get_service(request)

    evaluation = await svc.get_evaluation(run_id)
    if not evaluation:
        evaluation = await svc.evaluate_and_persist(run_id)

    return evaluation.model_dump()


@router.post("/runs/{run_id}/evaluate", response_model=dict[str, Any])
async def trigger_evaluation(request: Request, run_id: str) -> dict[str, Any]:
    """Trigger a fresh evaluation for a run and persist the result."""
    svc = await _get_service(request)
    evaluation = await svc.evaluate_and_persist(run_id)
    return evaluation.model_dump()


@router.get("/evaluations/{evaluation_id}", response_model=dict[str, Any])
async def get_evaluation_by_id(request: Request, evaluation_id: str) -> dict[str, Any]:
    """Retrieve a specific evaluation record by ID."""
    db = _get_db(request)
    await ensure_evaluation_table(db)
    cursor = await db.conn.execute(
        "SELECT * FROM evaluations WHERE id = ?",
        (evaluation_id,),
    )
    row = await cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    record = EvaluationRecordRepository._row_to_record(row)
    return record.model_dump()


# --- Helpers ---


def _row_to_dict(row: object) -> dict[str, Any]:
    """Convert a database row to a plain dict."""
    return dict(row)


def _serialize_event(event: dict | None) -> dict | None:
    """Serialize event data for JSON response."""
    if not event:
        return None
    result = dict(event)
    if "payload" in result and isinstance(result["payload"], str):
        import json

        try:
            result["payload"] = json.loads(result["payload"])
        except (json.JSONDecodeError, TypeError):
            result["payload"] = {}
    return result
