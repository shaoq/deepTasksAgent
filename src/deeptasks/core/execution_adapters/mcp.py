"""MCP executor adapter."""

from typing import Any

from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import ExecutionPolicy


class McpExecutorAdapter:
    """Placeholder adapter for MCP server execution.

    MCP server startup is lazy. Protocol handling remains explicitly
    unsupported until an executable MCP runtime is introduced.
    """

    def __init__(self, server_name: str, command: str | None = None) -> None:
        self._server_name = server_name
        self._command = command
        self._started = False

    async def _ensure_started(self) -> None:
        """Lazy startup: would start the MCP server process here."""
        self._started = True

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Return unsupported execution after lazy startup bookkeeping."""
        await self._ensure_started()
        return ExecutorResult(
            executor_name=self._server_name,
            success=False,
            error="MCP execution not yet implemented",
            metadata={"command": self._command, "started": self._started},
        )
