"""Focused executor adapter implementations."""

from deeptasks.core.execution_adapters.base import ExecutorAdapter
from deeptasks.core.execution_adapters.llm import LLMExecutorAdapter
from deeptasks.core.execution_adapters.mcp import McpExecutorAdapter
from deeptasks.core.execution_adapters.tool import LocalToolExecutorAdapter

__all__ = [
    "ExecutorAdapter",
    "LLMExecutorAdapter",
    "LocalToolExecutorAdapter",
    "McpExecutorAdapter",
]
