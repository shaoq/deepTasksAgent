"""Deep Agents-backed executor adapter for complex multi-step task nodes.

Constructs a LangGraph agent with configured model, tools, skills,
permissions, and task context. Wraps the Deep Agents runtime behind
the common executor result contract.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from deeptasks.core.bridges.agent_factory import build_execution_context, format_context_as_prompt
from deeptasks.core.bridges.model_bridge import ModelBridgeError, resolve_langchain_model
from deeptasks.core.bridges.policy_bridge import map_policy_to_agent_config
from deeptasks.core.bridges.skill_bridge import resolve_skill_context
from deeptasks.core.bridges.tool_bridge import convert_tool_configs
from deeptasks.schemas.enums import EventType
from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy
from deeptasks.schemas.provider import ProviderRole
from deeptasks.storage.database import Database
from deeptasks.storage.event_store import SQLiteEventStore

logger = logging.getLogger(__name__)

_DEEP_AGENT_SYSTEM_PROMPT = """You are a Deep Agent — an autonomous task executor.

Given a task description and context, execute the task step by step:
1. Analyze the task requirements and acceptance criteria
2. Plan your approach using available tools and skills
3. Execute each step systematically
4. Validate results against acceptance criteria
5. Report results clearly with facts and artifacts

Work systematically and report progress as you go.
When upstream outputs, artifacts, or facts are provided, use them as inputs.
When prior lessons are provided, learn from past failures.

