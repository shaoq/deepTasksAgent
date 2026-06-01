"""Bridge from MCP server configurations to LangChain tool definitions.

Converts MCP server/tool capabilities into LangChain-compatible tool
definitions or marks them as unsupported before invocation.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)


def convert_mcp_server_to_langchain(
    server_config: dict[str, Any],
    discovered_tools: list[dict[str, Any]] | None = None,
) -> list[BaseTool]:
    """Convert MCP server capabilities into LangChain tool definitions.

    When no discovered tools are provided, creates a placeholder tool
    that describes the MCP server but marks invocation as unsupported.

    Args:
        server_config: MCP server configuration dict.
        discovered_tools: Optional list of discovered tool capability dicts.

    Returns:
        List of LangChain tools from the MCP server.
    """
    try:
        from langchain_core.tools import tool as lc_tool
    except ImportError:
        logger.warning("langchain-core is required for MCP bridge")
        return []

    server_name = server_config.get("name", "mcp_server")
    tools: list[BaseTool] = []

    if not discovered_tools:
        placeholder = _create_placeholder_tool(server_name, server_config, lc_tool)
        if placeholder:
            tools.append(placeholder)
        return tools

    for tool_info in discovered_tools:
        converted = _convert_mcp_tool(server_name, tool_info, lc_tool)
        if converted is not None:
            tools.append(converted)

    return tools


def _create_placeholder_tool(
    server_name: str,
    server_config: dict[str, Any],
    lc_tool: Any,
) -> BaseTool | None:
    """Create a placeholder tool for an MCP server with no discovered tools."""
    safe_name = f"mcp_{server_name.replace('-', '_').replace(' ', '_')}"
    description = (
        f"MCP server '{server_name}' — tool discovery not yet performed. "
        f"Capabilities: {', '.join(server_config.get('capabilities', ['unknown']))}"
    )

    @lc_tool(safe_name)
    def placeholder_tool(query: str) -> str:
        """MCP server placeholder — invoke MCP tools through the MCP runtime."""
        return (
            f"MCP tool invocation for '{server_name}' is not yet supported. "
            "Use the MCP runtime directly or configure tool discovery first."
        )

    placeholder_tool.name = safe_name
    placeholder_tool.description = description
    return placeholder_tool


def _convert_mcp_tool(
    server_name: str,
    tool_info: dict[str, Any],
    lc_tool: Any,
) -> BaseTool | None:
    """Convert a single MCP tool capability into a LangChain tool."""
    tool_name = tool_info.get("name")
    if not tool_name:
        logger.warning("MCP tool from '%s' has no name; skipping", server_name)
        return None

    safe_name = f"mcp_{server_name.replace('-', '_')}_{tool_name.replace('-', '_')}"
    description = tool_info.get("description", f"MCP tool '{tool_name}' from '{server_name}'")

    @lc_tool(safe_name)
    def mcp_tool(query: str) -> str:
        """Dynamic MCP tool stub."""
        logger.warning(
            "MCP tool '%s' from server '%s' invoked but runtime not yet supported",
            tool_name, server_name,
        )
        raise NotImplementedError(
            f"MCP tool '{tool_name}' from server '{server_name}' "
            "requires MCP runtime invocation which is not yet supported."
        )

    mcp_tool.name = safe_name
    mcp_tool.description = description
    return mcp_tool
