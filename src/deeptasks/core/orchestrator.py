"""Local orchestration loop for plan-level runs with evaluator-driven recovery.

Coordinates run state, dependency-aware step scheduling, step-level
evaluation, and recovery routing (retry, backtrack, re-decompose).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from deeptasks.core.config import get_settings
from deeptasks.core.recovery_router import RecoveryMetadata, RecoveryRouter, RoutingAction
from deeptasks.core.run_service import RunService
from deeptasks.core.scheduler import DAGScheduler
from deeptasks.core.step_evaluator import StepEvaluatorService
from deeptasks.schemas.enums import RunStatus, StepStatus
from deeptasks.schemas.reasoning import StepEvaluationResult, WorkflowStatus
from deeptasks.storage.database import Database

logger = logging.getLogger(__name__)


class OrchestrationService:
    """Coordinates run state, scheduling, evaluation, and recovery."""

    def __init__(self, db: Database, max_parallelism: int = 4) -> None:
        self._db = db
        self._runs = RunService(db)
        self._scheduler = DAGScheduler(db, max_parallelism=max_parallelism)
        settings = get_settings()
        self._evaluator = StepEvaluatorService(
            db,
            evaluation_enabled=settings.deep_agents.step_evaluation_enabled,
        )
        self._recovery = RecoveryRouter(
            db,
            max_retries=settings.deep_agents.max_retries,
            max_input_backtracks=settings.deep_agents.max_input_backtracks,
            max_redecompose_cycles=settings.deep_agents.max_redecompose_cycles,
        )

    async def start_run(self, run_id: str) -> dict | None:
        """Move a queued run to running and schedule ready steps."""
        run = await self._runs.get_run(run_id)
        if not run:
            return None

        if run["status"] == RunStatus.QUEUED.value:
            await self._runs.transition_run(run_id, RunStatus.RUNNING)

        scheduled = await self._scheduler.schedule_ready_steps(run_id)
        return {
            "run_id": run_id,
            "scheduled": scheduled,
        }

    async def finalize_if_complete(self, run_id: str) -> dict | None:
        """Finalize a run when all steps are terminal."""
        run = await self._runs.get_run(run_id)
        if not run:
            return None

        if not await self._scheduler.is_run_complete(run_id):
            return run

        statuses = {step["status"] for step in run.get("steps", [])}
        if StepStatus.FAILED.value in statuses:
            return await self._runs.transition_run(run_id, RunStatus.FAILED)
        if StepStatus.CANCELLED.value in statuses:
            return await self._runs.transition_run(run_id, RunStatus.CANCELLED)
        return await self._runs.transition_run(run_id, RunStatus.COMPLETED)

    async def evaluate_and_route_step(
        self,
        run_id: str,
        step_id: str,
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
    ) -> dict[str, Any]:
        """Evaluate a completed step and route it through recovery.

        This is the main integration point: after execution, call this
        to evaluate the step and apply the appropriate recovery action.

        Args:
            run_id: The run this step belongs to.
            step_id: The completed step.
            task_description: What the task was supposed to do.
            inputs: Task-specific inputs.
            upstream_outputs: Outputs from predecessor steps.
            upstream_artifacts: Artifacts from predecessor steps.
            upstream_facts: Facts from predecessor steps.
            step_output: The executor's output.
            step_artifacts: Artifacts produced.
            step_facts: Facts produced.
            tool_errors: Tool error messages.
            acceptance_criteria: Criteria for completion.
            executor_success: Whether the executor reported success.
            executor_error: Executor error message.

        Returns:
            Dict with evaluation result and routing action taken.
        """
        evaluation = await self._evaluator.evaluate_step(
            step_id=step_id,
            run_id=run_id,
            task_description=task_description,
            inputs=inputs,
            upstream_outputs=upstream_outputs,
            upstream_artifacts=upstream_artifacts,
            upstream_facts=upstream_facts,
            step_output=step_output,
            step_artifacts=step_artifacts,
            step_facts=step_facts,
            tool_errors=tool_errors,
            acceptance_criteria=acceptance_criteria,
            executor_success=executor_success,
            executor_error=executor_error,
        )

        step = await self._get_step(run_id, step_id)
        if not step:
            logger.warning(
                "Step %s not found in run %s before persisting evaluation",
                step_id, run_id,
            )
            return {"evaluation": evaluation.model_dump(), "action": None}

        await self._evaluator.persist_evaluation(evaluation)

        recovery = self._recovery.get_recovery_metadata(step)
        action = await self._recovery.route(evaluation, step, recovery)

        if action == RoutingAction.CONTINUE:
            await self._scheduler.schedule_ready_steps(run_id)

        return {
            "evaluation": evaluation.model_dump(),
            "action": action.value,
        }

    async def _get_step(self, run_id: str, step_id: str) -> dict[str, Any] | None:
        """Get a step record."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM steps WHERE id = ? AND run_id = ?",
            (step_id, run_id),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None
