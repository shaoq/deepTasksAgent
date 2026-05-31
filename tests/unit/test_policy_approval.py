"""Tests for policy pause and approval flow.

Covers Task 5.2: Policy enforcement, approval pause, resume flow,
and execution blocking scenarios.
"""

import pytest

from deeptasks.core.execution_service import (
    ApprovalRequiredError,
    ExecutionBlockedError,
    ExecutionService,
)
from deeptasks.core.executor_registry import ExecutorRegistry
from deeptasks.schemas.executor import ExecutorMetadata, ExecutorType, Permission
from deeptasks.schemas.policy import (
    ApprovalLevel,
    ExecutionPolicy,
    FilesystemPolicy,
    NetworkPolicy,
    ShellPolicy,
)
from deeptasks.storage.database import Database


def _make_executor(
    name: str = "test-executor",
    permissions: list[Permission] | None = None,
    executor_type: ExecutorType = ExecutorType.TOOL,
) -> ExecutorMetadata:
    """Create an ExecutorMetadata for testing."""
    return ExecutorMetadata(
        executor_type=executor_type,
        name=name,
        enabled=True,
        capabilities=["test"],
        permissions=permissions or [],
    )


class TestPolicyBlocking:
    """Tests for execution blocked by policy."""

    async def test_shell_blocked_by_policy(self) -> None:
        """Executor requiring shell should be blocked when shell is disallowed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy(
                shell=ShellPolicy(allowed=False),
            )
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor(
                    permissions=[Permission.SHELL],
                )
            )

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ExecutionBlockedError):
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="test-executor",
                    input_data={},
                )
        finally:
            await db.close()

    async def test_network_blocked_by_policy(self) -> None:
        """Executor requiring network should be blocked when network is disallowed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy(
                network=NetworkPolicy(allowed=False),
            )
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor(
                    permissions=[Permission.NETWORK],
                )
            )

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ExecutionBlockedError):
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="test-executor",
                    input_data={},
                )
        finally:
            await db.close()

    async def test_fs_write_blocked_by_policy(self) -> None:
        """Executor requiring fs_write should be blocked when writes are disallowed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy(
                filesystem=FilesystemPolicy(write_allowed=False),
            )
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor(
                    permissions=[Permission.FS_WRITE],
                )
            )

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ExecutionBlockedError):
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="test-executor",
                    input_data={},
                )
        finally:
            await db.close()


class TestApprovalRequired:
    """Tests for approval-gated execution."""

    async def test_shell_always_approval(self) -> None:
        """Executor with shell permission should require approval when policy says always."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy(
                shell=ShellPolicy(
                    allowed=True,
                    approval=ApprovalLevel.ALWAYS,
                ),
            )
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor(
                    permissions=[Permission.SHELL],
                )
            )

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ApprovalRequiredError) as exc_info:
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="test-executor",
                    input_data={},
                )
            assert "shell" in str(exc_info.value).lower() or exc_info.value.reasons
        finally:
            await db.close()

    async def test_external_write_always_approval(self) -> None:
        """Executor with external_write should require approval."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor(
                    permissions=[Permission.EXTERNAL_WRITE],
                )
            )

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ApprovalRequiredError) as exc_info:
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="test-executor",
                    input_data={},
                )
            assert exc_info.value.run_id == "r1"
            assert exc_info.value.step_id == "s1"
        finally:
            await db.close()


class TestApprovalFlow:
    """Tests for approval grant/deny lifecycle."""

    async def test_approve_and_execute_records_event(self) -> None:
        """Approved execution should record approval_granted event."""
        db = Database(":memory:")
        await db.initialize()
        try:
            # First seed a run so we can find events
            import uuid
            from datetime import datetime

            run_id = str(uuid.uuid4())
            task_id = str(uuid.uuid4())
            now = datetime.now().isoformat()

            await db.conn.execute(
                "INSERT INTO tasks (id, plan_id, title, description, dependencies, status, sort_order, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, "plan-1", "T", "T", "[]", "pending", 0, now, now),
            )
            await db.conn.execute(
                "INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, task_id, "running", now, None, now),
            )
            await db.conn.commit()

            policy = ExecutionPolicy(
                shell=ShellPolicy(
                    allowed=True,
                    approval=ApprovalLevel.NEVER,
                ),
            )
            registry = ExecutorRegistry(policy)
            registry.register(
                _make_executor(
                    name="test-exec",
                    permissions=[],
                )
            )

            svc = ExecutionService(db, registry, policy)
            result = await svc.approve_and_execute(
                run_id=run_id,
                step_id="s1",
                executor_name="test-exec",
                input_data={},
            )
            assert result.executor_name == "test-exec"

            # Check event was emitted
            cursor = await db.conn.execute(
                "SELECT * FROM events WHERE run_id = ? AND event_type = ?",
                (run_id, "approval_granted"),
            )
            events = await cursor.fetchall()
            assert len(events) >= 1
        finally:
            await db.close()

    async def test_deny_approval_marks_failed(self) -> None:
        """Denied approval should mark step and run as failed."""
        db = Database(":memory:")
        await db.initialize()
        try:
            import uuid
            from datetime import datetime

            run_id = str(uuid.uuid4())
            step_id = str(uuid.uuid4())
            task_id = str(uuid.uuid4())
            now = datetime.now().isoformat()

            await db.conn.execute(
                "INSERT INTO tasks (id, plan_id, title, description, dependencies, status, sort_order, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, "plan-1", "T", "T", "[]", "pending", 0, now, now),
            )
            await db.conn.execute(
                "INSERT INTO runs (id, task_id, status, started_at, finished_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, task_id, "running", now, None, now),
            )
            await db.conn.execute(
                "INSERT INTO steps (id, run_id, executor_type, description, status, started_at, finished_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (step_id, run_id, "test", "test step", "running", now, None, now),
            )
            await db.conn.commit()

            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)
            svc = ExecutionService(db, registry, policy)
            await svc.deny_approval(run_id, step_id, reason="Not approved")

            cursor = await db.conn.execute("SELECT status FROM steps WHERE id = ?", (step_id,))
            step_row = await cursor.fetchone()
            assert dict(step_row)["status"] == "failed"

            cursor = await db.conn.execute("SELECT status FROM runs WHERE id = ?", (run_id,))
            run_row = await cursor.fetchone()
            assert dict(run_row)["status"] == "failed"
        finally:
            await db.close()


class TestNoRestrictions:
    """Tests for executors that need no special permissions."""

    async def test_executor_no_permissions_passes(self) -> None:
        """Executor with no special permissions should pass policy checks."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)
            registry.register(_make_executor(permissions=[]))

            svc = ExecutionService(db, registry, policy)
            # Should not raise - will return a result (placeholder for unknown type)
            result = await svc.execute_step(
                run_id="r1",
                step_id="s1",
                executor_name="test-executor",
                input_data={},
            )
            assert result is not None
        finally:
            await db.close()

    async def test_unknown_executor_blocked(self) -> None:
        """Non-existent executor should be blocked."""
        db = Database(":memory:")
        await db.initialize()
        try:
            policy = ExecutionPolicy()
            registry = ExecutorRegistry(policy)

            svc = ExecutionService(db, registry, policy)
            with pytest.raises(ExecutionBlockedError, match="blocked"):
                await svc.execute_step(
                    run_id="r1",
                    step_id="s1",
                    executor_name="nonexistent",
                    input_data={},
                )
        finally:
            await db.close()
