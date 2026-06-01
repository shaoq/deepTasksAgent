"""Unit tests for step-level evaluator service.

Covers Task 8.3: All four workflow statuses, status priority enforcement,
evaluator lesson generation, and disabled-evaluator fallback behavior.
"""

import json
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from deeptasks.core.step_evaluator import StepEvaluatorService
from deeptasks.schemas.reasoning import (
    EvaluatorLesson,
    RoutingAction,
    StepEvaluationResult,
    WorkflowStatus,
    WORKFLOW_STATUS_PRIORITY,
)
from deeptasks.storage.database import Database


# ---------------------------------------------------------------------------
# All four workflow statuses
# ---------------------------------------------------------------------------


class TestWorkflowStatusClassification:
    """Tests for deterministic classification into the four workflow statuses."""

    @pytest.mark.unit
    async def test_success_when_executor_succeeds(self) -> None:
        """Deterministic evaluation should return SUCCESS when executor reports success."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Do something",
            executor_success=True,
            executor_error=None,
            step_output="done",
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert result.recommended_action == RoutingAction.CONTINUE
        assert result.step_id == "s1"
        assert result.run_id == "r1"

    @pytest.mark.unit
    async def test_execution_error_on_timeout(self) -> None:
        """Timeout errors should classify as EXECUTION_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Do something",
            executor_success=False,
            executor_error="Connection timeout after 30s",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR
        assert result.recommended_action == RoutingAction.RETRY

    @pytest.mark.unit
    async def test_execution_error_on_rate_limit(self) -> None:
        """Rate limit errors should classify as EXECUTION_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Call API",
            executor_success=False,
            executor_error="Rate limit exceeded",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR

    @pytest.mark.unit
    async def test_execution_error_on_api_error(self) -> None:
        """API errors should classify as EXECUTION_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s2",
            run_id="r1",
            task_description="Process data",
            executor_success=False,
            executor_error="API returned 503",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR

    @pytest.mark.unit
    async def test_input_data_error_on_missing_input(self) -> None:
        """Errors mentioning 'missing input' should classify as INPUT_DATA_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Transform data",
            executor_success=False,
            executor_error="Missing input required parameter",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.INPUT_DATA_ERROR
        assert result.recommended_action == RoutingAction.BACKTRACK

    @pytest.mark.unit
    async def test_input_data_error_on_invalid_data(self) -> None:
        """Errors mentioning 'invalid input' should classify as INPUT_DATA_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Validate input",
            executor_success=False,
            executor_error="Invalid input data format in upstream output",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.INPUT_DATA_ERROR

    @pytest.mark.unit
    async def test_input_data_error_on_data_error(self) -> None:
        """Errors mentioning 'input data' should classify as INPUT_DATA_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Process",
            executor_success=False,
            executor_error="Input data schema mismatch",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.INPUT_DATA_ERROR

    @pytest.mark.unit
    async def test_input_data_error_on_input_error(self) -> None:
        """Errors mentioning 'no input' should classify as INPUT_DATA_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Process",
            executor_success=False,
            executor_error="No input file provided",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.INPUT_DATA_ERROR

    @pytest.mark.unit
    async def test_execution_error_as_default_for_unknown(self) -> None:
        """Unknown error patterns should default to EXECUTION_ERROR."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Mystery task",
            executor_success=False,
            executor_error="Something went wrong",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR


# ---------------------------------------------------------------------------
# Status priority enforcement
# ---------------------------------------------------------------------------


class TestStatusPriority:
    """Tests for WORKFLOW_STATUS_PRIORITY ordering."""

    @pytest.mark.unit
    def test_execution_error_highest_priority(self) -> None:
        """EXECUTION_ERROR should have the highest priority (lowest number)."""
        assert WORKFLOW_STATUS_PRIORITY[WorkflowStatus.EXECUTION_ERROR] == 0

    @pytest.mark.unit
    def test_input_data_error_second_priority(self) -> None:
        """INPUT_DATA_ERROR should have the second-highest priority."""
        assert WORKFLOW_STATUS_PRIORITY[WorkflowStatus.INPUT_DATA_ERROR] == 1

    @pytest.mark.unit
    def test_job_too_complicated_third_priority(self) -> None:
        """JOB_TOO_COMPLICATED_ERROR should have the third priority."""
        assert WORKFLOW_STATUS_PRIORITY[WorkflowStatus.JOB_TOO_COMPLICATED_ERROR] == 2

    @pytest.mark.unit
    def test_success_lowest_priority(self) -> None:
        """SUCCESS should have the lowest priority (highest number)."""
        assert WORKFLOW_STATUS_PRIORITY[WorkflowStatus.SUCCESS] == 3

    @pytest.mark.unit
    def test_priority_ordering_is_monotonic(self) -> None:
        """Each status should have a distinct priority in the correct order."""
        priorities = [
            WORKFLOW_STATUS_PRIORITY[WorkflowStatus.EXECUTION_ERROR],
            WORKFLOW_STATUS_PRIORITY[WorkflowStatus.INPUT_DATA_ERROR],
            WORKFLOW_STATUS_PRIORITY[WorkflowStatus.JOB_TOO_COMPLICATED_ERROR],
            WORKFLOW_STATUS_PRIORITY[WorkflowStatus.SUCCESS],
        ]
        assert priorities == sorted(priorities)
        assert len(set(priorities)) == 4

    @pytest.mark.unit
    def test_all_four_statuses_have_priorities(self) -> None:
        """Every WorkflowStatus member should have a defined priority."""
        for status in WorkflowStatus:
            assert status in WORKFLOW_STATUS_PRIORITY


# ---------------------------------------------------------------------------
# Evaluator lesson generation
# ---------------------------------------------------------------------------


class TestLessonGeneration:
    """Tests for lesson creation in non-success deterministic evaluations."""

    @pytest.mark.unit
    async def test_no_lesson_on_success(self) -> None:
        """Deterministic SUCCESS should not produce a lesson."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Task",
            executor_success=True,
            executor_error=None,
            step_output="ok",
            acceptance_criteria=None,
        )

        assert result.lesson is None

    @pytest.mark.unit
    async def test_lesson_on_execution_error(self) -> None:
        """EXECUTION_ERROR should produce a lesson with summary and suggested_fix."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Task",
            executor_success=False,
            executor_error="Connection timeout after 30s",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.lesson is not None
        assert isinstance(result.lesson, EvaluatorLesson)
        assert "timeout" in result.lesson.summary.lower()
        assert result.lesson.details != ""
        assert result.lesson.suggested_fix != ""

    @pytest.mark.unit
    async def test_lesson_on_input_data_error(self) -> None:
        """INPUT_DATA_ERROR should produce a lesson referencing the error."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Task",
            executor_success=False,
            executor_error="Missing input required field",
            step_output=None,
            acceptance_criteria=None,
        )

        assert result.lesson is not None
        assert "missing" in result.lesson.summary.lower()

    @pytest.mark.unit
    async def test_lesson_fields_populated(self) -> None:
        """Lesson should have summary, details, and suggested_fix all populated."""
        svc = _make_service()
        result = svc._deterministic_evaluate(
            step_id="s1",
            run_id="r1",
            task_description="Task",
            executor_success=False,
            executor_error="Input data invalid",
            step_output=None,
            acceptance_criteria=None,
        )

        lesson = result.lesson
        assert lesson is not None
        assert isinstance(lesson.summary, str)
        assert len(lesson.summary) > 0
        assert isinstance(lesson.details, str)
        assert len(lesson.details) > 0
        assert isinstance(lesson.suggested_fix, str)
        assert len(lesson.suggested_fix) > 0

    @pytest.mark.unit
    async def test_model_response_no_lesson_on_success(self) -> None:
        """Model-parsed SUCCESS should not produce a lesson."""
        svc = _make_service()
        result = svc._parse_model_response(
            raw='{"workflow_status": "success", "evaluation_text": "ok", "confidence": 0.95}',
            step_id="s1",
            run_id="r1",
        )

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert result.lesson is None

    @pytest.mark.unit
    async def test_model_response_lesson_on_failure(self) -> None:
        """Model-parsed failure status should produce a lesson."""
        svc = _make_service()
        raw = (
            '{"workflow_status": "execution_error", '
            '"evaluation_text": "Tool crashed", '
            '"lesson": {"summary": "Tool crash", "details": "details here", '
            '"suggested_fix": "retry", "affected_upstream_step_ids": []}, '
            '"confidence": 0.8}'
        )
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.lesson is not None
        assert result.lesson.summary == "Tool crash"
        assert result.lesson.details == "details here"
        assert result.lesson.suggested_fix == "retry"


