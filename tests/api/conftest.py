"""Shared API test fixtures with lifespan-aware DB initialization."""

import pytest
from httpx import ASGITransport, AsyncClient

from deeptasks.api.app import create_app
from deeptasks.storage.database import Database
from deeptasks.storage.evaluation_store import ensure_evaluation_table


@pytest.fixture
async def client():
    """Create a test client with an initialized in-memory database."""
    app = create_app()
    db = Database(":memory:")
    await db.initialize()
    app.state.db = db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await db.close()


@pytest.fixture
async def management_client():
    """Create a test client with evaluation-enabled management routes."""
    app = create_app()
    db = Database(":memory:")
    await db.initialize()
    await ensure_evaluation_table(db)
    app.state.db = db

    from deeptasks.api.routers.management import router as mgmt_router

    app.include_router(mgmt_router)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await db.close()
