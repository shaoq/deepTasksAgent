"""FastAPI application factory and entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from deeptasks.api.routers import health as health_router
from deeptasks.api.routers import intent as intent_router
from deeptasks.api.routers import management as management_router
from deeptasks.api.routers import mcp_servers as mcp_servers_router
from deeptasks.api.routers import plans as plans_router
from deeptasks.api.routers import providers as providers_router
from deeptasks.api.routers import runs as runs_router
from deeptasks.api.routers import skills as skills_router
from deeptasks.api.routers import tools as tools_router
from deeptasks.storage.database import Database
from deeptasks.storage.evaluation_store import ensure_evaluation_table


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup/shutdown lifecycle."""
    db = Database()
    await db.initialize()
    await ensure_evaluation_table(db)
    app.state.db = db
    yield
    await db.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="DeepTasks Agent",
        version="0.1.0",
        description="Local AI task orchestration service",
        lifespan=lifespan,
    )
    app.include_router(health_router.router)
    app.include_router(providers_router.router)
    app.include_router(tools_router.router)
    app.include_router(mcp_servers_router.router)
    app.include_router(skills_router.router)
    app.include_router(intent_router.router)
    app.include_router(plans_router.router)
    app.include_router(runs_router.router)
    app.include_router(management_router.router)
    return app


def main() -> None:
    """CLI entrypoint for running the service."""
    import uvicorn

    uvicorn.run(
        "deeptasks.api.app:create_app",
        factory=True,
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
