"""Handlers for approve, deny, retry, and cancel commands."""

from __future__ import annotations

import argparse

from deeptasks.cli.context import CommandContext, OutputMode
from deeptasks.cli.output import emit, emit_error
from deeptasks.core.task_flow_service import TaskFlowService


async def handle_approve(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Approve a pending plan or run."""
    svc = TaskFlowService(ctx.db)
    result = await svc.approve(args.id)

    if not result.get("ok"):
        emit_error(result.get("error", "Approval failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        print(f"Approved {result.get('type', 'item')} {result.get('id', 'N/A')}")
        print(f"  Status: {result.get('status', 'N/A')}")
        if result.get("next_action"):
            print(f"  Next: {result['next_action']}")

    return 0


async def handle_deny(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Deny a pending plan or run."""
    svc = TaskFlowService(ctx.db)
    result = await svc.deny(args.id, reason=args.reason)

    if not result.get("ok"):
        emit_error(result.get("error", "Denial failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        print(f"Denied {result.get('type', 'item')} {result.get('id', 'N/A')}")
        print(f"  Status: {result.get('status', 'N/A')}")

    return 0


async def handle_retry(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Retry a failed run."""
    svc = TaskFlowService(ctx.db)
    result = await svc.retry(args.run_id)

    if not result.get("ok"):
        emit_error(result.get("error", "Retry failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        print(f"Retrying run {result.get('run_id', 'N/A')}")
        print(f"  Status: {result.get('status', 'N/A')}")
        if result.get("next_action"):
            print(f"  Next: {result['next_action']}")

    return 0


async def handle_cancel(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Cancel a run."""
    svc = TaskFlowService(ctx.db)
    result = await svc.cancel(args.run_id)

    if not result.get("ok"):
        emit_error(result.get("error", "Cancel failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        print(f"Cancelled run {result.get('run_id', 'N/A')}")
        print(f"  Status: {result.get('status', 'N/A')}")

    return 0
