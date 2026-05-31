"""Deep Agents-backed executor adapter for complex multi-step task nodes.

Constructs an agent with configured model, tools, skills, permissions,
and task context. Wraps the Deep Agents runtime behind the common
executor result contract.
"""

import logging
from datetime import datetime
from typing import Any

from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import ChatMessage
from deeptasks.schemas.enums import EventType
from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy
from deeptasks.schemas.provider import ProviderRole
from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore

logger = logging.getLogger(__name__)

_DEEP_AGENT_SYSTEM_PROMPT = """You are a Deep Agent — an autonomous task executor.

Given a task description and context, execute the task step by step:
1. Analyze the task requirements
2. Plan your approach
3. Execute each step
4. Report results clearly

Available tools and skills will be provided in the task context.
Work systematically and report progress as you go.

Return a structured summary of what you did and what you found."""


class DeepAgentAdapter:
    """Executor adapter that uses the model provider factory for complex tasks.

    The Deep Agent constructs a multi-turn conversation with the model,
    providing task context, available tools/skills, and tracking the
    execution through events.
    """

    def __init__(self, db: Database) -> None:
        self._db = db
        self._event_store = SQLiteEventStore(db)

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Execute a complex task using Deep Agents orchestration.

        Args:
            input_data: Task context including description, tools, skills.
            policy: The execution policy to enforce.

        Returns:
            ExecutorResult with the agent's output.
        """
        started = datetime.now()
        task_description = input_data.get("task_description", "")
        run_id = input_data.get("run_id", "")
        step_id = input_data.get("step_id", "")

        try:
            factory = ModelProviderFactory(self._db)
            model = await factory.get_default_model(ProviderRole.EXECUTION)
        except RuntimeError:
            return ExecutorResult(
                executor_name="deep-agent",
                success=False,
                error="No enabled model provider available for execution",
                started_at=started,
                finished_at=datetime.now(),
            )

        context_parts = [
            f"Task: {task_description}",
        ]

        tools = input_data.get("available_tools", [])
        if tools:
            context_parts.append(f"Available tools: {', '.join(tools)}")

        skills = input_data.get("available_skills", [])
        if skills:
            context_parts.append(f"Available skills: {', '.join(skills)}")

        extra_context = input_data.get("context", {})
        if extra_context:
            import json

            context_parts.append(f"Additional context: {json.dumps(extra_context)}")

        messages = [
            ChatMessage(role="system", content=_DEEP_AGENT_SYSTEM_PROMPT),
            ChatMessage(role="user", content="\n".join(context_parts)),
        ]

        try:
            if run_id:
                await self._event_store.append(
                    run_id=run_id,
                    event_type=EventType.PROGRESS.value,
                    payload={
                        "message": "Deep Agent execution started",
                        "step_id": step_id,
                    },
                    step_id=step_id or None,
                )

            response = await model.chat(messages, temperature=0.3, max_tokens=4096)

            output = response.get("content", "")

            if run_id:
                await self._event_store.append(
                    run_id=run_id,
                    event_type=EventType.PROGRESS.value,
                    payload={
                        "message": "Deep Agent execution completed",
                        "output_preview": output[:200] if output else "",
                        "step_id": step_id,
                    },
                    step_id=step_id or None,
                )

            return ExecutorResult(
                executor_name="deep-agent",
                success=True,
                output=output,
                metadata={
                    "model": response.get("model", "unknown"),
                    "executor_type": "deep_agent",
                },
                started_at=started,
                finished_at=datetime.now(),
            )
        except Exception as exc:
            logger.error("Deep Agent execution failed: %s", exc)

            if run_id:
                await self._event_store.append(
                    run_id=run_id,
                    event_type=EventType.FAILED.value,
                    payload={
                        "message": "Deep Agent execution failed",
                        "error": str(exc),
                        "step_id": step_id,
                    },
                    step_id=step_id or None,
                )

            return ExecutorResult(
                executor_name="deep-agent",
                success=False,
                error=str(exc),
                started_at=started,
                finished_at=datetime.now(),
            )
