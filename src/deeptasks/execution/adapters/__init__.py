"""Executor adapter compatibility package."""

from deeptasks.execution.adapters.deep_agent import DeepAgentAdapter
from deeptasks.execution.adapters.llm import LLMExecutorAdapter
from deeptasks.execution.adapters.mcp import McpExecutorAdapter
from deeptasks.execution.adapters.skill import SkillExecutorAdapter
from deeptasks.execution.adapters.tool import LocalToolExecutorAdapter

__all__ = [
    "DeepAgentAdapter",
    "LLMExecutorAdapter",
    "LocalToolExecutorAdapter",
    "McpExecutorAdapter",
    "SkillExecutorAdapter",
]
