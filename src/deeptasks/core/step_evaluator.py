"""Step-level reasoning evaluation service.

Evaluates individual step execution results against the task goal, inputs,
upstream evidence, expected outputs, acceptance criteria, artifacts, facts,
tool errors, and executor metadata. Produces a four-state workflow status,
lesson, and routing recommendation.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import ChatMessage
from deeptasks.schemas.enums import StepStatus
from deeptasks.schemas.provider import ProviderRole
from deeptasks.schemas.reasoning import (
    EvaluatorLesson,
    RoutingAction,
    StepEvaluationResult,
    WorkflowStatus,
    WORKFLOW_STATUS_PRIORITY,
)
from deeptasks.storage.database import Database

logger = logging.getLogger(__name__)

_EVALUATOR_SYSTEM_PROMPT = """You are a step-level task evaluator for an AI agent orchestration system.

Given a task's goal, inputs, upstream evidence, execution output, artifacts, facts, tool errors, and acceptance criteria, classify the step result into exactly one workflow status:

1. SUCCESS - The task completed satisfactorily and meets acceptance criteria
2. EXECUTION_ERROR - A tool, runtime, or infrastructure error occurred (not a data problem)
3. INPUT_DATA_ERROR - The upstream input data was wrong, missing, or insufficient (the step itself could succeed with correct input)
4. JOB_TOO_COMPLICATED_ERROR - The task is too large or complex and should be decomposed into smaller subtasks

When multiple statuses could apply, use this priority: EXECUTION_ERROR > INPUT_DATA_ERROR > JOB_TOO_COMPLICATED_ERROR > SUCCESS.

If the step was intentionally designed to run without upstream input, do NOT classify it as INPUT_DATA_ERROR due to empty input.

