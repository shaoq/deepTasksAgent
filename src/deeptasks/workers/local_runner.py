"""Local in-process runner entrypoints."""

from deeptasks.core.orchestrator import OrchestrationService
from deeptasks.storage.database import Database


async def run_once(db: Database, run_id: str) -> dict | None:
    """Run one local orchestration scheduling pass."""
    orchestrator = OrchestrationService(db)
    return await orchestrator.start_run(run_id)
