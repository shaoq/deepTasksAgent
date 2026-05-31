"""API routes for intent analysis."""

from fastapi import APIRouter, HTTPException, Request

from deeptasks.core.intent_service import IntentAnalysisService
from deeptasks.schemas.intent import (
    ConfidenceThresholds,
    IntentAnalysisRequest,
    IntentAnalysisResult,
)

router = APIRouter(prefix="/intent", tags=["intent"])


def _get_service(request: Request) -> IntentAnalysisService:
    """Create an IntentAnalysisService from the request's database."""
    return IntentAnalysisService(request.app.state.db)


@router.post("/analyze", response_model=IntentAnalysisResult)
async def analyze_intent(
    request: Request,
    data: IntentAnalysisRequest,
) -> IntentAnalysisResult:
    """Analyze user input and return structured intent classification."""
    svc = _get_service(request)
    try:
        result = await svc.analyze(data)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result


@router.get("/thresholds", response_model=ConfidenceThresholds)
async def get_thresholds(request: Request) -> ConfidenceThresholds:
    """Return current confidence thresholds."""
    svc = _get_service(request)
    return svc.thresholds


@router.put("/thresholds", response_model=ConfidenceThresholds)
async def set_thresholds(
    request: Request,
    data: ConfidenceThresholds,
) -> ConfidenceThresholds:
    """Update confidence thresholds."""
    svc = _get_service(request)
    svc.set_thresholds(data)
    return svc.thresholds
