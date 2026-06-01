"""Deep Agents execution context builder.

Constructs self-contained execution contexts from task descriptions,
inputs, upstream outputs, artifacts, facts, acceptance criteria,
and prior evaluator lessons for Deep Agents invocation.
"""

from __future__ import annotations

import json
from typing import Any


def build_execution_context(
    task_description: str,
    *,
    inputs: dict[str, Any] | None = None,
    upstream_outputs: list[dict[str, Any]] | None = None,
    upstream_artifacts: list[dict[str, Any]] | None = None,
    upstream_facts: list[dict[str, Any]] | None = None,
    acceptance_criteria: list[dict[str, Any]] | None = None,
    prior_lessons: list[str] | None = None,
    available_tools: list[str] | None = None,
    available_skills: list[str] | None = None,
    expected_outputs: list[str] | None = None,
) -> dict[str, Any]:
    """Build a self-contained execution context for a Deep Agents step.

    Args:
        task_description: The task to execute.
        inputs: Task-specific inputs.
        upstream_outputs: Outputs from completed predecessor steps.
        upstream_artifacts: Artifacts from predecessor steps.
        upstream_facts: Facts from predecessor steps.
        acceptance_criteria: Criteria for task completion.
        prior_lessons: Evaluator lessons from prior attempts.
        available_tools: Names of available tools.
        available_skills: Names of available skills.
        expected_outputs: Expected output descriptions.

    Returns:
        A dict with the full execution context.
    """
    context: dict[str, Any] = {
        "task_description": task_description,
        "inputs": inputs or {},
    }

    if upstream_outputs:
        context["upstream_outputs"] = upstream_outputs
    if upstream_artifacts:
        context["upstream_artifacts"] = upstream_artifacts
    if upstream_facts:
        context["upstream_facts"] = upstream_facts
    if acceptance_criteria:
        context["acceptance_criteria"] = acceptance_criteria
    if prior_lessons:
        context["prior_lessons"] = prior_lessons
    if available_tools:
        context["available_tools"] = available_tools
    if available_skills:
        context["available_skills"] = available_skills
    if expected_outputs:
        context["expected_outputs"] = expected_outputs

    return context


def format_context_as_prompt(
    context: dict[str, Any],
    *,
    max_chars: int = 50_000,
) -> str:
    """Format an execution context into a structured prompt string.

    Args:
        context: The execution context dict.
        max_chars: Maximum character length for the output prompt.

    Returns:
        A formatted string suitable for inclusion in a model prompt.
    """
    parts: list[str] = []

    parts.append(f"## Task\n{context.get('task_description', 'No description')}")

    inputs = context.get("inputs", {})
    if inputs:
        parts.append(f"## Inputs\n{_json_block(inputs)}")

    upstream = context.get("upstream_outputs", [])
    if upstream:
        parts.append(f"## Upstream Outputs\n{_json_block(upstream)}")

    artifacts = context.get("upstream_artifacts", [])
    if artifacts:
        parts.append(f"## Upstream Artifacts\n{_json_block(artifacts)}")

    facts = context.get("upstream_facts", [])
    if facts:
        parts.append(f"## Upstream Facts\n{_json_block(facts)}")

    criteria = context.get("acceptance_criteria", [])
    if criteria:
        parts.append(f"## Acceptance Criteria\n{_json_block(criteria)}")

    expected = context.get("expected_outputs", [])
    if expected:
        parts.append(f"## Expected Outputs\n{_json_block(expected)}")

    lessons = context.get("prior_lessons", [])
    if lessons:
        parts.append(
            "## Prior Lessons (from failed attempts)\n"
            + "\n".join(f"- {lesson.replace(chr(10), ' ')}" for lesson in lessons)
        )

    tools = context.get("available_tools", [])
    if tools:
        parts.append(f"## Available Tools\n{', '.join(tools)}")

    skills = context.get("available_skills", [])
    if skills:
        parts.append(f"## Available Skills\n{', '.join(skills)}")

    text = "\n\n".join(parts)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n\n[TRUNCATED]"
    return text


def _json_block(data: Any) -> str:
    """Format data as a JSON string block."""
    try:
        return json.dumps(data, indent=2, default=str, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(data)
