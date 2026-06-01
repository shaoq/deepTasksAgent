"""Handler for the ``plan`` command."""

from __future__ import annotations

import argparse

from deeptasks.cli.context import CommandContext, OutputMode
from deeptasks.cli.output import emit, emit_error
from deeptasks.core.task_flow_service import TaskFlowService


async def handle_plan(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Create a plan from a goal."""
    svc = TaskFlowService(ctx.db)
    result = await svc.plan_task(args.goal)

    if not result.get("ok"):
        emit_error(result.get("error", "Planning failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        _print_plan_human(result)

    return 0


def _print_plan_human(result: dict) -> None:
    """Print a human-readable plan summary."""
    print(f"Plan created: {result.get('plan_id', 'N/A')}")
    print(f"  Title: {result.get('title', 'N/A')}")
    print(f"  Status: {result.get('status', 'N/A')}")
    print(f"  Tasks: {result.get('task_count', 0)}")

    tasks = result.get("tasks", [])
    if tasks:
        print()
        print("Tasks:")
        for i, task in enumerate(tasks, 1):
            title = task.get("title", task.get("description", f"Task {i}"))
            status = task.get("status", "pending")
            deps = task.get("dependencies", [])
            dep_str = f" (depends: {', '.join(deps)})" if deps else ""
            print(f"  {i}. [{status}] {title}{dep_str}")

    risk = result.get("risk", {})
    if risk:
        print(f"\n  Risk: {risk}")

    print("\nNext actions:")
    for action in result.get("next_actions", []):
        print(f"  {action}")
