"""Application service layer for task-flow actions.

Composes existing core services into user-facing workflows so that CLI commands
and HTTP adapters can share the same behaviour without duplicating business logic.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from deeptasks.core.planning_service import DAGValidationError, PlanningService
from deeptasks.core.progress import ProgressCalculator
from deeptasks.core.run_service import RunCreationError, RunService, RunStateError
from deeptasks.schemas.enums import RunStatus
from deeptasks.schemas.planning import PlanGenerationRequest
from deeptasks.storage.database import Database
from deeptasks.workers.local_runner import run_once

logger = logging.getLogger(__name__)


# ---------- Read-model data classes ----------


@dataclass(frozen=True)
class PlanSummary:
    """Concise summary of a plan for status views."""

    id: str
    title: str
    status: str
    risk: dict
    task_count: int
    approved: bool
    created_at: str


@dataclass(frozen=True)
class RunSummary:
    """Concise summary of a run for status views."""

    id: str
    plan_id: str
    status: str
    started_at: str | None
    finished_at: str | None
    created_at: str


@dataclass(frozen=True)
class PendingAction:
    """A pending approval or intervention action."""

    id: str
    type: str  # "plan_approval", "run_approval", "run_retry", "run_blocked"
    target_id: str
    reason: str
    recommended_command: str


# ---------- Service ----------


class TaskFlowService:
    """Application-level service composing task-flow user actions."""

    def __init__(self, db: Database) -> None:
        self._db = db

    # -- 2.2 plan_task --

    async def plan_task(self, goal: str) -> dict[str, Any]:
        """Analyze a goal, generate a plan, persist it, return a summary."""
        planning_svc = PlanningService(self._db)

        request = PlanGenerationRequest(user_input=goal)
        try:
            plan = await planning_svc.generate_plan(request)
        except RuntimeError as exc:
            return {"ok": False, "error": f"Model error: {exc}"}
        except DAGValidationError as exc:
            return {"ok": False, "error": f"Plan validation error: {exc}"}

        persisted = await planning_svc.persist_plan(plan, original_input=goal)
        plan_data = await planning_svc.get_plan(persisted["plan_id"])

        if not plan_data:
            return {"ok": False, "error": "Failed to retrieve persisted plan"}

        tasks = plan_data.get("tasks", [])
        return {
            "ok": True,
            "plan_id": persisted["plan_id"],
            "title": persisted.get("title", ""),
            "status": plan_data.get("status", "draft"),
            "risk": plan_data.get("risk", {}),
            "task_count": len(tasks),
            "approved": plan_data.get("approved", False),
            "tasks": tasks,
            "next_actions": ["deeptasks approve <plan-id>", "deeptasks do --execute <goal>"],
            "created_at": plan_data.get("created_at", ""),
        }

    # -- 2.3 do_task --

    async def do_task(
        self,
        goal: str,
        *,
        execute: bool = False,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Plan and optionally execute a goal, stopping at approval boundaries."""
        if dry_run:
            return await self._dry_run(goal)

        plan_result = await self.plan_task(goal)
        if not plan_result.get("ok"):
            return plan_result

        if not execute:
            plan_result["next_actions"] = [
                "deeptasks approve <plan-id>",
                "deeptasks do --execute <goal>",
            ]
            plan_result["stopped_at"] = "planning"
            return plan_result

        # Attempt to execute
        plan_id = plan_result["plan_id"]

        # Auto-approve plan if not yet approved
        planning_svc = PlanningService(self._db)
        plan_data = await planning_svc.get_plan(plan_id)
        if plan_data and not plan_data.get("approved"):
            await planning_svc.approve_plan(plan_id, approved=True)

        run_svc = RunService(self._db)
        try:
            run_result = await run_svc.create_run_from_plan(plan_id)
        except RunCreationError as exc:
            return {**plan_result, "ok": False, "error": str(exc)}

        run_id = run_result["run_id"]

        # Execute one local scheduling pass
        await run_once(self._db, run_id)

        updated_run = await run_svc.get_run(run_id)
        status = updated_run.get("status", "unknown") if updated_run else "unknown"

        result = {**plan_result, "run_id": run_id, "run_status": status}

        if status in (RunStatus.PAUSED, RunStatus.QUEUED):
            result["stopped_at"] = "approval"
            result["next_actions"] = [
                f"deeptasks approve {run_id}",
                f"deeptasks deny {run_id}",
            ]
        else:
            result["stopped_at"] = None
            result["next_actions"] = [
                f"deeptasks status {run_id}",
                f"deeptasks continue {run_id}",
            ]

        return result

    async def _dry_run(self, goal: str) -> dict[str, Any]:
        """Show what would happen without creating a run."""
        plan_result = await self.plan_task(goal)
        if plan_result.get("ok"):
            plan_result["dry_run"] = True
            plan_result["next_actions"] = [
                "deeptasks do --execute <goal>",
                "deeptasks approve <plan-id>",
            ]
        return plan_result

    # -- 2.4 continue_run --

    async def continue_run(self, run_id: str | None = None, *, latest: bool = False) -> dict[str, Any]:
        """Continue a specified or latest continuable run."""
        run_svc = RunService(self._db)

        if latest or run_id is None:
            run_id = await self._find_latest_continuable_run()
            if not run_id:
                return {
                    "ok": False,
                    "error": "No continuable run found.",
                    "hint": "Use 'deeptasks status --runs' to list runs.",
                }

        run_data = await run_svc.get_run(run_id)
        if not run_data:
            return {"ok": False, "error": f"Run '{run_id}' not found."}

        status = run_data.get("status", "")
        if status not in (
            RunStatus.QUEUED,
            RunStatus.RUNNING,
            RunStatus.PAUSED,
        ):
            return {
                "ok": False,
                "error": f"Run '{run_id}' has status '{status}' and cannot be continued.",
                "hint": f"Use 'deeptasks status {run_id}' for details.",
            }

        await run_once(self._db, run_id)

        updated = await run_svc.get_run(run_id)
        new_status = updated.get("status", "unknown") if updated else "unknown"

        return {
            "ok": True,
            "run_id": run_id,
            "previous_status": status,
            "current_status": new_status,
        }

    # -- 2.5 intervention methods --

    async def approve(self, target_id: str) -> dict[str, Any]:
        """Approve a pending plan or run."""
        # Try plan first
        planning_svc = PlanningService(self._db)
        plan = await planning_svc.get_plan(target_id)
        if plan:
            result = await planning_svc.approve_plan(target_id, approved=True)
            if result:
                return {
                    "ok": True,
                    "type": "plan",
                    "id": target_id,
                    "status": result.get("status", "approved"),
                    "next_action": "deeptasks do --execute <goal>",
                }

        # Try run
        run_svc = RunService(self._db)
        run_data = await run_svc.get_run(target_id)
        if run_data:
            result = await run_svc.approve_run(target_id)
            if result:
                return {
                    "ok": True,
                    "type": "run",
                    "id": target_id,
                    "status": result.get("status", ""),
                    "next_action": f"deeptasks continue {target_id}",
                }

        return {"ok": False, "error": f"Target '{target_id}' not found as plan or run."}

    async def deny(self, target_id: str, reason: str = "") -> dict[str, Any]:
        """Deny a pending plan or run."""
        # Try plan
        planning_svc = PlanningService(self._db)
        plan = await planning_svc.get_plan(target_id)
        if plan:
            result = await planning_svc.approve_plan(target_id, approved=False, notes=reason)
            if result:
                return {
                    "ok": True,
                    "type": "plan",
                    "id": target_id,
                    "status": result.get("status", "denied"),
                }

        # Try run
        run_svc = RunService(self._db)
        run_data = await run_svc.get_run(target_id)
        if run_data:
            result = await run_svc.deny_run(target_id, reason=reason)
            if result:
                return {
                    "ok": True,
                    "type": "run",
                    "id": target_id,
                    "status": result.get("status", ""),
                }

        return {"ok": False, "error": f"Target '{target_id}' not found as plan or run."}

    async def retry(self, run_id: str) -> dict[str, Any]:
        """Retry a failed run."""
        run_svc = RunService(self._db)
        try:
            result = await run_svc.retry_run(run_id)
        except RunStateError as exc:
            return {"ok": False, "error": str(exc)}

        if not result:
            return {"ok": False, "error": f"Run '{run_id}' not found."}

        return {
            "ok": True,
            "run_id": run_id,
            "status": result.get("status", ""),
            "next_action": f"deeptasks continue {run_id}",
        }

    async def cancel(self, run_id: str) -> dict[str, Any]:
        """Cancel a run."""
        run_svc = RunService(self._db)
        try:
            result = await run_svc.cancel_run(run_id)
        except RunStateError as exc:
            return {"ok": False, "error": str(exc)}

        if not result:
            return {"ok": False, "error": f"Run '{run_id}' not found."}

        return {
            "ok": True,
            "run_id": run_id,
            "status": result.get("status", ""),
        }

    # -- 2.6 status read models --

    async def get_recent_plans(self, limit: int = 10) -> list[PlanSummary]:
        """Return recent plans ordered by creation time."""
        cursor = await self._db.conn.execute(
            """SELECT p.*,
                    (SELECT COUNT(*) FROM tasks WHERE plan_id = p.id) AS task_count
               FROM plans p ORDER BY p.created_at DESC LIMIT ?""",
            (limit,),
        )
        rows = await cursor.fetchall()
        return [self._plan_row_to_summary(dict(row)) for row in rows]

    async def get_recent_runs(self, limit: int = 10) -> list[RunSummary]:
        """Return recent runs ordered by creation time."""
        cursor = await self._db.conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        rows = await cursor.fetchall()
        return [self._run_row_to_summary(dict(row)) for row in rows]

    async def get_pending_actions(self) -> list[PendingAction]:
        """Return all pending approval and intervention actions."""
        actions: list[PendingAction] = []

        # Unapproved plans
        cursor = await self._db.conn.execute(
            "SELECT id, title, created_at FROM plans WHERE approved = 0 ORDER BY created_at DESC"
        )
        for row in await cursor.fetchall():
            r = dict(row)
            actions.append(
                PendingAction(
                    id=r["id"],
                    type="plan_approval",
                    target_id=r["id"],
                    reason=r.get("title", "Plan awaiting approval"),
                    recommended_command=f"deeptasks approve {r['id']}",
                )
            )

        # Paused or queued runs
        cursor = await self._db.conn.execute(
            "SELECT id, plan_id, status FROM runs WHERE status IN ('paused', 'queued') ORDER BY created_at DESC"
        )
        for row in await cursor.fetchall():
            r = dict(row)
            status = r.get("status", "")
            if status == RunStatus.PAUSED:
                cmd = f"deeptasks approve {r['id']}"
                reason = "Run paused awaiting approval"
            else:
                cmd = f"deeptasks continue {r['id']}"
                reason = "Run queued, ready to continue"
            actions.append(
                PendingAction(
                    id=r["id"],
                    type="run_approval" if status == RunStatus.PAUSED else "run_blocked",
                    target_id=r["id"],
                    reason=reason,
                    recommended_command=cmd,
                )
            )

        # Failed runs (retryable)
        cursor = await self._db.conn.execute(
            "SELECT id, plan_id FROM runs WHERE status = 'failed' ORDER BY created_at DESC"
        )
        for row in await cursor.fetchall():
            r = dict(row)
            actions.append(
                PendingAction(
                    id=r["id"],
                    type="run_retry",
                    target_id=r["id"],
                    reason="Run failed, retry available",
                    recommended_command=f"deeptasks retry {r['id']}",
                )
            )

        return actions

    async def get_plan_detail(self, plan_id: str) -> dict[str, Any] | None:
        """Return detailed plan information including tasks and progress."""
        planning_svc = PlanningService(self._db)
        plan_data = await planning_svc.get_plan(plan_id)
        if not plan_data:
            return None

        progress_calc = ProgressCalculator(self._db)
        progress = await progress_calc.calculate_plan_progress(plan_id)

        return {**plan_data, "progress": progress}

    async def get_run_detail(self, run_id: str) -> dict[str, Any] | None:
        """Return detailed run information including steps, progress, and events."""
        run_svc = RunService(self._db)
        run_data = await run_svc.get_run(run_id)
        if not run_data:
            return None

        progress_calc = ProgressCalculator(self._db)
        progress = await progress_calc.calculate_run_progress(run_id)
        events = await progress_calc.get_run_events(run_id)

        return {**run_data, "progress": progress, "events": events}

    # -- helpers --

    def _plan_row_to_summary(self, row: dict) -> PlanSummary:
        return PlanSummary(
            id=row.get("id", ""),
            title=row.get("title", ""),
            status=row.get("status", ""),
            risk=row.get("risk", {}),
            task_count=row.get("task_count", 0),
            approved=row.get("approved", False),
            created_at=row.get("created_at", ""),
        )

    def _run_row_to_summary(self, row: dict) -> RunSummary:
        return RunSummary(
            id=row.get("id", ""),
            plan_id=row.get("plan_id", ""),
            status=row.get("status", ""),
            started_at=row.get("started_at"),
            finished_at=row.get("finished_at"),
            created_at=row.get("created_at", ""),
        )

    async def _find_latest_continuable_run(self) -> str | None:
        """Find the most recent continuable run."""
        cursor = await self._db.conn.execute(
            "SELECT id FROM runs WHERE status IN ('queued', 'running', 'paused') ORDER BY created_at DESC LIMIT 1"
        )
        row = await cursor.fetchone()
        return row["id"] if row else None
