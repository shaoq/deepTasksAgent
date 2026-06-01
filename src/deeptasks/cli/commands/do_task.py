"""Handler for the ``do`` command."""

from __future__ import annotations

import argparse

from deeptasks.cli.context import CommandContext, OutputMode
from deeptasks.cli.output import emit, emit_error
from deeptasks.core.task_flow_service import TaskFlowService


async def handle_do(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Plan and optionally execute a goal."""
    svc = TaskFlowService(ctx.db)
    result = await svc.do_task(
        args.goal,
        execute=args.execute,
        dry_run=args.dry_run,
    )

    if not result.get("ok"):
        emit_error(result.get("error", "Task execution failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        _print_do_human(result)

    return 0


def _print_do_human(result: dict) -> None:
    """Print a human-readable do-task summary."""
    plan_id = result.get("plan_id", "")
    print(f"Plan: {plan_id}")
    print(f"  Title: {result.get('title', 'N/A')}")
    print(f"  Tasks: {result.get('task_count', 0)}")

    if result.get("dry_run"):
        print("\n  [DRY RUN] No run created.")

    stopped_at = result.get("stopped_at")
    if stopped_at == "planning":
        print("\nStopped at: planning (use --execute to proceed)")
    elif stopped_at == "approval":
        run_id = result.get("run_id", "")
        print(f"\nStopped at: approval boundary (run: {run_id})")

    run_id = result.get("run_id")
    if run_id:
        print(f"\nRun: {run_id}")
        print(f"  Status: {result.get('run_status', 'N/A')}")

    print("\nNext actions:")
    for action in result.get("next_actions", []):
        print(f"  {action}")
