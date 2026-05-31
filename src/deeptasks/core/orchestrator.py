"""Local orchestration loop for plan-level runs."""

from deeptasks.core.run_service import RunService
from deeptasks.core.scheduler import DAGScheduler
from deeptasks.schemas.enums import RunStatus, StepStatus
from deeptasks.storage.database import Database


class OrchestrationService:
    """Coordinates run state and dependency-aware step scheduling."""

    def __init__(self, db: Database, max_parallelism: int = 4) -> None:
        self._db = db
        self._runs = RunService(db)
        self._scheduler = DAGScheduler(db, max_parallelism=max_parallelism)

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
