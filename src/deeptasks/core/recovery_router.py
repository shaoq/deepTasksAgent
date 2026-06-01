"""Recovery routing for evaluator-driven step orchestration.

Consumes step-level evaluator recommendations and routes steps through
bounded recovery actions: continue, retry, backtrack, re-decompose, or fail.
"""

import json
import logging
import uuid
from datetime import datetime
from typing import Any

from deeptasks.schemas.enums import EventType, StepStatus, TaskStatus
from deeptasks.schemas.reasoning import (
    RecoveryEvent,
    RecoveryMetadata,
    RoutingAction,
    StepEvaluationResult,
    TaskLineage,
    WorkflowStatus,
)
from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore

logger = logging.getLogger(__name__)


class RecoveryLimitExhausted(Exception):
    """Raised when all recovery options are exhausted."""


class RecoveryRouter:
    """Routes evaluated steps through bounded recovery actions."""

    def __init__(
        self,
        db: Database,
        max_retries: int = 3,
        max_input_backtracks: int = 2,
        max_redecompose_cycles: int = 2,
    ) -> None:
        self._db = db
        self._max_retries = max_retries
        self._max_input_backtracks = max_input_backtracks
        self._max_redecompose_cycles = max_redecompose_cycles
        self._event_store = SQLiteEventStore(db)

    async def route(
        self,
        evaluation: StepEvaluationResult,
        step: dict[str, Any],
        recovery: RecoveryMetadata,
    ) -> RoutingAction:
        """Route a step evaluation to the appropriate recovery action.

        Args:
            evaluation: The step-level evaluation result.
            step: The step record being routed.
            recovery: Current recovery metadata for this step.

        Returns:
            The selected RoutingAction.
        """
        status = evaluation.workflow_status
        action = evaluation.recommended_action

        if status == WorkflowStatus.SUCCESS:
            return await self._route_success(evaluation, step)

        if status == WorkflowStatus.EXECUTION_ERROR:
            return await self._route_execution_error(evaluation, step, recovery)

        if status == WorkflowStatus.INPUT_DATA_ERROR:
            return await self._route_input_error(evaluation, step, recovery)

        if status == WorkflowStatus.JOB_TOO_COMPLICATED_ERROR:
            return await self._route_too_complicated(evaluation, step, recovery)

        return RoutingAction.FAIL

    async def _route_success(
        self,
        evaluation: StepEvaluationResult,
        step: dict[str, Any],
    ) -> RoutingAction:
        """Route SUCCESS to normal completion."""
        now = datetime.now().isoformat()
        step_id = step.get("id", "")
        run_id = step.get("run_id", "")
        task_id = step.get("task_id", "")

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ? WHERE id = ?",
            (StepStatus.COMPLETED.value, now, step_id),
        )
        if task_id:
            await self._db.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (TaskStatus.COMPLETED.value, now, task_id),
            )

        await self._emit_recovery_event(
            run_id, WorkflowStatus.SUCCESS, RoutingAction.CONTINUE,
            step_id=step_id, task_id=task_id,
        )
        await self._db.conn.commit()
        return RoutingAction.CONTINUE

    async def _route_execution_error(
        self,
        evaluation: StepEvaluationResult,
        step: dict[str, Any],
        recovery: RecoveryMetadata,
    ) -> RoutingAction:
        """Route EXECUTION_ERROR to retry or failure."""
        step_id = step.get("id", "")
        run_id = step.get("run_id", "")
        task_id = step.get("task_id", "")

        if recovery.attempt < self._max_retries:
            # Retry the same step
            now = datetime.now().isoformat()
            new_attempt = recovery.attempt + 1
            lesson = evaluation.lesson.summary if evaluation.lesson else ""

            await self._db.conn.execute(
                "UPDATE steps SET status = ?, attempt = ?, error = ? WHERE id = ?",
                (StepStatus.PENDING.value, new_attempt, lesson, step_id),
            )

            await self._update_recovery_metadata(step_id, RecoveryMetadata(
                attempt=new_attempt,
                backtrack_cycle=recovery.backtrack_cycle,
                redecompose_cycle=recovery.redecompose_cycle,
                last_workflow_status=WorkflowStatus.EXECUTION_ERROR,
                last_lesson=lesson,
                last_routing_action=RoutingAction.RETRY,
            ))

            await self._emit_recovery_event(
                run_id, WorkflowStatus.EXECUTION_ERROR, RoutingAction.RETRY,
                lesson=lesson, attempt=new_attempt, step_id=step_id, task_id=task_id,
            )
            await self._db.conn.commit()
            return RoutingAction.RETRY

        # Exhausted: mark as failed
        now = datetime.now().isoformat()
        lesson = evaluation.lesson.summary if evaluation.lesson else "Max retries exhausted"

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ?, error = ? WHERE id = ?",
            (StepStatus.FAILED.value, now, lesson, step_id),
        )
        if task_id:
            await self._db.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (TaskStatus.FAILED.value, now, task_id),
            )

        await self._emit_recovery_event(
            run_id, WorkflowStatus.EXECUTION_ERROR, RoutingAction.FAIL,
            lesson=lesson, attempt=recovery.attempt, step_id=step_id, task_id=task_id,
        )
        await self._db.conn.commit()
        return RoutingAction.FAIL

    async def _route_input_error(
        self,
        evaluation: StepEvaluationResult,
        step: dict[str, Any],
        recovery: RecoveryMetadata,
    ) -> RoutingAction:
        """Route INPUT_DATA_ERROR to backtrack or downgrade."""
        step_id = step.get("id", "")
        run_id = step.get("run_id", "")
        task_id = step.get("task_id", "")

        if recovery.backtrack_cycle < self._max_input_backtracks:
            # Backtrack: reset upstream predecessors and current step
            new_cycle = recovery.backtrack_cycle + 1
            lesson = evaluation.lesson.summary if evaluation.lesson else ""
            affected_ids = (
                evaluation.lesson.affected_upstream_step_ids
                if evaluation.lesson else []
            )

            await self._reset_steps_for_backtrack(
                run_id, step_id, affected_ids, lesson
            )

            await self._update_recovery_metadata(step_id, RecoveryMetadata(
                attempt=recovery.attempt,
                backtrack_cycle=new_cycle,
                redecompose_cycle=recovery.redecompose_cycle,
                last_workflow_status=WorkflowStatus.INPUT_DATA_ERROR,
                last_lesson=lesson,
                last_routing_action=RoutingAction.BACKTRACK,
            ))

            await self._emit_recovery_event(
                run_id, WorkflowStatus.INPUT_DATA_ERROR, RoutingAction.BACKTRACK,
                lesson=lesson, backtrack_cycle=new_cycle, step_id=step_id,
                task_id=task_id, affected_step_ids=affected_ids,
            )
            await self._db.conn.commit()
            return RoutingAction.BACKTRACK

        # Exhausted: downgrade to execution failure
        now = datetime.now().isoformat()
        lesson = (
            f"Input backtrack limit exhausted: "
            f"{evaluation.lesson.summary if evaluation.lesson else ''}"
        )

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ?, error = ? WHERE id = ?",
            (StepStatus.FAILED.value, now, lesson, step_id),
        )
        if task_id:
            await self._db.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (TaskStatus.FAILED.value, now, task_id),
            )

        await self._emit_recovery_event(
            run_id, WorkflowStatus.INPUT_DATA_ERROR, RoutingAction.FAIL,
            lesson=lesson, backtrack_cycle=recovery.backtrack_cycle,
            step_id=step_id, task_id=task_id,
        )
        await self._db.conn.commit()
        return RoutingAction.FAIL

    async def _route_too_complicated(
        self,
        evaluation: StepEvaluationResult,
        step: dict[str, Any],
        recovery: RecoveryMetadata,
    ) -> RoutingAction:
        """Route JOB_TOO_COMPLICATED_ERROR to re-decomposition or failure."""
        step_id = step.get("id", "")
        run_id = step.get("run_id", "")
        task_id = step.get("task_id", "")

        if recovery.redecompose_cycle < self._max_redecompose_cycles:
            new_cycle = recovery.redecompose_cycle + 1
            lesson = evaluation.lesson.summary if evaluation.lesson else ""

            # Mark the step for re-decomposition (it will be replaced)
            await self._db.conn.execute(
                "UPDATE steps SET status = ?, error = ? WHERE id = ?",
                (StepStatus.CANCELLED.value, f"Re-decomposing: {lesson}", step_id),
            )

            await self._update_recovery_metadata(step_id, RecoveryMetadata(
                attempt=recovery.attempt,
                backtrack_cycle=recovery.backtrack_cycle,
                redecompose_cycle=new_cycle,
                last_workflow_status=WorkflowStatus.JOB_TOO_COMPLICATED_ERROR,
                last_lesson=lesson,
                last_routing_action=RoutingAction.REDECOMPOSE,
            ))

            # Store lineage for the task being replaced
            if task_id:
                await self._store_task_lineage(
                    run_id, task_id, new_cycle, "re_decomposition"
                )

            await self._emit_recovery_event(
                run_id, WorkflowStatus.JOB_TOO_COMPLICATED_ERROR,
                RoutingAction.REDECOMPOSE, lesson=lesson,
                redecompose_cycle=new_cycle, step_id=step_id, task_id=task_id,
            )
            await self._db.conn.commit()
            return RoutingAction.REDECOMPOSE

        # Exhausted: mark as failed
        now = datetime.now().isoformat()
        lesson = (
            f"Re-decomposition limit exhausted: "
            f"{evaluation.lesson.summary if evaluation.lesson else ''}"
        )

        await self._db.conn.execute(
            "UPDATE steps SET status = ?, finished_at = ?, error = ? WHERE id = ?",
            (StepStatus.FAILED.value, now, lesson, step_id),
        )
        if task_id:
            await self._db.conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (TaskStatus.FAILED.value, now, task_id),
            )

        await self._emit_recovery_event(
            run_id, WorkflowStatus.JOB_TOO_COMPLICATED_ERROR, RoutingAction.FAIL,
            lesson=lesson, redecompose_cycle=recovery.redecompose_cycle,
            step_id=step_id, task_id=task_id,
        )
        await self._db.conn.commit()
        return RoutingAction.FAIL

    async def _reset_steps_for_backtrack(
        self,
        run_id: str,
        current_step_id: str,
        upstream_step_ids: list[str],
        lesson: str,
    ) -> None:
        """Reset upstream and current steps for backtracking."""
        steps_to_reset = [*upstream_step_ids, current_step_id]
        now = datetime.now().isoformat()

        for step_id in steps_to_reset:
            await self._db.conn.execute(
                "UPDATE steps SET status = ?, finished_at = ?, error = ? WHERE id = ?",
                (StepStatus.PENDING.value, None, f"Backtrack: {lesson}", step_id),
            )

        # Reset tasks for the backtracked steps
        for step_id in upstream_step_ids:
            cursor = await self._db.conn.execute(
                "SELECT task_id FROM steps WHERE id = ?", (step_id,)
            )
            row = await cursor.fetchone()
            if row and row["task_id"]:
                await self._db.conn.execute(
                    "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                    (TaskStatus.PENDING.value, now, row["task_id"]),
                )

    async def _update_recovery_metadata(
        self, step_id: str, metadata: RecoveryMetadata
    ) -> None:
        """Update recovery metadata on a step."""
        await self._db.conn.execute(
            "UPDATE steps SET recovery_metadata = ? WHERE id = ?",
            (metadata.model_dump_json(), step_id),
        )

    async def _store_task_lineage(
        self,
        run_id: str,
        original_task_id: str,
        cycle: int,
        reason: str,
    ) -> None:
        """Store lineage metadata for a replaced task."""
        lineage = TaskLineage(
            original_task_id=original_task_id,
            reason=reason,
            cycle=cycle,
        )
        await self._db.conn.execute(
            "UPDATE steps SET task_lineage = ? WHERE task_id = ? AND run_id = ?",
            (json.dumps([lineage.model_dump()]), original_task_id, run_id),
        )

    async def _emit_recovery_event(
        self,
        run_id: str,
        workflow_status: WorkflowStatus,
        action: RoutingAction,
        *,
        lesson: str = "",
        attempt: int = 0,
        step_id: str = "",
        task_id: str = "",
        affected_step_ids: list[str] | None = None,
        backtrack_cycle: int = 0,
        redecompose_cycle: int = 0,
    ) -> None:
        """Emit a lifecycle event for a recovery decision."""
        event = RecoveryEvent(
            workflow_status=workflow_status,
            action=action,
            lesson=lesson,
            attempt=attempt,
            step_id=step_id,
            task_id=task_id,
            affected_step_ids=affected_step_ids or [],
            backtrack_cycle=backtrack_cycle,
            redecompose_cycle=redecompose_cycle,
        )
        await self._event_store.append(
            run_id=run_id,
            event_type=EventType.PROGRESS.value,
            payload={
                "recovery_decision": True,
                **event.model_dump(),
            },
            step_id=step_id or None,
        )

    def get_recovery_metadata(self, step: dict[str, Any]) -> RecoveryMetadata:
        """Extract recovery metadata from a step record."""
        raw = step.get("recovery_metadata", "{}")
        if isinstance(raw, str):
            try:
                data = json.loads(raw)
                return RecoveryMetadata(**data)
            except (json.JSONDecodeError, TypeError):
                return RecoveryMetadata()
        return RecoveryMetadata()
