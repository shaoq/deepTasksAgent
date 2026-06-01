"""Bridges between DeepTasks services and LangChain Deep Agents runtime."""

from deeptasks.core.bridges.agent_factory import build_execution_context, format_context_as_prompt

__all__ = ["build_execution_context", "format_context_as_prompt"]
