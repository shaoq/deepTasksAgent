"""FastAPI application factory and entrypoint."""

import logging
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
from deeptasks.core.config import get_settings
from deeptasks.observability.logging import init_logging
from deeptasks.storage.database import Database
from deeptasks.storage.evaluation_store import ensure_evaluation_table

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup/shutdown lifecycle."""
    settings = get_settings()
    logger.info("Application startup begin")
    db = Database()
    try:
        await db.initialize()
        await ensure_evaluation_table(db)
        app.state.db = db
        logger.info(
            "Persistence initialized (database=%s)", settings.database.url
        )
    except Exception:
        logger.exception("Persistence initialization failed")
        raise
    yield
    logger.info("Application shutdown begin")
    await db.close()
    logger.info("Persistence closed")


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


def serve(host: str | None = None, port: int | None = None) -> None:
    """Start the FastAPI service.

    This is the reusable serve entry used by both the legacy bare ``deeptasks``
    command and the new ``deeptasks serve`` sub-command.
    """
    import uvicorn

    settings = get_settings()
    log_level = "DEBUG" if settings.debug else "INFO"
    init_logging(level=log_level)  # type: ignore[arg-type]

    effective_host = host or settings.host
    effective_port = port if port is not None else settings.port

    print(f"Starting DeepTasks service at http://{effective_host}:{effective_port}")
    if settings.debug:
        print("  Debug mode: ON (auto-reload enabled)")

    uvicorn.run(
        "deeptasks.api.app:create_app",
        factory=True,
        host=effective_host,
        port=effective_port,
        reload=settings.debug,
    )


def main() -> None:
    """CLI entrypoint for running the service (legacy bare invocation)."""
    serve()


if __name__ == "__main__":
    main()
