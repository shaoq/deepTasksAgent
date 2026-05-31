"""Executor adapters for LLM, local tool, and MCP backends.

Each adapter conforms to the executor metadata contract and can be
registered with the ExecutorRegistry. The LLM executor delegates model
creation to the ModelProviderFactory. Tool and MCP adapters provide
placeholder interfaces for future integration.
"""

from typing import Any, Protocol

from deeptasks.schemas.executor import ExecutorMetadata, ExecutorResult, ExecutorType, Permission
from deeptasks.schemas.policy import ExecutionPolicy


class ExecutorAdapter(Protocol):
    """Protocol for executor backend adapters."""

    async def execute(
        self, input_data: dict[str, Any], policy: ExecutionPolicy
    ) -> ExecutorResult: ...


def create_llm_executor_metadata(
    name: str = "llm-default",
    capabilities: list[str] | None = None,
    config_id: str | None = None,
) -> ExecutorMetadata:
    """Create metadata for an LLM executor backed by the model provider factory."""
    return ExecutorMetadata(
        executor_type=ExecutorType.LLM,
        name=name,
        enabled=True,
        capabilities=capabilities or ["chat", "completion"],
        permissions=[Permission.NETWORK],
        description="LLM executor backed by configured model providers",
        config_id=config_id,
        validation_status="unknown",
    )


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


def create_tool_executor_metadata(
    name: str,
    tool_type: str,
    capabilities: list[str] | None = None,
    permissions: list[Permission] | None = None,
    config_id: str | None = None,
) -> ExecutorMetadata:
    """Create metadata for a local tool executor."""
    return ExecutorMetadata(
        executor_type=ExecutorType.TOOL,
        name=name,
        enabled=True,
        capabilities=capabilities or [tool_type],
        permissions=permissions or [Permission.SHELL],
        description=f"Local tool executor: {tool_type}",
        config_id=config_id,
        validation_status="unknown",
    )


class LocalToolExecutorAdapter:
    """Placeholder adapter for local tool execution.

    Actual tool invocation will be implemented by the orchestration layer.
    """

    def __init__(self, tool_name: str, command: str | None = None) -> None:
        self._tool_name = tool_name
        self._command = command

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Placeholder: returns a not-implemented result."""
        return ExecutorResult(
            executor_name=self._tool_name,
            success=False,
            error="Local tool execution not yet implemented",
            metadata={"command": self._command},
        )


def create_mcp_executor_metadata(
    name: str,
    capabilities: list[str] | None = None,
    permissions: list[Permission] | None = None,
    config_id: str | None = None,
) -> ExecutorMetadata:
    """Create metadata for an MCP executor with lazy startup semantics."""
    return ExecutorMetadata(
        executor_type=ExecutorType.MCP,
        name=name,
        enabled=True,
        capabilities=capabilities or [],
        permissions=permissions or [Permission.NETWORK, Permission.EXTERNAL_WRITE],
        description="MCP executor with lazy server startup",
        config_id=config_id,
        validation_status="unknown",
    )


class McpExecutorAdapter:
    """Placeholder adapter for MCP server execution.

    MCP server startup is lazy — the server is not started until the
    first execution call. Actual MCP protocol handling will be
    implemented by the orchestration layer.
    """

    def __init__(self, server_name: str, command: str | None = None) -> None:
        self._server_name = server_name
        self._command = command
        self._started = False

    async def _ensure_started(self) -> None:
        """Lazy startup: would start the MCP server process here."""
        self._started = True

    async def execute(self, input_data: dict[str, Any], policy: ExecutionPolicy) -> ExecutorResult:
        """Placeholder: returns a not-implemented result after ensuring startup."""
        await self._ensure_started()
        return ExecutorResult(
            executor_name=self._server_name,
            success=False,
            error="MCP execution not yet implemented",
            metadata={"command": self._command, "started": self._started},
        )
