"""Skill executor adapter."""

from typing import Any

from deeptasks.core.skill_service import SkillService
from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy
from deeptasks.storage.database import Database


class SkillExecutorAdapter:
    """Adapter that resolves registered skill instructions for execution context."""

    def __init__(self, db: Database, skill_name: str) -> None:
        self._db = db
        self._skill_name = skill_name

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Return normalized skill instructions or a clear missing-skill error."""
        skill_name = input_data.get("skill_name") or self._skill_name
        skill = await SkillService(self._db).get_skill_by_name(skill_name)
        if not skill or skill.get("load_error"):
            return ExecutorResult(
                executor_name=skill_name,
                success=False,
                error=f"Skill '{skill_name}' is not available",
                metadata={"executor_type": "skill", "skill_name": skill_name},
            )

        return ExecutorResult(
            executor_name=skill_name,
            success=True,
            output=skill.get("instructions", ""),
            metadata={
                "executor_type": "skill",
                "skill_name": skill_name,
                "skill_description": skill.get("description", ""),
            },
        )


__all__ = ["SkillExecutorAdapter"]
