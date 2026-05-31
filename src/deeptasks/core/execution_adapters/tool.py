"""Local tool executor adapter."""

from typing import Any

from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy


class LocalToolExecutorAdapter:
    """Placeholder adapter for local tool execution."""

    def __init__(self, tool_name: str, command: str | None = None) -> None:
        self._tool_name = tool_name
        self._command = command

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Return unsupported execution until command invocation is implemented."""
        return ExecutorResult(
            executor_name=self._tool_name,
            success=False,
            error="Local tool execution not yet implemented",
            metadata={"command": self._command},
        )