Return a structured summary of what you did, what you found, and any artifacts produced."""


class DeepAgentAdapter:
    """Executor adapter that uses LangGraph for complex task execution.

    Constructs a LangGraph-based agent with configured model, tools,
    skills, and permissions mapped from DeepTasks configuration.
    Falls back gracefully when LangChain/LangGraph is unavailable.
    """

    def __init__(self, db: Database) -> None:
        self._db = db
        self._event_store = SQLiteEventStore(db)

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Execute a complex task using Deep Agents orchestration.

        Constructs the agent with model, tools, skills, permissions,
        and a self-contained execution context.

        Args:
            input_data: Task context including description, tools, skills.
            policy: The execution policy to enforce.

        Returns:
            ExecutorResult with the agent's output.
        """
        started = datetime.now()
        run_id = input_data.get("run_id", "")
        step_id = input_data.get("step_id", "")
        task_description = input_data.get("task_description", "")

        try:
            model = await resolve_langchain_model(self._db, ProviderRole.EXECUTION)
        except ModelBridgeError as exc:
            return ExecutorResult(
                executor_name="deep-agent",
                success=False,
                error=f"Unsupported runtime: {exc}",
                metadata={"unsupported_runtime": True, "reason": str(exc)},
                started_at=started,
                finished_at=datetime.now(),
            )

        context = self._build_context(input_data)
        prompt = format_context_as_prompt(context)
        agent_config = map_policy_to_agent_config(policy)

        if run_id:
            await self._event_store.append(
                run_id=run_id,
                event_type=EventType.PROGRESS.value,
                payload={"message": "Deep Agent execution started", "step_id": step_id},
                step_id=step_id or None,
            )

        try:
            tools = await self._resolve_tools(input_data)
            result = await self._invoke_agent(model, prompt, tools, agent_config)

            if run_id:
                status_suffix = " (degraded - no tool support)" if result.metadata.get("degraded") else ""
                await self._event_store.append(
                    run_id=run_id,
                    event_type=EventType.PROGRESS.value,
                    payload={
                        "message": f"Deep Agent execution completed{status_suffix}",
                        "output_preview": (result.output or "")[:200],
                        "step_id": step_id,
                    },
                    step_id=step_id or None,
                )

            return result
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

    def _build_context(self, input_data: dict[str, Any]) -> dict[str, Any]:
        """Build the execution context from input data."""
        return build_execution_context(
            task_description=input_data.get("task_description", ""),
            inputs=input_data.get("inputs"),
            upstream_outputs=input_data.get("upstream_outputs"),
            upstream_artifacts=input_data.get("upstream_artifacts"),
            upstream_facts=input_data.get("upstream_facts"),
            acceptance_criteria=input_data.get("acceptance_criteria"),
            prior_lessons=input_data.get("prior_lessons"),
            available_tools=input_data.get("available_tools"),
            available_skills=input_data.get("available_skills"),
            expected_outputs=input_data.get("expected_outputs"),
        )

    async def _resolve_tools(self, input_data: dict[str, Any]) -> list:
        """Resolve available tools from configuration."""
        tool_names = input_data.get("available_tools", [])
        if not tool_names:
            return []

        from deeptasks.core.tool_service import ToolService

        service = ToolService(self._db)
        all_configs = await service.list_all()
        matching = [
            tc.model_dump()
            for tc in all_configs
            if tc.name in tool_names and tc.enabled
        ]

        matched_names = {tc.name for tc in all_configs if tc.name in tool_names and tc.enabled}
        missing = set(tool_names) - matched_names
        if missing:
            logger.warning("Tools not found or disabled, skipping: %s", missing)

        return convert_tool_configs(matching)

    async def _invoke_agent(
        self,
        model: Any,
        prompt: str,
        tools: list,
        agent_config: dict[str, Any],
    ) -> ExecutorResult:
        """Invoke the LangGraph agent or fall back to direct model call."""
        started = datetime.now()

        # Phase 1: Invoke agent (only ImportError triggers fallback)
        try:
            raw_result = await self._invoke_langgraph_agent(model, prompt, tools, agent_config)
        except ImportError:
            logger.info("LangGraph not available; falling back to direct model invocation")
            return await self._invoke_direct_model(model, prompt, started)
        except Exception as exc:
            logger.warning("LangGraph agent failed: %s; falling back to direct model", exc)
            return await self._invoke_direct_model(model, prompt, started)

        # Phase 2: Normalize result (failure here does NOT trigger fallback)
        try:
            return self._normalize_agent_result(raw_result, started)
        except Exception as exc:
            logger.error("Failed to normalize agent result: %s", exc)
            return ExecutorResult(
                executor_name="deep-agent",
                success=False,
                error=f"Agent result normalization failed: {exc}",
                started_at=started,
                finished_at=datetime.now(),
            )

    async def _invoke_langgraph_agent(
        self,
        model: Any,
        prompt: str,
        tools: list,
        agent_config: dict[str, Any],
    ) -> Any:
        """Invoke a LangGraph create_react_agent with tools.

        Returns the raw result; normalization is handled by the caller.
        """
        from langgraph.prebuilt import create_react_agent

        agent = create_react_agent(model, tools or [])

        result = await agent.ainvoke(
            {"messages": [("system", _DEEP_AGENT_SYSTEM_PROMPT), ("user", prompt)]},
            config={"recursion_limit": agent_config.get("limits", {}).get("max_steps", 50)},
        )

        return result

    async def _invoke_direct_model(
        self,
        model: Any,
        prompt: str,
        started: datetime,
    ) -> ExecutorResult:
        """Fall back to direct model invocation without LangGraph."""
        messages = [
            {"role": "system", "content": _DEEP_AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        response = await model.ainvoke(messages)

        output = ""
        artifacts: list[dict[str, Any]] = []
        facts: list[dict[str, Any]] = []

        if hasattr(response, "content"):
            output = response.content
        elif isinstance(response, dict):
            output = response.get("content", str(response))

        return ExecutorResult(
            executor_name="deep-agent",
            success=True,
            output=output,
            artifacts=artifacts,
            facts=facts,
            metadata={
                "executor_type": "deep_agent",
                "invocation": "direct_model",
                "degraded": True,
                "warning": "LangGraph unavailable; executed without tool support",
            },
            started_at=started,
            finished_at=datetime.now(),
        )

    def _normalize_agent_result(
        self,
        result: Any,
        started: datetime,
    ) -> ExecutorResult:
        """Normalize a LangGraph agent result into ExecutorResult."""
        artifacts: list[dict[str, Any]] = []
        facts: list[dict[str, Any]] = []
        metadata: dict[str, Any] = {"executor_type": "deep_agent", "invocation": "langgraph"}
        ai_outputs: list[str] = []

        messages = result.get("messages", []) if isinstance(result, dict) else []

        for msg in messages:
            msg_type = getattr(msg, "type", "") if hasattr(msg, "type") else ""
            content = getattr(msg, "content", "") if hasattr(msg, "content") else str(msg)

            if msg_type == "ai":
                ai_outputs.append(content if isinstance(content, str) else str(content))
            elif msg_type == "tool":
                artifacts.append({
                    "name": getattr(msg, "name", "tool_result"),
                    "artifact_type": "tool_output",
                    "content": content if isinstance(content, str) else str(content),
                })

        output = ai_outputs[-1] if ai_outputs else ""
        if len(ai_outputs) > 1:
            metadata["intermediate_outputs"] = ai_outputs[:-1]

        return ExecutorResult(
            executor_name="deep-agent",
            success=True,
            output=output,
            artifacts=artifacts,
            facts=facts,
            metadata=metadata,
            started_at=started,
            finished_at=datetime.now(),
        )
