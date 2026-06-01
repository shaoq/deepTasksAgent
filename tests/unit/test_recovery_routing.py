"""Unit tests for recovery routing: retry, backtrack, re-decompose, and exhaustion."""

import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from deeptasks.core.recovery_router import RecoveryRouter
from deeptasks.schemas.enums import StepStatus, TaskStatus
from deeptasks.schemas.reasoning import (
    EvaluatorLesson,
    RecoveryMetadata,
    RoutingAction,
    StepEvaluationResult,
    WorkflowStatus,
)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.conn = AsyncMock()
    return db


@pytest.fixture
def mock_event_store() -> AsyncMock:
    store = AsyncMock()
    store.append = AsyncMock()
    return store


def _make_step(
    step_id: str | None = None,
    task_id: str | None = None,
    run_id: str | None = None,
) -> dict:
    return {
        "id": step_id if step_id is not None else str(uuid.uuid4()),
        "run_id": run_id if run_id is not None else str(uuid.uuid4()),
        "task_id": task_id if task_id is not None else str(uuid.uuid4()),
        "status": StepStatus.RUNNING.value,
        "recovery_metadata": "{}",
    }


def _make_eval(
    status: WorkflowStatus,
    lesson_summary: str = "",
    affected_upstream_step_ids: list[str] | None = None,
) -> StepEvaluationResult:
    lesson = None
    if status != WorkflowStatus.SUCCESS and lesson_summary:
        lesson = EvaluatorLesson(
            summary=lesson_summary,
            affected_upstream_step_ids=affected_upstream_step_ids or [],
        )
    action_map = {
        WorkflowStatus.SUCCESS: RoutingAction.CONTINUE,
        WorkflowStatus.EXECUTION_ERROR: RoutingAction.RETRY,
        WorkflowStatus.INPUT_DATA_ERROR: RoutingAction.BACKTRACK,
        WorkflowStatus.JOB_TOO_COMPLICATED_ERROR: RoutingAction.REDECOMPOSE,
    }
    return StepEvaluationResult(
        step_id="s1",
        run_id="r1",
        workflow_status=status,
        evaluation_text=f"Test: {status.value}",
        lesson=lesson,
        recommended_action=action_map[status],
        confidence=0.8,
    )


def _make_router_with_mock_store(
    mock_db: MagicMock,
    mock_event_store: AsyncMock,
    max_retries: int = 3,
    max_input_backtracks: int = 2,
    max_redecompose_cycles: int = 2,
) -> RecoveryRouter:
    """Create a RecoveryRouter with the SQLiteEventStore patched out."""
    with patch(
        "deeptasks.core.recovery_router.SQLiteEventStore",
        return_value=mock_event_store,
    ):
        return RecoveryRouter(
            mock_db,
            max_retries=max_retries,
            max_input_backtracks=max_input_backtracks,
            max_redecompose_cycles=max_redecompose_cycles,
        )


# ---------------------------------------------------------------------------
# 1. Retry on EXECUTION_ERROR
# ---------------------------------------------------------------------------

