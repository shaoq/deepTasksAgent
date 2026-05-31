"""Shared fixtures for evaluation and management tests."""

import pytest

from deeptasks.core.evaluation_service import EvaluationService
from deeptasks.storage.database import Database
from deeptasks.storage.evaluation_store import ensure_evaluation_table


@pytest.fixture
async def db() -> Database:
    """Create an in-memory database with evaluation table."""
    database = Database(":memory:")
    await database.initialize()
    await ensure_evaluation_table(database)
    yield database
    await database.close()


@pytest.fixture
def evaluation_service(db: Database) -> EvaluationService:
    """Create an EvaluationService backed by the test database."""
    return EvaluationService(db)


async def seed_completed_run(
    db: Database,
    run_id: str = "run-1",
    task_id: str = "task-1",
    plan_id: str = "plan-1",
) -> None:
    """Seed a completed run with a completed step, fact, and artifact."""
    now = "2025-01-01T00:00:00"
    await db.conn.execute(
        "INSERT INTO plans (id, title, description, status, tags, created_at, updated_at) "
        "VALUES (?, ?, '', 'active', '[]', ?, ?)",
        (plan_id, "Test Plan", now, now),
    )
    await db.conn.execute(
        "INSERT INTO tasks (id, plan_id, title, description, status, sort_order, dependencies, created_at, updated_at) "
        "VALUES (?, ?, 'Test Task', '', 'completed', 0, '[]', ?, ?)",
        (task_id, plan_id, now, now),
    )
    await db.conn.execute(
        "INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at) "
        "VALUES (?, ?, 'completed', ?, ?, ?)",
        (run_id, task_id, now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO steps (id, run_id, executor_type, description, status, started_at, finished_at, created_at) "
        "VALUES (?, ?, 'llm', 'test step', 'completed', ?, ?, ?)",
        ("step-1", run_id, now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO facts (id, run_id, key, value, source, created_at) VALUES (?, ?, ?, ?, 'agent', ?)",
        ("fact-1", run_id, "result", "success", now),
    )
    await db.conn.execute(
        "INSERT INTO artifacts (id, run_id, name, artifact_type, content, metadata, created_at) "
        "VALUES (?, ?, 'output.txt', 'text/plain', 'hello world', '{}', ?)",
        ("artifact-1", run_id, now),
    )
    await db.conn.execute(
        "INSERT INTO events (id, run_id, step_id, event_type, payload, timestamp) "
        "VALUES (?, ?, ?, 'completed', '{}', ?)",
        ("event-1", run_id, "step-1", now),
    )
    await db.conn.commit()


async def seed_failed_run(
    db: Database,
    run_id: str = "run-fail",
    task_id: str = "task-fail",
    plan_id: str = "plan-fail",
) -> None:
    """Seed a failed run with a failed step."""
    now = "2025-01-01T00:00:00"
    await db.conn.execute(
        "INSERT INTO plans (id, title, description, status, tags, created_at, updated_at) "
        "VALUES (?, ?, '', 'active', '[]', ?, ?)",
        (plan_id, "Fail Plan", now, now),
    )
    await db.conn.execute(
        "INSERT INTO tasks (id, plan_id, title, description, status, sort_order, dependencies, created_at, updated_at) "
        "VALUES (?, ?, 'Fail Task', '', 'failed', 0, '[]', ?, ?)",
        (task_id, plan_id, now, now),
    )
    await db.conn.execute(
        "INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at) "
        "VALUES (?, ?, 'failed', ?, ?, ?)",
        (run_id, task_id, now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO steps (id, run_id, executor_type, description, status, started_at, finished_at, created_at) "
        "VALUES (?, ?, 'llm', 'fail step', 'failed', ?, ?, ?)",
        ("step-fail", run_id, now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO events (id, run_id, step_id, event_type, payload, timestamp) "
        "VALUES (?, ?, ?, 'failed', '{\"error\": \"timeout\"}', ?)",
        ("event-fail", run_id, "step-fail", now),
    )
    await db.conn.commit()


async def seed_partial_run(
    db: Database,
    run_id: str = "run-partial",
    task_id: str = "task-partial",
    plan_id: str = "plan-partial",
) -> None:
    """Seed a partial run with one completed and one failed step."""
    now = "2025-01-01T00:00:00"
    await db.conn.execute(
        "INSERT INTO plans (id, title, description, status, tags, created_at, updated_at) "
        "VALUES (?, ?, '', 'active', '[]', ?, ?)",
        (plan_id, "Partial Plan", now, now),
    )
    await db.conn.execute(
        "INSERT INTO tasks (id, plan_id, title, description, status, sort_order, dependencies, created_at, updated_at) "
        "VALUES (?, ?, 'Partial Task', '', 'running', 0, '[]', ?, ?)",
        (task_id, plan_id, now, now),
    )
    await db.conn.execute(
        "INSERT INTO runs (id, task_id, status, started_at, created_at) "
        "VALUES (?, ?, 'running', ?, ?)",
        (run_id, task_id, now, now),
    )
    await db.conn.execute(
        "INSERT INTO steps (id, run_id, executor_type, description, status, started_at, finished_at, created_at) "
        "VALUES (?, ?, 'llm', 'step-ok', 'completed', ?, ?, ?)",
        ("step-p1", run_id, now, now, now),
    )
    await db.conn.execute(
        "INSERT INTO steps (id, run_id, executor_type, description, status, created_at) "
        "VALUES (?, ?, 'llm', 'step-fail', 'failed', ?)",
        ("step-p2", run_id, now),
    )
    await db.conn.commit()
