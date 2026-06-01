"""Integration tests for Deep Agents-backed step execution with recovery.

Tests the full flow: step execution → evaluation → recovery routing →
persistence with mocked model providers and tools.
"""

import json
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from deeptasks.core.recovery_router import RecoveryMetadata, RecoveryRouter
from deeptasks.core.step_evaluator import StepEvaluatorService
from deeptasks.schemas.enums import EventType, RunStatus, StepStatus, TaskStatus
from deeptasks.schemas.reasoning import (
    EvaluatorLesson,
    RoutingAction,
    StepEvaluationResult,
    WorkflowStatus,
)


@pytest.fixture
def mock_db() -> MagicMock:
    """Create a mock database with working execute/fetch."""
    db = MagicMock()
    conn = AsyncMock()
    db.conn = conn
    return db


@pytest.fixture
def mock_event_store() -> AsyncMock:
    """Create a mock event store."""
    store = AsyncMock()
    store.append = AsyncMock()
    return store


class TestDeepAgentStepIntegration:
    """Integration tests for a complete Deep Agents step lifecycle."""

    @pytest.mark.asyncio
    async def test_success_flow_evaluates_and_persists(self, mock_db: MagicMock) -> None:
        """Test: execute step → evaluate SUCCESS → persist → no recovery needed."""
        step_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())
        task_id = str(uuid.uuid4())

        # 1. Evaluate the step
        evaluator = StepEvaluatorService(mock_db, evaluation_enabled=True)

        # Mock model provider to return SUCCESS — also pre-set the factory
        # so the lazy-init doesn't try to query the mock db for providers.
        evaluator._model_factory = AsyncMock()
        with patch.object(evaluator, "_model_evaluate", new_callable=AsyncMock) as mock_eval:
            mock_eval.return_value = StepEvaluationResult(
                step_id=step_id,
                run_id=run_id,
                workflow_status=WorkflowStatus.SUCCESS,
                evaluation_text="Task completed successfully",
                recommended_action=RoutingAction.CONTINUE,
                confidence=0.95,
            )
            result = await evaluator.evaluate_step(
                step_id=step_id,
                run_id=run_id,
                task_description="Analyze data and produce summary",
                executor_success=True,
            )

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert result.recommended_action == RoutingAction.CONTINUE

        # 2. Persist the evaluation
        mock_db.conn.execute = AsyncMock()
        mock_db.conn.commit = AsyncMock()
        record_id = await evaluator.persist_evaluation(result)
        assert record_id is not None
        mock_db.conn.execute.assert_called_once()

        # 3. Route through recovery router
        router = RecoveryRouter(mock_db, max_retries=3)
        mock_db.conn.execute = AsyncMock()
        mock_db.conn.commit = AsyncMock()

        # Mock the incomplete-steps count cursor (multi-step task check)
        count_cursor = AsyncMock()
        count_cursor.fetchone = AsyncMock(return_value={"cnt": 0})
        # side_effect: [UPDATE step, SELECT COUNT, UPDATE task, INSERT event]
        mock_db.conn.execute.side_effect = [
            AsyncMock(),       # UPDATE steps SET status
            count_cursor,      # SELECT COUNT(*) for incomplete steps
            AsyncMock(),       # UPDATE tasks SET status
            AsyncMock(),       # INSERT INTO events (_emit_recovery_event)
        ]

        step = {
            "id": step_id,
            "run_id": run_id,
            "task_id": task_id,
            "status": StepStatus.RUNNING.value,
            "recovery_metadata": "{}",
        }
        recovery = RecoveryMetadata()

        with patch("deeptasks.core.recovery_router.SQLiteEventStore", return_value=mock_event_store):
            action = await router.route(result, step, recovery)

        assert action == RoutingAction.CONTINUE

    @pytest.mark.asyncio
    async def test_execution_error_triggers_retry(self, mock_db: MagicMock) -> None:
        """Test: EXECUTION_ERROR → retry → persist evaluation → recovery event."""
        step_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())

        evaluator = StepEvaluatorService(mock_db, evaluation_enabled=True)

        result = StepEvaluationResult(
            step_id=step_id,
            run_id=run_id,
            workflow_status=WorkflowStatus.EXECUTION_ERROR,
            evaluation_text="Tool invocation timed out",
            lesson=EvaluatorLesson(
                summary="Timeout on tool call",
                details="The API call timed out after 60 seconds",
                suggested_fix="Increase timeout or retry",
            ),
            recommended_action=RoutingAction.RETRY,
            confidence=0.85,
        )

        # Route through recovery
        mock_db.conn.execute = AsyncMock()
        mock_db.conn.commit = AsyncMock()

        step = {
            "id": step_id,
            "run_id": run_id,
            "task_id": str(uuid.uuid4()),
            "status": StepStatus.RUNNING.value,
            "recovery_metadata": "{}",
        }
        recovery = RecoveryMetadata(attempt=0)

        event_store = AsyncMock()
        with patch("deeptasks.core.recovery_router.SQLiteEventStore", return_value=event_store):
            router = RecoveryRouter(mock_db, max_retries=3)
            action = await router.route(result, step, recovery)

        assert action == RoutingAction.RETRY
        # Verify step was reset to PENDING
        execute_calls = mock_db.conn.execute.call_args_list
        update_calls = [c for c in execute_calls if "UPDATE steps" in str(c)]
        assert any(StepStatus.PENDING.value in str(c) for c in update_calls)

    @pytest.mark.asyncio
    async def test_input_error_triggers_backtrack(self, mock_db: MagicMock) -> None:
        """Test: INPUT_DATA_ERROR → backtrack upstream steps."""
        step_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())
        upstream_step_id = str(uuid.uuid4())

        result = StepEvaluationResult(
            step_id=step_id,
            run_id=run_id,
            workflow_status=WorkflowStatus.INPUT_DATA_ERROR,
            evaluation_text="Upstream data was malformed",
            lesson=EvaluatorLesson(
                summary="Bad upstream data",
                details="Step produced invalid JSON",
                suggested_fix="Fix the upstream data extraction step",
                affected_upstream_step_ids=[upstream_step_id],
            ),
            recommended_action=RoutingAction.BACKTRACK,
            confidence=0.8,
        )

        mock_db.conn.execute = AsyncMock()
        mock_db.conn.commit = AsyncMock()

        # Mock fetching upstream step's task_id
        cursor = AsyncMock()
        cursor.fetchone = AsyncMock(return_value={"task_id": str(uuid.uuid4())})
        mock_db.conn.execute.side_effect = [
            AsyncMock(),  # UPDATE steps (reset)
            AsyncMock(),  # UPDATE steps (reset for upstream)
            cursor,  # SELECT task_id
            AsyncMock(),  # UPDATE tasks
            AsyncMock(),  # UPDATE steps recovery_metadata
            AsyncMock(),  # event append
        ]

        step = {
            "id": step_id,
            "run_id": run_id,
            "task_id": str(uuid.uuid4()),
            "status": StepStatus.RUNNING.value,
            "recovery_metadata": "{}",
        }
        recovery = RecoveryMetadata(backtrack_cycle=0)

        event_store = AsyncMock()
        with patch("deeptasks.core.recovery_router.SQLiteEventStore", return_value=event_store):
            router = RecoveryRouter(mock_db, max_input_backtracks=2)
            action = await router.route(result, step, recovery)

        assert action == RoutingAction.BACKTRACK

    @pytest.mark.asyncio
    async def test_disabled_evaluator_uses_executor_result(self, mock_db: MagicMock) -> None:
        """Test: when evaluator is disabled, route based on executor success."""
        step_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())

        evaluator = StepEvaluatorService(mock_db, evaluation_enabled=False)
        result = await evaluator.evaluate_step(
            step_id=step_id,
            run_id=run_id,
            task_description="Some task",
            executor_success=False,
            executor_error="Command not found",
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR
        assert result.recommended_action == RoutingAction.RETRY
        assert "skipped" in result.evaluation_text.lower()

    @pytest.mark.asyncio
    async def test_redecomposition_exhaustion_marks_failed(self, mock_db: MagicMock) -> None:
        """Test: JOB_TOO_COMPLICATED_ERROR after exhausting cycles → FAIL."""
        step_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())

        result = StepEvaluationResult(
            step_id=step_id,
            run_id=run_id,
            workflow_status=WorkflowStatus.JOB_TOO_COMPLICATED_ERROR,
            evaluation_text="Task is too complex",
            lesson=EvaluatorLesson(
                summary="Needs decomposition into 3 sub-tasks",
            ),
            recommended_action=RoutingAction.REDECOMPOSE,
            confidence=0.7,
        )

        mock_db.conn.execute = AsyncMock()
        mock_db.conn.commit = AsyncMock()

        step = {
            "id": step_id,
            "run_id": run_id,
            "task_id": str(uuid.uuid4()),
            "status": StepStatus.RUNNING.value,
            "recovery_metadata": "{}",
        }
        # Exhausted: cycle = max_cycles
        recovery = RecoveryMetadata(redecompose_cycle=2)

        event_store = AsyncMock()
        with patch("deeptasks.core.recovery_router.SQLiteEventStore", return_value=event_store):
            router = RecoveryRouter(mock_db, max_redecompose_cycles=2)
            action = await router.route(result, step, recovery)

        assert action == RoutingAction.FAIL