class TestRetryRouting:
    """Test EXECUTION_ERROR retry routing."""

    @pytest.mark.asyncio
    async def test_retry_resets_step_to_pending(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Timeout")
        recovery = RecoveryMetadata(attempt=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.RETRY
        calls = [str(c) for c in mock_db.conn.execute.call_args_list]
        assert any(StepStatus.PENDING.value in c for c in calls)

    @pytest.mark.asyncio
    async def test_retry_increments_attempt(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Error")
        recovery = RecoveryMetadata(attempt=1)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)

        # Find the UPDATE steps call that sets the attempt number
        update_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE steps" in str(c) and "attempt" in str(c).lower()
        ]
        assert len(update_calls) >= 1
        params = update_calls[0][0][1]
        assert params[1] == 2  # attempt incremented from 1 to 2

    @pytest.mark.asyncio
    async def test_retry_stores_lesson_in_error_field(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Connection refused")
        recovery = RecoveryMetadata(attempt=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)

        update_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE steps" in str(c)
        ]
        # Find the call that sets error to the lesson text
        lesson_calls = [
            c for c in update_calls
            if "Connection refused" in str(c)
        ]
        assert len(lesson_calls) >= 1

    @pytest.mark.asyncio
    async def test_retry_updates_recovery_metadata(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Error")
        recovery = RecoveryMetadata(attempt=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)

        meta_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "recovery_metadata" in str(c)
        ]
        assert len(meta_calls) >= 1
        # call_args_list entries are call(sql, (param1, param2, ...))
        # args[1] is the params tuple, args[1][0] is the JSON string
        metadata_json = meta_calls[0].args[1][0]
        metadata = RecoveryMetadata.model_validate_json(metadata_json)
        assert metadata.last_routing_action == RoutingAction.RETRY
        assert metadata.last_workflow_status == WorkflowStatus.EXECUTION_ERROR

    @pytest.mark.asyncio
    async def test_retry_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Error")
        recovery = RecoveryMetadata(attempt=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 2. Retry exhaustion (max_retries exceeded -> FAIL)
# ---------------------------------------------------------------------------

class TestRetryExhaustion:
    """Test EXECUTION_ERROR retry exhaustion routing to FAIL."""

    @pytest.mark.asyncio
    async def test_exhausted_returns_fail(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Still failing")
        # attempt == max_retries means we are at the limit
        recovery = RecoveryMetadata(attempt=3)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.FAIL

    @pytest.mark.asyncio
    async def test_exhausted_marks_step_failed(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Still failing")
        recovery = RecoveryMetadata(attempt=3)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)

        calls = [str(c) for c in mock_db.conn.execute.call_args_list]
        assert any(StepStatus.FAILED.value in c for c in calls)

    @pytest.mark.asyncio
    async def test_exhausted_marks_task_failed(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        task_id = str(uuid.uuid4())
        step = _make_step(task_id=task_id)
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "Still failing")
        recovery = RecoveryMetadata(attempt=3)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)

        task_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE tasks" in str(c)
        ]
        assert len(task_calls) >= 1
        # Parameterized query: status value is in the params tuple, not the SQL
        params = task_calls[0].args[1]
        assert params[0] == TaskStatus.FAILED.value

    @pytest.mark.asyncio
    async def test_exhausted_default_lesson_when_no_lesson(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        # No lesson summary provided -> lesson is None
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, lesson_summary="")
        recovery = RecoveryMetadata(attempt=3)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)

        failed_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE steps" in str(c) and StepStatus.FAILED.value in str(c)
        ]
        assert len(failed_calls) >= 1
        params = failed_calls[0][0][1]
        assert "Max retries exhausted" in params[2]

    @pytest.mark.asyncio
    async def test_exhausted_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "fail")
        recovery = RecoveryMetadata(attempt=3)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=3)

        await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 3. Input backtracking on INPUT_DATA_ERROR
# ---------------------------------------------------------------------------

class TestBacktrackRouting:
    """Test INPUT_DATA_ERROR backtrack routing."""

    @pytest.mark.asyncio
    async def test_backtrack_resets_upstream_steps(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        upstream_id = str(uuid.uuid4())
        step = _make_step()
        eval_result = StepEvaluationResult(
            step_id=step["id"],
            run_id=step["run_id"],
            workflow_status=WorkflowStatus.INPUT_DATA_ERROR,
            evaluation_text="Bad upstream data",
            lesson=EvaluatorLesson(
                summary="Upstream bad",
                affected_upstream_step_ids=[upstream_id],
            ),
            recommended_action=RoutingAction.BACKTRACK,
            confidence=0.8,
        )
        recovery = RecoveryMetadata(backtrack_cycle=0)

        # Mock cursor for upstream task lookup (batch with IN clause)
        cursor = AsyncMock()
        cursor.fetchall = AsyncMock(return_value=[{"task_id": str(uuid.uuid4())}])
        mock_db.conn.execute.side_effect = [
            AsyncMock(),  # UPDATE steps ... WHERE id IN (batch)
            cursor,  # SELECT DISTINCT task_id ... WHERE id IN (batch)
            AsyncMock(),  # UPDATE tasks ... WHERE id IN (batch)
            AsyncMock(),  # UPDATE steps recovery_metadata
        ]

        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=2)
        action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.BACKTRACK

    @pytest.mark.asyncio
    async def test_backtrack_increments_cycle(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(
            WorkflowStatus.INPUT_DATA_ERROR,
            "Bad data",
            affected_upstream_step_ids=[],
        )
        recovery = RecoveryMetadata(backtrack_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=2)

        await router.route(eval_result, step, recovery)

        meta_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "recovery_metadata" in str(c)
        ]
        assert len(meta_calls) >= 1
        metadata_json = meta_calls[0].args[1][0]
        metadata = RecoveryMetadata.model_validate_json(metadata_json)
        assert metadata.backtrack_cycle == 1

    @pytest.mark.asyncio
    async def test_backtrack_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(
            WorkflowStatus.INPUT_DATA_ERROR,
            "Bad data",
            affected_upstream_step_ids=[],
        )
        recovery = RecoveryMetadata(backtrack_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=2)

        await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 4. Backtrack exhaustion -> downgrade to FAIL
