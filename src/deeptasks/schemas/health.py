"""Health and metadata response schemas."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response model for the health endpoint."""

    status: str
    version: str
    service: str
