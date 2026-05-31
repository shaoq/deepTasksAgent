"""API routes for MCP server configuration management."""

from fastapi import APIRouter, HTTPException, Request

from deeptasks.schemas.executor import (
    McpServerCreate,
    McpServerResponse,
    McpServerUpdate,
)

router = APIRouter(prefix="/mcp-servers", tags=["mcp-servers"])


def _get_service(request: Request):
    from deeptasks.core.mcp_service import McpServerService

    return McpServerService(request.app.state.db)


@router.get("/", response_model=list[McpServerResponse])
async def list_mcp_servers(request: Request) -> list[McpServerResponse]:
    """List all configured MCP servers."""
    svc = _get_service(request)
    return await svc.list_all()


@router.post("/", response_model=McpServerResponse, status_code=201)
async def create_mcp_server(request: Request, data: McpServerCreate) -> McpServerResponse:
    """Create a new MCP server configuration (does not start the server)."""
    svc = _get_service(request)
    return await svc.create(data)


@router.get("/{server_id}", response_model=McpServerResponse)
async def get_mcp_server(request: Request, server_id: str) -> McpServerResponse:
    """Get a specific MCP server configuration."""
    svc = _get_service(request)
    server = await svc.get(server_id)
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return server


@router.patch("/{server_id}", response_model=McpServerResponse)
async def update_mcp_server(
    request: Request, server_id: str, data: McpServerUpdate
) -> McpServerResponse:
    """Update an MCP server configuration."""
    svc = _get_service(request)
    server = await svc.update(server_id, data)
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return server


@router.delete("/{server_id}", status_code=204)
async def delete_mcp_server(request: Request, server_id: str) -> None:
    """Delete an MCP server configuration."""
    svc = _get_service(request)
    deleted = await svc.delete(server_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="MCP server not found")