# ---------------------------------------------------------------------------
# Disabled-evaluator fallback behavior
# ---------------------------------------------------------------------------


class TestDisabledEvaluatorFallback:
    """Tests for _skipped_evaluation when evaluation is disabled."""

    @pytest.mark.unit
    async def test_success_when_executor_succeeds(self) -> None:
        """Disabled evaluator should return SUCCESS on executor success."""
        svc = _make_service(evaluation_enabled=False)
        result = svc._skipped_evaluation(
            step_id="s1",
            run_id="r1",
            executor_success=True,
            executor_error=None,
        )

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert result.recommended_action == RoutingAction.CONTINUE

    @pytest.mark.unit
    async def test_execution_error_when_executor_fails(self) -> None:
        """Disabled evaluator should return EXECUTION_ERROR on executor failure."""
        svc = _make_service(evaluation_enabled=False)
        result = svc._skipped_evaluation(
            step_id="s1",
            run_id="r1",
            executor_success=False,
            executor_error="some error",
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR
        assert result.recommended_action == RoutingAction.RETRY

    @pytest.mark.unit
    async def test_confidence_is_one(self) -> None:
        """Disabled evaluator should return confidence 1.0 (no uncertainty)."""
        svc = _make_service(evaluation_enabled=False)
        result = svc._skipped_evaluation(
            step_id="s1",
            run_id="r1",
            executor_success=True,
            executor_error=None,
        )

        assert result.confidence == 1.0

    @pytest.mark.unit
    async def test_evaluation_text_indicates_skipped(self) -> None:
        """Evaluation text should note that evaluation was skipped."""
        svc = _make_service(evaluation_enabled=False)
        result = svc._skipped_evaluation(
            step_id="s1",
            run_id="r1",
            executor_success=True,
            executor_error=None,
        )

        assert "skipped" in result.evaluation_text.lower()

    @pytest.mark.unit
    async def test_no_lesson_when_skipped(self) -> None:
        """Skipped evaluation should not produce a lesson."""
        svc = _make_service(evaluation_enabled=False)
        result = svc._skipped_evaluation(
            step_id="s1",
            run_id="r1",
            executor_success=False,
            executor_error="error",
        )

        assert result.lesson is None

    @pytest.mark.unit
    async def test_evaluate_step_delegates_to_skipped_when_disabled(self) -> None:
        """evaluate_step should call _skipped_evaluation when evaluation is disabled."""
        svc = _make_service(evaluation_enabled=False)
        result = await svc.evaluate_step(
            step_id="s1",
            run_id="r1",
            task_description="Task",
            executor_success=True,
        )

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert "skipped" in result.evaluation_text.lower()

    @pytest.mark.unit
    async def test_evaluate_step_uses_deterministic_when_no_model(self) -> None:
        """evaluate_step should fall back to deterministic when no model is available."""
        svc = _make_service(evaluation_enabled=True)

        with patch(
            "deeptasks.core.step_evaluator.ModelProviderFactory"
        ) as mock_factory_cls:
            mock_factory = MagicMock()
            mock_factory.get_default_model = AsyncMock(
                side_effect=RuntimeError("no model")
            )
            mock_factory_cls.return_value = mock_factory

            result = await svc.evaluate_step(
                step_id="s1",
                run_id="r1",
                task_description="Task",
                executor_success=True,
            )

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert result.step_id == "s1"


# ---------------------------------------------------------------------------
# Model response parsing
# ---------------------------------------------------------------------------


class TestModelResponseParsing:
    """Tests for _parse_model_response edge cases."""

    @pytest.mark.unit
    async def test_invalid_json_falls_back_to_execution_error(self) -> None:
        """Malformed JSON should produce a low-confidence EXECUTION_ERROR with RETRY."""
        svc = _make_service()
        result = svc._parse_model_response(
            raw="not valid json at all",
            step_id="s1",
            run_id="r1",
        )

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR
        assert result.recommended_action == RoutingAction.RETRY
        assert result.confidence == 0.3
        assert "Failed to parse" in result.evaluation_text

    @pytest.mark.unit
    async def test_unknown_status_falls_back_to_success(self) -> None:
        """An unrecognized workflow_status value should default to SUCCESS."""
        svc = _make_service()
        raw = '{"workflow_status": "unknown_status", "evaluation_text": "huh"}'
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.workflow_status == WorkflowStatus.SUCCESS

    @pytest.mark.unit
    async def test_routing_action_from_status(self) -> None:
        """Routing action should be derived from workflow status when no override."""
        svc = _make_service()
        raw = '{"workflow_status": "input_data_error", "evaluation_text": "bad input"}'
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.recommended_action == RoutingAction.BACKTRACK

    @pytest.mark.unit
    async def test_model_overrides_routing_action(self) -> None:
        """Model-specified recommended_action should take precedence."""
        svc = _make_service()
        raw = (
            '{"workflow_status": "execution_error", '
            '"evaluation_text": "err", '
            '"recommended_action": "fail"}'
        )
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.recommended_action == RoutingAction.FAIL

    @pytest.mark.unit
    async def test_invalid_model_action_uses_status_default(self) -> None:
        """An invalid recommended_action should be ignored in favor of status-based default."""
        svc = _make_service()
        raw = (
            '{"workflow_status": "execution_error", '
            '"evaluation_text": "err", '
            '"recommended_action": "nonexistent_action"}'
        )
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.recommended_action == RoutingAction.RETRY

    @pytest.mark.unit
    async def test_confidence_default_when_missing(self) -> None:
        """Missing confidence should default to 0.8."""
        svc = _make_service()
        raw = '{"workflow_status": "success", "evaluation_text": "ok"}'
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.confidence == 0.8


# ---------------------------------------------------------------------------
# Routing action mapping
# ---------------------------------------------------------------------------


class TestRoutingActionMapping:
    """Tests for correct routing action per workflow status."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("status", "expected_action"),
        [
            (WorkflowStatus.SUCCESS, RoutingAction.CONTINUE),
            (WorkflowStatus.EXECUTION_ERROR, RoutingAction.RETRY),
            (WorkflowStatus.INPUT_DATA_ERROR, RoutingAction.BACKTRACK),
            (WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, RoutingAction.REDECOMPOSE),
        ],
    )
    async def test_deterministic_routing_per_status(
        self, status: WorkflowStatus, expected_action: RoutingAction
    ) -> None:
        """Each workflow status should map to the expected routing action via model parsing."""
        svc = _make_service()
        raw = f'{{"workflow_status": "{status.value}", "evaluation_text": "test"}}'
        result = svc._parse_model_response(raw, step_id="s1", run_id="r1")

        assert result.workflow_status == status
        assert result.recommended_action == expected_action


# ---------------------------------------------------------------------------
# Context building
# ---------------------------------------------------------------------------


class TestContextBuilding:
    """Tests for _build_evaluation_context prompt construction."""

    @pytest.mark.unit
    async def test_context_includes_task_description(self) -> None:
        """Task description should appear in the evaluation context."""
        svc = _make_service()
        ctx = svc._build_evaluation_context(
            "Analyze data files",
            inputs={"file": "data.csv"},
        )

        assert "Analyze data files" in ctx

    @pytest.mark.unit
    async def test_context_includes_inputs(self) -> None:
        """Inputs should be serialized into the context."""
        svc = _make_service()
        ctx = svc._build_evaluation_context(
            "Task",
            inputs={"key": "value"},
        )

        assert "key" in ctx
        assert "value" in ctx

    @pytest.mark.unit
    async def test_context_includes_executor_error(self) -> None:
        """Executor error should be included when present."""
        svc = _make_service()
        ctx = svc._build_evaluation_context(
            "Task",
            executor_error="Connection timeout",
        )

        assert "Connection timeout" in ctx

    @pytest.mark.unit
    async def test_context_omits_empty_sections(self) -> None:
        """Sections with no data should be omitted from the context."""
        svc = _make_service()
        ctx = svc._build_evaluation_context("Simple task")

        assert "Inputs" not in ctx
        assert "Upstream Outputs" not in ctx
        assert "Tool Errors" not in ctx


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


class TestPersistence:
    """Tests for evaluation result persistence."""

    @pytest.mark.unit
    async def test_persist_writes_to_step_evaluations_table(self) -> None:
        """persist_evaluation should INSERT into step_evaluations."""
        db = MagicMock(spec=Database)
        db.conn = AsyncMock()
        svc = StepEvaluatorService(db, evaluation_enabled=True)

        result = StepEvaluationResult(
            step_id="s1",
            run_id="r1",
            workflow_status=WorkflowStatus.EXECUTION_ERROR,
            evaluation_text="Test evaluation",
            lesson=EvaluatorLesson(summary="Test lesson"),
            recommended_action=RoutingAction.RETRY,
            confidence=0.8,
        )

        record_id = await svc.persist_evaluation(result)

        assert record_id is not None
        db.conn.execute.assert_called_once()
        call_args = db.conn.execute.call_args[0]
        assert "step_evaluations" in call_args[0]
        assert "execution_error" in call_args[1]
        db.conn.commit.assert_called_once()

    @pytest.mark.unit
    async def test_persist_generates_unique_id(self) -> None:
        """Each persist call should generate a unique record ID."""
        db = MagicMock(spec=Database)
        db.conn = AsyncMock()
        svc = StepEvaluatorService(db, evaluation_enabled=True)

        result = StepEvaluationResult(
            step_id="s1",
            run_id="r1",
            workflow_status=WorkflowStatus.SUCCESS,
            evaluation_text="OK",
            recommended_action=RoutingAction.CONTINUE,
            confidence=0.9,
        )

        id1 = await svc.persist_evaluation(result)
        id2 = await svc.persist_evaluation(result)

        assert id1 != id2


# ---------------------------------------------------------------------------
# Row-to-result conversion
# ---------------------------------------------------------------------------


class TestRowToResultConversion:
    """Tests for _row_to_result static method."""

    @pytest.mark.unit
    async def test_converts_success_row(self) -> None:
        """A success row should convert to a StepEvaluationResult without lesson."""
        data = {
            "step_id": "s1",
            "run_id": "r1",
            "workflow_status": "success",
            "evaluation_text": "All good",
            "lesson_summary": "",
            "lesson_details": "",
            "lesson_suggested_fix": "",
            "recommended_action": "continue",
            "confidence": 0.95,
            "evidence_references": "[]",
        }
        result = StepEvaluatorService._row_to_result(data)

        assert result.workflow_status == WorkflowStatus.SUCCESS
        assert result.lesson is None
        assert result.confidence == 0.95

    @pytest.mark.unit
    async def test_converts_error_row_with_lesson(self) -> None:
        """An error row with lesson_summary should produce a lesson."""
        data = {
            "step_id": "s1",
            "run_id": "r1",
            "workflow_status": "execution_error",
            "evaluation_text": "Timeout",
            "lesson_summary": "Timeout occurred",
            "lesson_details": "Connection timed out after 30s",
            "lesson_suggested_fix": "Increase timeout",
            "recommended_action": "retry",
            "confidence": 0.8,
            "evidence_references": '["log1"]',
        }
        result = StepEvaluatorService._row_to_result(data)

        assert result.workflow_status == WorkflowStatus.EXECUTION_ERROR
        assert result.lesson is not None
        assert result.lesson.summary == "Timeout occurred"
        assert result.evidence_references == ["log1"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_service(evaluation_enabled: bool = True) -> StepEvaluatorService:
    """Create a StepEvaluatorService with a mocked Database (no I/O)."""
    db = MagicMock(spec=Database)
    return StepEvaluatorService(db, evaluation_enabled=evaluation_enabled)
