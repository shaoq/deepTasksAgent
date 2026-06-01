"""Handler for the ``config`` command and sub-commands."""

from __future__ import annotations

import argparse

from deeptasks.cli.context import CommandContext, OutputMode
from deeptasks.cli.output import emit, emit_error
from deeptasks.core.mcp_service import McpServerService
from deeptasks.core.provider_service import ProviderService
from deeptasks.core.skill_service import SkillService
from deeptasks.core.tool_service import ToolService
from deeptasks.schemas.provider import ProviderRole


async def handle_config(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Route config sub-commands."""
    subcmd = args.config_command

    if subcmd == "check":
        return await _check_config(ctx)
    if subcmd == "providers":
        return await _list_providers(ctx)

    # No sub-command: show help
    emit_error("Usage: deeptasks config <check|providers>")
    return 1


async def _check_config(ctx: CommandContext) -> int:
    """Check database availability, provider defaults, API keys, and tools/MCP/skills."""
    results: dict = {}

    # Database
    results["database"] = await _check_database(ctx)

    # Providers
    results["providers"] = await _check_providers(ctx)

    # Tools
    results["tools"] = await _check_tools(ctx)

    # MCP servers
    results["mcp_servers"] = await _check_mcp(ctx)

    # Skills
    results["skills"] = await _check_skills(ctx)

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, results)
    else:
        _print_check_human(results)

    return 0


async def _check_database(ctx: CommandContext) -> dict:
    """Check database connectivity."""
    try:
        cursor = await ctx.db.conn.execute("SELECT 1")
        await cursor.fetchone()
        return {"available": True}
    except Exception as exc:
        return {"available": False, "error": str(exc)}


async def _check_providers(ctx: CommandContext) -> dict:
    """Check provider defaults and API key availability."""
    svc = ProviderService(ctx.db)
    providers = await svc.list_all()

    roles_checked: dict[str, dict] = {}
    for role in ProviderRole:
        default = await svc.get_default_for_role(role)
        has_default = default is not None
        key_available = False
        key_reason = ""
        if has_default and default:
            try:
                await svc.resolve_api_key(default.id)
                key_available = True
            except Exception as exc:
                key_reason = str(exc)
        roles_checked[role.value] = {
            "default_set": has_default,
            "default_provider": default.id if default else None,
            "api_key_available": key_available,
            "api_key_reason": key_reason,
        }

    return {
        "total_providers": len(providers),
        "roles": roles_checked,
    }


async def _check_tools(ctx: CommandContext) -> dict:
    """Check configured tools."""
    svc = ToolService(ctx.db)
    tools = await svc.list_all()
    return {"count": len(tools), "tools": [{"id": t.id, "name": t.name} for t in tools]}


async def _check_mcp(ctx: CommandContext) -> dict:
    """Check configured MCP servers."""
    svc = McpServerService(ctx.db)
    servers = await svc.list_all()
    return {"count": len(servers), "servers": [{"id": s.id, "name": s.name} for s in servers]}


async def _check_skills(ctx: CommandContext) -> dict:
    """Check configured skills."""
    svc = SkillService(ctx.db)
    skills = await svc.list_skills()
    return {"count": len(skills)}


async def _list_providers(ctx: CommandContext) -> int:
    """List configured providers."""
    svc = ProviderService(ctx.db)
    providers = await svc.list_all()

    data = [
        {
            "id": p.id,
            "name": p.name,
            "type": p.provider_type.value if hasattr(p.provider_type, "value") else str(p.provider_type),
            "api_key_set": getattr(p, "api_key_set", bool(getattr(p, "api_key_ref", None))),
        }
        for p in providers
    ]

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, data)
    else:
        if not data:
            print("No providers configured.")
            print("\nTip: Add a provider through the API or set environment variables.")
        else:
            for p in data:
                key_status = "key set" if p["api_key_set"] else "NO KEY"
                print(f"  {p['id'][:8]}  {p['name']}  ({p['type']})  [{key_status}]")

    return 0


def _print_check_human(results: dict) -> None:
    """Print human-readable config check."""
    db = results.get("database", {})
    print(f"Database: {'OK' if db.get('available') else 'UNAVAILABLE'}")

    providers = results.get("providers", {})
    print(f"\nProviders ({providers.get('total_providers', 0)} configured):")
    for role_name, info in providers.get("roles", {}).items():
        default = "set" if info.get("default_set") else "NOT SET"
        key = "OK" if info.get("api_key_available") else f"MISSING ({info.get('api_key_reason', '')})"
        print(f"  {role_name}: default {default}, api_key {key}")

    tools = results.get("tools", {})
    print(f"\nTools: {tools.get('count', 0)} configured")

    mcp = results.get("mcp_servers", {})
    print(f"MCP Servers: {mcp.get('count', 0)} configured")

    skills = results.get("skills", {})
    print(f"Skills: {skills.get('count', 0)} available")
