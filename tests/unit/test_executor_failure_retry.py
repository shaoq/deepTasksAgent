"""Tests for executor failure and retry using mocked executors.

Covers Task 5.3: Executor failure scenarios, retry logic, and
result normalization.
"""

import pytest

from deeptasks.core.execution_service import (
    ExecutionBlockedError,
    ExecutionService,
)
from deeptasks.core.executor_registry import ExecutorRegistry
from deeptasks.core.run_service import RunService, RunStateError
from deeptasks.schemas.enums import RunStatus, TaskStatus
from deeptasks.schemas.executor import ExecutorMetadata, ExecutorType, Permission
from deeptasks.schemas.policy import ExecutionPolicy
from deeptasks.storage.database import Database


def _make_executor_meta(
    name: str = "test-exec",
    executor_type: ExecutorType = ExecutorType.TOOL,
    permissions: list[Permission] | None = None,
) -> ExecutorMetadata:
    return ExecutorMetadata(
        executor_type=executor_type,
        name=name,
        enabled=True,
        capabilities=["test"],
        permissions=permissions or [],
    )


async def _seed_run(db: Database, status: str = "queued") -> dict:
    """Insert a run with its task and plan into the database."""
    import uuid
    from datetime import datetime

    plan_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    run_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    await db.conn.execute(
        """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (plan_id, "Test", "Test", "active", "[]", now, now),
    )
    await db.conn.execute(
        """INSERT INTO tasks (id, plan_id, title, description, dependencies, status, sort_order, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (task_id, plan_id, "Task", "Task", "[]", TaskStatus.PENDING.value, 0, now, now),
    )
    await db.conn.execute(
        """INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (run_id, task_id, status, None, None, now),
    )
    await db.conn.commit()

    return {
        "plan_id": plan_id,
        "task_id": task_id,
        "run_id": run_id,
    }


class TestRunFailure:
    """Tests for run failure handling."""

    async def test_fail_queued_run_invalid_transition(self) -> None:
        """Cannot transition queued run to failed directly (needs running first)."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            seeded = await _seed_run(db, "queued")

            with pytest.raises(RunStateError):
                await svc.transition_run(seeded["run_id"], RunStatus.FAILED)
        finally:
            await db.close()

    async def test_fail_running_run(self) -> None:
        """Running run can be transitioned to failed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            seeded = await _seed_run(db, "running")

            result = await svc.transition_run(seeded["run_id"], RunStatus.FAILED)
            assert result is not None
            assert result["status"] == "failed"
            assert result["finished_at"] is not None
        finally:
            await db.close()

    async def test_cancel_running_run(self) -> None:
        """Running run can be cancelled."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            seeded = await _seed_run(db, "running")

            result = await svc.cancel_run(seeded["run_id"])
            assert result is not None
            assert result["status"] == "cancelled"
        finally:
            await db.close()


class TestRunRetry:
    """Tests for retrying failed or cancelled runs."""

    async def test_retry_failed_run(self) -> None:
        """Failed run can be retried (transitioned back to queued)."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            seeded = await _seed_run(db, "failed")

            result = await svc.transition_run(seeded["run_id"], RunStatus.QUEUED)
            assert result is not None
            assert result["status"] == "queued"
        finally:
            await db.close()

    async def test_retry_cancelled_run(self) -> None:
        """Cancelled run can be retried (transitioned back to queued)."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            seeded = await _seed_run(db, "cancelled")

            result = await svc.transition_run(seeded["run_id"], RunStatus.QUEUED)
            assert result is not None
            assert result["status"] == "queued"
        finally:
            await db.close()

    async def test_cannot_retry_completed_run(self) -> None:
        """Completed run cannot be retried."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            seeded = await _seed_run(db, "completed")

            with pytest.raises(RunStateError, match="Cannot transition"):
                await svc.transition_run(seeded["run_id"], RunStatus.QUEUED)
        finally:
            await db.close()


class TestExecutorResultNormalization:
    """Tests for executor result handling."""

    async def test_unknown_executor_type_returns_failure(self) -> None:
        """Unknown executor type should return a failure result."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor_meta(
                    name="custom-tool",
                    executor_type=ExecutorType.TOOL,
                )
            )

            svc = ExecutionService(db, registry, policy)
            result = await svc.execute_step(
                run_id="r1",
                step_id="s1",
                executor_name="custom-tool",
                input_data={"task": "do something"},
            )
            assert result.success is False
            assert result.executor_name == "custom-tool"
        finally:
            await db.close()

    async def test_disabled_executor_blocked(self) -> None:
        """Disabled executor should be blocked."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)
            meta = ExecutorMetadata(
                executor_type=ExecutorType.TOOL,
                name="disabled-exec",
                enabled=False,
            )
            registry.register(meta)

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ExecutionBlockedError):
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="disabled-exec",
                    input_data={},
                )
        finally:
            await db.close()

    async def test_skill_executor_persists_step_output(self) -> None:
        """Skill execution should persist normalized step output evidence."""
        db = Database(":memory:")
        await db.initialize()
        try:
            import uuid
            from datetime import datetime

            seeded = await _seed_run(db, "running")
            step_id = str(uuid.uuid4())
            skill_id = str(uuid.uuid4())
            now = datetime.now().isoformat()
            await db.conn.execute(
                """INSERT INTO steps
                   (id, run_id, task_id, executor_type, executor_name, description,
                    status, input, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    step_id,
                    seeded["run_id"],
                    seeded["task_id"],
                    "skill",
                    "review-skill",
                    "Run skill",
                    "running",
                    "{}",
                    now,
                ),
            )
            await db.conn.execute(
                """INSERT INTO skill_records
                   (id, name, file_path, description, tags, instructions,
                    allowed_tools, requires_approval, load_error, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    skill_id,
                    "review-skill",
                    "/tmp/review-skill/SKILL.md",
                    "Review work",
                    "[]",
                    "# Review\n\nCheck the output.",
                    "[]",
                    0,
                    None,
                    now,
                ),
            )
            await db.conn.commit()

            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor_meta(
                    name="review-skill",
                    executor_type=ExecutorType.SKILL,
                )
            )

            result = await ExecutionService(db, registry, policy).execute_step(
                run_id=seeded["run_id"],
                step_id=step_id,
                executor_name="review-skill",
                input_data={},
            )

            assert result.success is True
            cursor = await db.conn.execute(
                "SELECT status, output, error FROM steps WHERE id = ?",
                (step_id,),
            )
            row = dict(await cursor.fetchone())
            assert row["status"] == "completed"
            assert row["error"] is None
            assert "Check the output" in row["output"]

            cursor = await db.conn.execute(
                "SELECT count(*) AS count FROM events WHERE run_id = ? AND step_id = ? AND event_type = ?",
                (seeded["run_id"], step_id, "completed"),
            )
            assert (await cursor.fetchone())["count"] == 1
        finally:
            await db.close()


class TestRunCreationValidation:
    """Tests for run creation validation."""

    async def test_create_run_from_nonexistent_plan(self) -> None:
        """Creating a run from a nonexistent plan should fail."""
        db = Database(":memory:")
        await db.initialize()
        try:
            svc = RunService(db)
            with pytest.raises(Exception, match="not found"):
                await svc.create_run_from_plan("nonexistent")
        finally:
            await db.close()

    async def test_create_run_from_draft_plan(self) -> None:
        """Creating a run from a draft plan should fail."""
        db = Database(":memory:")
        await db.initialize()
        try:
            import uuid
            from datetime import datetime

            plan_id = str(uuid.uuid4())
            now = datetime.now().isoformat()
            await db.conn.execute(
                """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, "Draft", "Draft plan", "draft", "[]", now, now),
            )
            await db.conn.commit()

            svc = RunService(db)
            with pytest.raises(Exception, match="must be 'active'"):
                await svc.create_run_from_plan(plan_id)
        finally:
            await db.close()

    async def test_create_run_from_active_plan(self) -> None:
        """Creating a run from an active plan should succeed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            import uuid
            from datetime import datetime

            plan_id = str(uuid.uuid4())
            task_id = str(uuid.uuid4())
            now = datetime.now().isoformat()

            await db.conn.execute(
                """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, "Active", "Active plan", "active", "[]", now, now),
            )
            await db.conn.execute(
                """INSERT INTO tasks (id, plan_id, title, description, dependencies, status, sort_order, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (task_id, plan_id, "Task 1", "First task", "[]", "pending", 0, now, now),
            )
            await db.conn.commit()

            svc = RunService(db)
            result = await svc.create_run_from_plan(plan_id)
            assert "runs" in result
            assert len(result["runs"]) == 1
            assert result["runs"][0]["status"] == "queued"
        finally:
            await db.close()

    async def test_create_run_with_no_tasks(self) -> None:
        """Creating a run from an active plan with no tasks should fail."""
        db = Database(":memory:")
        await db.initialize()
        try:
            import uuid
            from datetime import datetime

            plan_id = str(uuid.uuid4())
            now = datetime.now().isoformat()

            await db.conn.execute(
                """INSERT INTO plans (id, title, description, status, tags, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, "Empty", "Empty plan", "active", "[]", now, now),
            )
            await db.conn.commit()

            svc = RunService(db)
            with pytest.raises(Exception, match="no tasks"):
                await svc.create_run_from_plan(plan_id)
        finally:
            await db.close()
