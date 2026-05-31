"""API routes for tool configuration management."""

from fastapi import APIRouter, HTTPException, Request

from deeptasks.schemas.executor import (
    ToolConfigCreate,
    ToolConfigResponse,
    ToolConfigUpdate,
)

router = APIRouter(prefix="/tools", tags=["tools"])


def _get_service(request: Request):
    from deeptasks.core.tool_service import ToolService

    return ToolService(request.app.state.db)


@router.get("/", response_model=list[ToolConfigResponse])
async def list_tools(request: Request) -> list[ToolConfigResponse]:
    """List all configured tools."""
    svc = _get_service(request)
    return await svc.list_all()


@router.post("/", response_model=ToolConfigResponse, status_code=201)
async def create_tool(request: Request, data: ToolConfigCreate) -> ToolConfigResponse:
    """Create a new tool configuration."""
    svc = _get_service(request)
    return await svc.create(data)


@router.get("/{tool_id}", response_model=ToolConfigResponse)
async def get_tool(request: Request, tool_id: str) -> ToolConfigResponse:
    """Get a specific tool configuration."""
    svc = _get_service(request)
    tool = await svc.get(tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    return tool


@router.patch("/{tool_id}", response_model=ToolConfigResponse)
async def update_tool(request: Request, tool_id: str, data: ToolConfigUpdate) -> ToolConfigResponse:
    """Update a tool configuration."""
    svc = _get_service(request)
    tool = await svc.update(tool_id, data)
    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    return tool


@router.delete("/{tool_id}", status_code=204)
async def delete_tool(request: Request, tool_id: str) -> None:
    """Delete a tool configuration."""
    svc = _get_service(request)
    deleted = await svc.delete(tool_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Tool not found")