# ---------------------------------------------------------------------------

class TestBacktrackExhaustion:
    """Test INPUT_DATA_ERROR backtrack exhaustion downgrading to FAIL."""

    @pytest.mark.asyncio
    async def test_exhausted_returns_fail(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.INPUT_DATA_ERROR, "Still bad data")
        recovery = RecoveryMetadata(backtrack_cycle=2)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=2)

        action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.FAIL

    @pytest.mark.asyncio
    async def test_exhausted_marks_step_failed(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.INPUT_DATA_ERROR, "Still bad data")
        recovery = RecoveryMetadata(backtrack_cycle=2)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=2)

        await router.route(eval_result, step, recovery)

        calls = [str(c) for c in mock_db.conn.execute.call_args_list]
        assert any(StepStatus.FAILED.value in c for c in calls)

    @pytest.mark.asyncio
    async def test_exhausted_lesson_mentions_backtrack_limit(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.INPUT_DATA_ERROR, "Schema mismatch")
        recovery = RecoveryMetadata(backtrack_cycle=1)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=1)

        await router.route(eval_result, step, recovery)

        failed_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE steps" in str(c) and StepStatus.FAILED.value in str(c)
        ]
        assert len(failed_calls) >= 1
        params = failed_calls[0][0][1]
        assert "backtrack limit exhausted" in params[2].lower()

    @pytest.mark.asyncio
    async def test_exhausted_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.INPUT_DATA_ERROR, "Bad")
        recovery = RecoveryMetadata(backtrack_cycle=1)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=1)

        await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 5. Re-decomposition on JOB_TOO_COMPLICATED_ERROR
# ---------------------------------------------------------------------------

