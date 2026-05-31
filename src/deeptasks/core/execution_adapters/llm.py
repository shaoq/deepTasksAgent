"""LLM executor adapter."""

from typing import Any

from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy


class LLMExecutorAdapter:
    """Executor adapter that uses the ModelProviderFactory for LLM calls."""

    def __init__(self, factory: Any, provider_id: str | None = None) -> None:
        self._factory = factory
        self._provider_id = provider_id

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Execute an LLM call through the model provider factory."""
        from datetime import datetime

        started = datetime.now()
        try:
            if self._provider_id:
                model = await self._factory.get_model(self._provider_id)
            else:
                from deeptasks.schemas.provider import ProviderRole

                model = await self._factory.get_default_model(ProviderRole.EXECUTION)

            messages = input_data.get("messages", [])
            if isinstance(messages, list) and messages and isinstance(messages[0], dict):
                from deeptasks.integrations.providers import ChatMessage

                messages = [ChatMessage(**m) for m in messages]

            response = await model.chat(messages=messages)
            return ExecutorResult(
                executor_name="llm-default",
                success=True,
                output=response.get("content", ""),
                metadata={"model": response.get("model", "unknown")},
                started_at=started,
                finished_at=datetime.now(),
            )
        except Exception as exc:
            return ExecutorResult(
                executor_name="llm-default",
                success=False,
                error=str(exc),
                started_at=started,
                finished_at=datetime.now(),
            )
