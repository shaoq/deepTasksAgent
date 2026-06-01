"""Bridge from DeepTasks tool configurations to LangChain tool definitions.

Converts registered DeepTasks tool configurations into LangChain tool
instances that can be used with Deep Agents.
"""

from __future__ import annotations

import json
import logging
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)


def convert_tool_config_to_langchain(tool_config: dict[str, Any]) -> BaseTool | None:
    """Convert a DeepTasks tool configuration into a LangChain tool.

    Creates a tool that wraps the configured command invocation.

    Args:
        tool_config: A tool configuration dict from ToolService.

    Returns:
        A langchain_core BaseTool instance, or None if conversion is unsupported.
    """
    try:
        from langchain_core.tools import tool as lc_tool
    except ImportError:
        logger.warning("langchain-core is required for tool bridge")
        return None

    name = tool_config.get("name", "unknown_tool")
    safe_name = name.replace("-", "_").replace(" ", "_")
    description = tool_config.get("description") or f"Tool: {name}"
    command = tool_config.get("command")
    if not command:
        logger.warning("Tool '%s' has no command; skipping", name)
        return None

    # Validate command is an absolute path
    if not os.path.isabs(command):
        logger.warning("Tool '%s' command '%s' is not an absolute path; skipping", name, command)
        return None

    capabilities = tool_config.get("capabilities", [])
    if capabilities:
        description += f" (capabilities: {', '.join(capabilities)})"

    args = tool_config.get("args", [])
    env = tool_config.get("env", {})

    @lc_tool(safe_name)
    def dynamic_tool(query: str) -> str:
        """Execute the configured tool command."""
        import subprocess

        cmd = [command, *(args if isinstance(args, list) else []), query]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
                env=_clean_env(env),
            )
            return result.stdout[:2000] if result.returncode == 0 else f"Error: command failed with exit code {result.returncode}"
        except subprocess.TimeoutExpired:
            return "Error: command timed out"
        except FileNotFoundError:
            return f"Error: command '{command}' not found"

    dynamic_tool.name = safe_name
    dynamic_tool.description = description
    return dynamic_tool


def convert_tool_configs(
    tool_configs: list[dict[str, Any]],
) -> list[BaseTool]:
    """Convert a list of tool configurations, skipping unsupported entries.

    Args:
        tool_configs: List of tool configuration dicts.

    Returns:
        List of successfully converted LangChain tools.
    """
    tools: list[BaseTool] = []
    for config in tool_configs:
        if not config.get("enabled", True):
            continue
        converted = convert_tool_config_to_langchain(config)
        if converted is not None:
            tools.append(converted)
    return tools


def _clean_env(extra_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return a safe subset of environment variables."""
    import os

    safe_keys = {"PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER"}
    blocked_overrides = {"PATH", "HOME", "USER", "LD_PRELOAD", "LD_LIBRARY_PATH", "PYTHONPATH", "DYLD_INSERT_LIBRARIES"}

    env = {k: v for k, v in os.environ.items() if k in safe_keys}
    if extra_env:
        for k, v in extra_env.items():
            if k.upper() not in blocked_overrides:
                env[k] = v
    return env