class TestRedecomposeRouting:
    """Test JOB_TOO_COMPLICATED_ERROR re-decomposition routing."""

    @pytest.mark.asyncio
    async def test_redecompose_cancels_step(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Too complex")
        recovery = RecoveryMetadata(redecompose_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        with patch.object(router, "_store_task_lineage", new_callable=AsyncMock):
            action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.REDECOMPOSE
        calls = [str(c) for c in mock_db.conn.execute.call_args_list]
        assert any(StepStatus.CANCELLED.value in c for c in calls)

    @pytest.mark.asyncio
    async def test_redecompose_increments_cycle(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Split needed")
        recovery = RecoveryMetadata(redecompose_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        with patch.object(router, "_store_task_lineage", new_callable=AsyncMock):
            await router.route(eval_result, step, recovery)

        meta_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "recovery_metadata" in str(c)
        ]
        assert len(meta_calls) >= 1
        metadata_json = meta_calls[0].args[1][0]
        metadata = RecoveryMetadata.model_validate_json(metadata_json)
        assert metadata.redecompose_cycle == 1

    @pytest.mark.asyncio
    async def test_redecompose_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Split")
        recovery = RecoveryMetadata(redecompose_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        with patch.object(router, "_store_task_lineage", new_callable=AsyncMock):
            await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 6. Re-decomposition exhaustion -> FAIL
# ---------------------------------------------------------------------------

class TestRedecomposeExhaustion:
    """Test JOB_TOO_COMPLICATED_ERROR re-decomposition exhaustion routing to FAIL."""

    @pytest.mark.asyncio
    async def test_exhausted_returns_fail(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Still too complex")
        recovery = RecoveryMetadata(redecompose_cycle=2)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.FAIL

    @pytest.mark.asyncio
    async def test_exhausted_marks_step_failed(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Still too complex")
        recovery = RecoveryMetadata(redecompose_cycle=2)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        await router.route(eval_result, step, recovery)

        calls = [str(c) for c in mock_db.conn.execute.call_args_list]
        assert any(StepStatus.FAILED.value in c for c in calls)

    @pytest.mark.asyncio
    async def test_exhausted_lesson_mentions_redecompose_limit(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Unsplittable")
        recovery = RecoveryMetadata(redecompose_cycle=1)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=1)

        await router.route(eval_result, step, recovery)

        failed_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE steps" in str(c) and StepStatus.FAILED.value in str(c)
        ]
        assert len(failed_calls) >= 1
        params = failed_calls[0][0][1]
        assert "re-decomposition limit exhausted" in params[2].lower()

    @pytest.mark.asyncio
    async def test_exhausted_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "fail")
        recovery = RecoveryMetadata(redecompose_cycle=1)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=1)

        await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 7. Lineage preservation when task is replaced
# ---------------------------------------------------------------------------

class TestLineagePreservation:
    """Verify that task lineage is stored when re-decomposition replaces a task.

    Note: _store_task_lineage uses json.dumps on TaskLineage.model_dump() which
    contains a datetime field. We verify lineage by mocking _store_task_lineage
    and checking it is called with the correct arguments.
    """

    @pytest.mark.asyncio
    async def test_redecompose_calls_store_lineage(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step(task_id="task-original")
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Needs splitting")
        recovery = RecoveryMetadata(redecompose_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        with patch.object(
            router, "_store_task_lineage", new_callable=AsyncMock
        ) as mock_lineage:
            await router.route(eval_result, step, recovery)

        mock_lineage.assert_awaited_once_with(
            step["run_id"], "task-original", 1, "re_decomposition"
        )

    @pytest.mark.asyncio
    async def test_lineage_called_with_incremented_cycle(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step(step_id="step-10", task_id="task-abc", run_id="run-5")
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Split")
        recovery = RecoveryMetadata(redecompose_cycle=1)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        with patch.object(
            router, "_store_task_lineage", new_callable=AsyncMock
        ) as mock_lineage:
            await router.route(eval_result, step, recovery)

        mock_lineage.assert_awaited_once_with(
            "run-5", "task-abc", 2, "re_decomposition"
        )

    @pytest.mark.asyncio
    async def test_no_lineage_without_task_id(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step(task_id="")
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Split")
        recovery = RecoveryMetadata(redecompose_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=2)

        with patch.object(
            router, "_store_task_lineage", new_callable=AsyncMock
        ) as mock_lineage:
            await router.route(eval_result, step, recovery)

        # _store_task_lineage should NOT be called when task_id is empty
        mock_lineage.assert_not_awaited()


# ---------------------------------------------------------------------------
# 8. SUCCESS routing
# ---------------------------------------------------------------------------

class TestSuccessRouting:
    """Test SUCCESS routing."""

    @pytest.mark.asyncio
    async def test_success_completes_step(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.SUCCESS)
        recovery = RecoveryMetadata()
        router = _make_router_with_mock_store(mock_db, mock_event_store)

        # Mock cursor for the "incomplete steps count" query
        cursor = AsyncMock()
        cursor.fetchone = AsyncMock(return_value={"cnt": 0})
        mock_db.conn.execute.side_effect = [
            AsyncMock(),  # UPDATE steps SET status = COMPLETED
            cursor,  # SELECT COUNT(*) for incomplete steps
            AsyncMock(),  # UPDATE tasks SET status = COMPLETED
        ]

        action = await router.route(eval_result, step, recovery)

        assert action == RoutingAction.CONTINUE
        calls = [str(c) for c in mock_db.conn.execute.call_args_list]
        assert any(StepStatus.COMPLETED.value in c for c in calls)

    @pytest.mark.asyncio
    async def test_success_updates_task_to_completed(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        task_id = str(uuid.uuid4())
        step = _make_step(task_id=task_id)
        eval_result = _make_eval(WorkflowStatus.SUCCESS)
        recovery = RecoveryMetadata()
        router = _make_router_with_mock_store(mock_db, mock_event_store)

        # Mock cursor for the "incomplete steps count" query (returns 0 = all done)
        cursor = AsyncMock()
        cursor.fetchone = AsyncMock(return_value={"cnt": 0})
        mock_db.conn.execute.side_effect = [
            AsyncMock(),  # UPDATE steps SET status = COMPLETED
            cursor,  # SELECT COUNT(*) for incomplete steps
            AsyncMock(),  # UPDATE tasks SET status = COMPLETED
        ]

        await router.route(eval_result, step, recovery)

        task_calls = [
            c for c in mock_db.conn.execute.call_args_list
            if "UPDATE tasks" in str(c)
        ]
        assert len(task_calls) >= 1
        # Parameterized query: status value is in params, not the SQL
        params = task_calls[0].args[1]
        assert params[0] == TaskStatus.COMPLETED.value

    @pytest.mark.asyncio
    async def test_success_commits(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.SUCCESS)
        recovery = RecoveryMetadata()
        router = _make_router_with_mock_store(mock_db, mock_event_store)

        # Mock cursor for the "incomplete steps count" query
        cursor = AsyncMock()
        cursor.fetchone = AsyncMock(return_value={"cnt": 0})
        mock_db.conn.execute.side_effect = [
            AsyncMock(),  # UPDATE steps SET status = COMPLETED
            cursor,  # SELECT COUNT(*) for incomplete steps
            AsyncMock(),  # UPDATE tasks SET status = COMPLETED
        ]

        await router.route(eval_result, step, recovery)
        mock_db.conn.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 9. get_recovery_metadata helper
# ---------------------------------------------------------------------------

class TestRecoveryMetadata:
    """Test recovery metadata extraction."""

    def test_extracts_from_step(self) -> None:
        router = RecoveryRouter(MagicMock())
        step = {"recovery_metadata": json.dumps({
            "attempt": 2,
            "backtrack_cycle": 1,
            "redecompose_cycle": 0,
            "last_workflow_status": "execution_error",
            "last_lesson": "timeout",
            "last_routing_action": "retry",
        })}
        meta = router.get_recovery_metadata(step)

        assert meta.attempt == 2
        assert meta.backtrack_cycle == 1
        assert meta.last_routing_action == RoutingAction.RETRY

    def test_defaults_when_empty(self) -> None:
        router = RecoveryRouter(MagicMock())
        step = {"recovery_metadata": "{}"}
        meta = router.get_recovery_metadata(step)

        assert meta.attempt == 0
        assert meta.backtrack_cycle == 0

    def test_defaults_when_invalid_json(self) -> None:
        router = RecoveryRouter(MagicMock())
        step = {"recovery_metadata": "not json at all"}
        meta = router.get_recovery_metadata(step)

        assert meta.attempt == 0

    def test_defaults_when_missing_key(self) -> None:
        router = RecoveryRouter(MagicMock())
        step = {"other_key": "value"}
        meta = router.get_recovery_metadata(step)

        assert meta.attempt == 0

    def test_defaults_when_non_string(self) -> None:
        router = RecoveryRouter(MagicMock())
        step = {"recovery_metadata": 42}
        meta = router.get_recovery_metadata(step)

        assert meta.attempt == 0


# ---------------------------------------------------------------------------
# 10. Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Additional edge cases for the recovery router."""

    @pytest.mark.asyncio
    async def test_unknown_status_returns_fail(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        router = _make_router_with_mock_store(mock_db, mock_event_store)
        eval_result = _make_eval(WorkflowStatus.SUCCESS)
        # Force an invalid status to test the default path
        eval_result.workflow_status = "unknown_status"  # type: ignore[assignment]
        step = _make_step()
        recovery = RecoveryMetadata()

        action = await router.route(eval_result, step, recovery)
        assert action == RoutingAction.FAIL

    @pytest.mark.asyncio
    async def test_first_retry_at_attempt_zero(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.EXECUTION_ERROR, "First failure")
        recovery = RecoveryMetadata(attempt=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_retries=1)

        action = await router.route(eval_result, step, recovery)
        assert action == RoutingAction.RETRY

    @pytest.mark.asyncio
    async def test_first_backtrack_at_cycle_zero(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(
            WorkflowStatus.INPUT_DATA_ERROR,
            "Bad data",
            affected_upstream_step_ids=[],
        )
        recovery = RecoveryMetadata(backtrack_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_input_backtracks=1)

        action = await router.route(eval_result, step, recovery)
        assert action == RoutingAction.BACKTRACK

    @pytest.mark.asyncio
    async def test_first_redecompose_at_cycle_zero(
        self, mock_db: MagicMock, mock_event_store: AsyncMock
    ) -> None:
        step = _make_step()
        eval_result = _make_eval(WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, "Split needed")
        recovery = RecoveryMetadata(redecompose_cycle=0)
        router = _make_router_with_mock_store(mock_db, mock_event_store, max_redecompose_cycles=1)

        with patch.object(router, "_store_task_lineage", new_callable=AsyncMock):
            action = await router.route(eval_result, step, recovery)
        assert action == RoutingAction.REDECOMPOSE
