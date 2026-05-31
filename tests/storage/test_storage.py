"""Storage tests for core entity creation and event persistence."""

import pytest

from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore


@pytest.fixture
async def db(tmp_path) -> Database:
    """Create an in-memory database for testing."""
    database = Database(":memory:")
    await database.initialize()
    yield database
    await database.close()


@pytest.fixture
def event_store(db: Database) -> SQLiteEventStore:
    return SQLiteEventStore(db)


class TestDatabaseBootstrap:
    """Tests for database initialization."""

    async def test_initialize_creates_tables(self, db: Database) -> None:
        cursor = await db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row["name"] for row in await cursor.fetchall()}
        assert "plans" in tables
        assert "tasks" in tables
        assert "runs" in tables
        assert "steps" in tables
        assert "events" in tables
        assert "facts" in tables
        assert "artifacts" in tables
        assert "model_configs" in tables
        assert "tool_configs" in tables
        assert "mcp_server_configs" in tables
        assert "skill_records" in tables

    async def test_initialize_idempotent(self, db: Database) -> None:
        await db.initialize()
        cursor = await db.conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'")
        count = (await cursor.fetchone())["count(*)"]
        assert count >= 11

    async def test_conn_raises_before_init(self) -> None:
        database = Database(":memory:")
        with pytest.raises(RuntimeError, match="not initialized"):
            _ = database.conn


class TestEventStore:
    """Tests for append-only event storage."""

    async def test_append_returns_event(self, event_store: SQLiteEventStore) -> None:
        event = await event_store.append(
            run_id="run-1", event_type="progress", payload={"msg": "hello"}
        )
        assert event["id"]
        assert event["run_id"] == "run-1"
        assert event["event_type"] == "progress"
        assert event["payload"] == {"msg": "hello"}
        assert event["timestamp"]

    async def test_append_with_step(self, event_store: SQLiteEventStore) -> None:
        event = await event_store.append(run_id="run-1", event_type="completed", step_id="step-1")
        assert event["step_id"] == "step-1"

    async def test_find_by_run_returns_ordered(self, event_store: SQLiteEventStore) -> None:
        await event_store.append(run_id="run-1", event_type="progress", payload={"n": 1})
        await event_store.append(run_id="run-1", event_type="progress", payload={"n": 2})
        await event_store.append(run_id="run-2", event_type="progress", payload={"n": 3})

        events = await event_store.find_by_run("run-1")
        assert len(events) == 2
        assert events[0]["payload"]["n"] == 1
        assert events[1]["payload"]["n"] == 2

    async def test_find_by_run_empty(self, event_store: SQLiteEventStore) -> None:
        events = await event_store.find_by_run("nonexistent")
        assert events == []

    async def test_find_by_run_since(self, event_store: SQLiteEventStore) -> None:
        e1 = await event_store.append(run_id="run-1", event_type="progress")
        e2 = await event_store.append(run_id="run-1", event_type="progress")

        result = await event_store.find_by_run_since("run-1", e1["timestamp"])
        assert len(result) == 1
        assert result[0]["id"] == e2["id"]

    async def test_append_default_payload(self, event_store: SQLiteEventStore) -> None:
        event = await event_store.append(run_id="run-1", event_type="failed")
        assert event["payload"] == {}
