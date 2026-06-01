"""Bridge from DeepTasks skills to Deep Agents-compatible definitions.

Resolves DeepTasks skills into prompt context for Deep Agents,
without depending on chat2graph.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from deeptasks.storage.database import Database

logger = logging.getLogger(__name__)


async def resolve_skill_context(
    skill_names: list[str],
    db: Database,
) -> dict[str, Any]:
    """Resolve skill definitions into prompt context for Deep Agents.

    Args:
        skill_names: List of skill names to resolve.
        db: Database for skill lookups.

    Returns:
        A dict with resolved skill instructions and metadata.
    """
    from deeptasks.core.skill_service import SkillService

    service = SkillService(db)
    resolved: list[dict[str, Any]] = []
    unsupported: list[str] = []

    for name in skill_names:
        try:
            context = await service.prepare_runtime_context(name)
        except Exception:
            logger.exception("Failed to resolve skill '%s'", name)
            unsupported.append(name)
            continue

        if not context.get("available"):
            unsupported.append(name)
            continue

        resolved.append({
            "name": name,
            "instructions": context.get("instructions", ""),
            "description": context.get("metadata", {}).get("description", ""),
            "allowed_tools": context.get("metadata", {}).get("allowed_tools", []),
            "requires_approval": context.get("metadata", {}).get("requires_approval", False),
        })

    instructions = _format_skill_instructions(resolved)

    return {
        "skills": resolved,
        "unsupported_skills": unsupported,
        "instructions_block": instructions,
    }


def _format_skill_instructions(skills: list[dict[str, Any]]) -> str:
    """Format resolved skills into a prompt block for Deep Agents."""
    if not skills:
        return "No skills available."

    parts: list[str] = []
    for skill in skills:
        section = f"### Skill: {skill['name']}\n{skill['description']}"
        if skill["instructions"]:
            section += f"\n\n{skill['instructions']}"
        if skill["allowed_tools"]:
            section += f"\n\nAllowed tools: {', '.join(skill['allowed_tools'])}"
        parts.append(section)

    return "\n\n---\n\n".join(parts)
