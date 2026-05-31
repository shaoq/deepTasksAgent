"""API routes for model provider management."""

import os
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from deeptasks.schemas.provider import (
    ProviderCreate,
    ProviderResponse,
    ProviderRole,
    ProviderRoleAssignment,
    ProviderUpdate,
)

router = APIRouter(prefix="/providers", tags=["providers"])


def _get_service(request: Request):
    from deeptasks.core.provider_service import ProviderService

    return ProviderService(request.app.state.db)


def _to_response(provider: Any) -> ProviderResponse:
    """Convert a Provider to a response with masked secrets."""
    api_key_set = provider.api_key_env in os.environ
    return ProviderResponse(
        id=provider.id,
        name=provider.name,
        provider_type=provider.provider_type,
        default_model=provider.default_model,
        api_key_env=provider.api_key_env,
        api_key_set=api_key_set,
        base_url=provider.base_url,
        timeout_seconds=provider.timeout_seconds,
        max_retries=provider.max_retries,
        enabled=provider.enabled,
        extra_params=provider.extra_params,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
    )


@router.get("/", response_model=list[ProviderResponse])
async def list_providers(request: Request) -> list[ProviderResponse]:
    """List all configured model providers."""
    svc = _get_service(request)
    providers = await svc.list_all()
    return [_to_response(p) for p in providers]


@router.post("/", response_model=ProviderResponse, status_code=201)
async def create_provider(request: Request, data: ProviderCreate) -> ProviderResponse:
    """Create a new model provider configuration."""
    svc = _get_service(request)
    provider = await svc.create(data)
    return _to_response(provider)


@router.get("/defaults/", response_model=list[ProviderRoleAssignment])
async def list_provider_defaults(request: Request) -> list[ProviderRoleAssignment]:
    """List provider defaults by role."""
    svc = _get_service(request)
    return await svc.list_role_defaults()


@router.get("/defaults/{role}", response_model=ProviderRoleAssignment)
async def get_provider_default(request: Request, role: ProviderRole) -> ProviderRoleAssignment:
    """Get the configured provider default for a role."""
    svc = _get_service(request)
    provider = await svc.get_default_for_role(role)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider default not found")
    return ProviderRoleAssignment(role=role, provider_id=provider.id)


@router.put("/defaults/{role}", response_model=ProviderRoleAssignment)
async def set_provider_default(
    request: Request,
    role: ProviderRole,
    data: ProviderRoleAssignment,
) -> ProviderRoleAssignment:
    """Assign a provider default for a role."""
    if data.role != role:
        raise HTTPException(status_code=422, detail="Role in path and body must match")
    svc = _get_service(request)
    try:
        return await svc.set_default_for_role(role, data.provider_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{provider_id}", response_model=ProviderResponse)
async def get_provider(request: Request, provider_id: str) -> ProviderResponse:
    """Get a specific provider configuration."""
    svc = _get_service(request)
    provider = await svc.get(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    return _to_response(provider)


@router.patch("/{provider_id}", response_model=ProviderResponse)
async def update_provider(
    request: Request, provider_id: str, data: ProviderUpdate
) -> ProviderResponse:
    """Update a provider configuration."""
    svc = _get_service(request)
    provider = await svc.update(provider_id, data)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    return _to_response(provider)


@router.post("/{provider_id}/disable", response_model=ProviderResponse)
async def disable_provider(request: Request, provider_id: str) -> ProviderResponse:
    """Disable a provider without deleting it."""
    svc = _get_service(request)
    provider = await svc.disable(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    return _to_response(provider)


@router.post("/{provider_id}/validate")
async def validate_provider(request: Request, provider_id: str) -> dict[str, Any]:
    """Validate a provider's configuration and connectivity."""
    svc = _get_service(request)
    return await svc.validate_connectivity(provider_id)