Respond with ONLY valid JSON:
{
    "workflow_status": "success|execution_error|input_data_error|job_too_complicated_error",
    "evaluation_text": "Brief evaluation reasoning",
    "lesson": {
        "summary": "Concise lesson summary",
        "details": "Detailed explanation",
        "suggested_fix": "What should change",
        "affected_upstream_step_ids": []
    },
    "confidence": 0.0-1.0,
    "evidence_references": []
}"""


class StepEvaluatorService:
    """Evaluates individual step execution results."""

    def __init__(self, db: Database, evaluation_enabled: bool = True) -> None:
        self._db = db
        self._evaluation_enabled = evaluation_enabled
        self._model_factory: ModelProviderFactory | None = None

    async def evaluate_step(
        self,
        step_id: str,
        run_id: str,
        task_description: str,
        *,
        inputs: dict[str, Any] | None = None,
        upstream_outputs: list[dict[str, Any]] | None = None,
        upstream_artifacts: list[dict[str, Any]] | None = None,
        upstream_facts: list[dict[str, Any]] | None = None,
        step_output: Any = None,
        step_artifacts: list[dict[str, Any]] | None = None,
        step_facts: list[dict[str, Any]] | None = None,
        tool_errors: list[str] | None = None,
        acceptance_criteria: list[dict[str, Any]] | None = None,
        executor_success: bool = True,
        executor_error: str | None = None,
    ) -> StepEvaluationResult:
        """Evaluate a step execution result.

        Args:
            step_id: The step being evaluated.
            run_id: The run this step belongs to.
            task_description: What the task was supposed to do.
            inputs: Task-specific inputs.
            upstream_outputs: Outputs from predecessor steps.
            upstream_artifacts: Artifacts from predecessor steps.
            upstream_facts: Facts from predecessor steps.
            step_output: The executor's output.
            step_artifacts: Artifacts produced by the step.
            step_facts: Facts produced by the step.
            tool_errors: Tool error messages if any.
            acceptance_criteria: Criteria for task completion.
            executor_success: Whether the executor reported success.
            executor_error: Executor error message if any.

        Returns:
            StepEvaluationResult with workflow status, lesson, and routing.
        """
        if not self._evaluation_enabled:
            return self._skipped_evaluation(
                step_id, run_id, executor_success, executor_error
            )

        # Try model-backed evaluation
        try:
            if self._model_factory is None:
                self._model_factory = ModelProviderFactory(self._db)
            model = await self._model_factory.get_default_model(ProviderRole.EVALUATION)
            return await self._model_evaluate(
                model, step_id, run_id, task_description,
                inputs=inputs, upstream_outputs=upstream_outputs,
                upstream_artifacts=upstream_artifacts, upstream_facts=upstream_facts,
                step_output=step_output, step_artifacts=step_artifacts,
                step_facts=step_facts, tool_errors=tool_errors,
                acceptance_criteria=acceptance_criteria,
                executor_success=executor_success, executor_error=executor_error,
            )
        except RuntimeError:
            logger.info("No evaluation model available; using deterministic evaluation")
            return self._deterministic_evaluate(
                step_id, run_id, task_description,
                executor_success=executor_success, executor_error=executor_error,
                step_output=step_output, acceptance_criteria=acceptance_criteria,
            )

    async def persist_evaluation(self, result: StepEvaluationResult) -> str:
        """Persist evaluation result to the step_evaluations table.

        Args:
            result: The evaluation result to persist.

        Returns:
            The ID of the persisted record.
        """
        record_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        lesson = result.lesson
        lesson_summary = lesson.summary if lesson else ""
        lesson_details = lesson.details if lesson else ""
        lesson_suggested_fix = lesson.suggested_fix if lesson else ""

        await self._db.conn.execute(
            """INSERT INTO step_evaluations
               (id, step_id, run_id, workflow_status, evaluation_text,
                lesson_summary, lesson_details, lesson_suggested_fix,
                recommended_action, confidence, evidence_references,
                evaluator_skipped, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                record_id,
                result.step_id,
                result.run_id,
                result.workflow_status.value,
                result.evaluation_text,
                lesson_summary,
                lesson_details,
                lesson_suggested_fix,
                result.recommended_action.value,
                result.confidence,
                json.dumps(result.evidence_references),
                0,
                now,
            ),
        )
        await self._db.conn.commit()
        return record_id

    async def get_step_evaluation(self, step_id: str) -> StepEvaluationResult | None:
        """Get the latest evaluation for a step."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM step_evaluations WHERE step_id = ? ORDER BY created_at DESC LIMIT 1",
            (step_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        data = dict(row)
        return self._row_to_result(data)

    async def _model_evaluate(
        self,
        model: Any,
        step_id: str,
        run_id: str,
        task_description: str,
        **kwargs: Any,
    ) -> StepEvaluationResult:
        """Evaluate using the model provider."""
        context = self._build_evaluation_context(task_description, **kwargs)
        messages = [
            ChatMessage(role="system", content=_EVALUATOR_SYSTEM_PROMPT),
            ChatMessage(role="user", content=context),
        ]
        response = await model.chat(messages, temperature=0.2, max_tokens=2048)
        return self._parse_model_response(response["content"], step_id, run_id)

    def _deterministic_evaluate(
        self,
        step_id: str,
        run_id: str,
        task_description: str,
        *,
        executor_success: bool,
        executor_error: str | None,
        step_output: Any,
        acceptance_criteria: list[dict[str, Any]] | None,
    ) -> StepEvaluationResult:
        """Fallback deterministic evaluation."""
        if executor_success:
            return StepEvaluationResult(
                step_id=step_id,
                run_id=run_id,
                workflow_status=WorkflowStatus.SUCCESS,
                evaluation_text="Executor reported success",
                recommended_action=RoutingAction.CONTINUE,
                confidence=0.9,
            )

        error_msg = executor_error or "Unknown error"
        # Classify by error patterns
        if any(term in error_msg.lower() for term in ("timeout", "connection", "rate limit", "api error", "server error", "permission denied", "auth", "503", "500", "socket")):
            workflow_status = WorkflowStatus.EXECUTION_ERROR
        elif any(term in error_msg.lower() for term in ("missing input", "invalid input", "input data", "no input", "empty input", "upstream error", "predecessor failed")):
            workflow_status = WorkflowStatus.INPUT_DATA_ERROR
        else:
            workflow_status = WorkflowStatus.EXECUTION_ERROR

        action_map = {
            WorkflowStatus.EXECUTION_ERROR: RoutingAction.RETRY,
            WorkflowStatus.INPUT_DATA_ERROR: RoutingAction.BACKTRACK,
            WorkflowStatus.JOB_TOO_COMPLICATED_ERROR: RoutingAction.REDECOMPOSE,
        }

        return StepEvaluationResult(
            step_id=step_id,
            run_id=run_id,
            workflow_status=workflow_status,
            evaluation_text=f"Deterministic: {error_msg}",
            lesson=EvaluatorLesson(
                summary=error_msg,
                details=f"Step failed with: {error_msg}",
                suggested_fix="Review error and retry or adjust inputs",
            ),
            recommended_action=action_map.get(workflow_status, RoutingAction.FAIL),
            confidence=0.6,
        )

    def _skipped_evaluation(
        self,
        step_id: str,
        run_id: str,
        executor_success: bool,
        executor_error: str | None,
    ) -> StepEvaluationResult:
        """Return a result when evaluation is disabled."""
        if executor_success:
            workflow_status = WorkflowStatus.SUCCESS
            action = RoutingAction.CONTINUE
        else:
            workflow_status = WorkflowStatus.EXECUTION_ERROR
            action = RoutingAction.RETRY

        return StepEvaluationResult(
            step_id=step_id,
            run_id=run_id,
            workflow_status=workflow_status,
            evaluation_text="Evaluation skipped (disabled)",
            recommended_action=action,
            confidence=1.0,
        )

    def _build_evaluation_context(self, task_description: str, **kwargs: Any) -> str:
        """Build the evaluation context prompt."""

        def _truncate(value: str, limit: int = 3000) -> str:
            return value if len(value) <= limit else value[:limit] + "...[truncated]"

        parts = [f"## Task\n{task_description}"]

        if kwargs.get("inputs"):
            parts.append(f"## Inputs\n{_truncate(json.dumps(kwargs['inputs'], default=str))}")
        if kwargs.get("upstream_outputs"):
            parts.append(f"## Upstream Outputs\n{_truncate(json.dumps(kwargs['upstream_outputs'], default=str))}")
        if kwargs.get("upstream_facts"):
            parts.append(f"## Upstream Facts\n{_truncate(json.dumps(kwargs['upstream_facts'], default=str))}")
        if kwargs.get("acceptance_criteria"):
            parts.append(f"## Acceptance Criteria\n{_truncate(json.dumps(kwargs['acceptance_criteria'], default=str))}")
        if kwargs.get("executor_success") is not None:
            parts.append(f"## Executor Success: {kwargs['executor_success']}")
        if kwargs.get("executor_error"):
            parts.append(f"## Executor Error\n{kwargs['executor_error']}")
        if kwargs.get("step_output"):
            output_str = str(kwargs['step_output'])
            parts.append(f"## Step Output\n{_truncate(output_str)}")
        if kwargs.get("tool_errors"):
            parts.append(f"## Tool Errors\n{_truncate(json.dumps(kwargs['tool_errors']))}")

        return "\n\n".join(parts)

    def _parse_model_response(
        self, raw: str, step_id: str, run_id: str
    ) -> StepEvaluationResult:
        """Parse the model's evaluation response."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Failed to parse model evaluation response as JSON: %s", raw[:200])
            return StepEvaluationResult(
                step_id=step_id,
                run_id=run_id,
                workflow_status=WorkflowStatus.EXECUTION_ERROR,
                evaluation_text="Failed to parse model evaluation response",
                recommended_action=RoutingAction.RETRY,
                confidence=0.3,
            )

        status_str = data.get("workflow_status", "success")
        try:
            workflow_status = WorkflowStatus(status_str)
        except ValueError:
            workflow_status = WorkflowStatus.SUCCESS

        lesson_data = data.get("lesson")
        lesson = None
        if lesson_data and workflow_status != WorkflowStatus.SUCCESS:
            lesson = EvaluatorLesson(
                summary=lesson_data.get("summary", ""),
                details=lesson_data.get("details", ""),
                suggested_fix=lesson_data.get("suggested_fix", ""),
                affected_upstream_step_ids=lesson_data.get("affected_upstream_step_ids", []),
            )

        # Determine routing action from status
        action_map = {
            WorkflowStatus.SUCCESS: RoutingAction.CONTINUE,
            WorkflowStatus.EXECUTION_ERROR: RoutingAction.RETRY,
            WorkflowStatus.INPUT_DATA_ERROR: RoutingAction.BACKTRACK,
            WorkflowStatus.JOB_TOO_COMPLICATED_ERROR: RoutingAction.REDECOMPOSE,
        }
        recommended_action = action_map.get(workflow_status, RoutingAction.CONTINUE)

        # If model suggested a specific action, prefer it
        model_action = data.get("recommended_action")
        if model_action:
            try:
                recommended_action = RoutingAction(model_action)
            except ValueError:
                pass

        raw_confidence = data.get("confidence", 0.8)
        confidence = max(0.0, min(1.0, float(raw_confidence)))

        return StepEvaluationResult(
            step_id=step_id,
            run_id=run_id,
            workflow_status=workflow_status,
            evaluation_text=data.get("evaluation_text", ""),
            lesson=lesson,
            recommended_action=recommended_action,
            confidence=confidence,
            evidence_references=data.get("evidence_references", []),
        )

    @staticmethod
    def _row_to_result(data: dict) -> StepEvaluationResult:
        """Convert a database row to StepEvaluationResult."""
        workflow_status = WorkflowStatus(data.get("workflow_status", "success"))
        recommended_action = RoutingAction(data.get("recommended_action", "continue"))

        lesson = None
        lesson_summary = data.get("lesson_summary", "")
        if lesson_summary and workflow_status != WorkflowStatus.SUCCESS:
            lesson = EvaluatorLesson(
                summary=lesson_summary,
                details=data.get("lesson_details", ""),
                suggested_fix=data.get("lesson_suggested_fix", ""),
            )

        return StepEvaluationResult(
            step_id=data["step_id"],
            run_id=data.get("run_id", ""),
            workflow_status=workflow_status,
            evaluation_text=data.get("evaluation_text", ""),
            lesson=lesson,
            recommended_action=recommended_action,
            confidence=data.get("confidence", 1.0),
            evidence_references=json.loads(data.get("evidence_references", "[]")),
        )
