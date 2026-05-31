"""Executor adapters for LLM, local tool, and MCP backends.

Each adapter conforms to the executor metadata contract and can be
registered with the ExecutorRegistry. The LLM executor delegates model
creation to the ModelProviderFactory. Tool and MCP adapters provide
placeholder interfaces for future integration.
"""

from deeptasks.core.execution_adapters import (
    ExecutorAdapter,
    LLMExecutorAdapter,
    LocalToolExecutorAdapter,
    McpExecutorAdapter,
)
from deeptasks.schemas.executor import ExecutorMetadata, ExecutorType, Permission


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
        execution_status="executable",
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
        execution_status="configured",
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
        execution_status="unsupported",
    )


__all__ = [
    "ExecutorAdapter",
    "LLMExecutorAdapter",
    "LocalToolExecutorAdapter",
    "McpExecutorAdapter",
    "create_llm_executor_metadata",
    "create_tool_executor_metadata",
    "create_mcp_executor_metadata",
]
