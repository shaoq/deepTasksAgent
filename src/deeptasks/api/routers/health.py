"""Health and metadata API router."""

from fastapi import APIRouter

from deeptasks import __version__
from deeptasks.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health and metadata."""
    return HealthResponse(
        status="ok",
        version=__version__,
        service="deeptasks-agent",
    )
