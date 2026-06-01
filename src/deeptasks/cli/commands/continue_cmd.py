"""Handler for the ``continue`` command."""

from __future__ import annotations

import argparse

from deeptasks.cli.context import CommandContext, OutputMode
from deeptasks.cli.output import emit, emit_error
from deeptasks.core.task_flow_service import TaskFlowService


async def handle_continue(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Continue an existing run."""
    svc = TaskFlowService(ctx.db)
    result = await svc.continue_run(
        run_id=args.run_id,
        latest=args.latest,
    )

    if not result.get("ok"):
        emit_error(result.get("error", "Continue failed."))
        return 1

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, result)
    else:
        run_id = result.get("run_id", "N/A")
        print(f"Run {run_id} continued")
        print(f"  Previous status: {result.get('previous_status', 'N/A')}")
        print(f"  Current status: {result.get('current_status', 'N/A')}")

    return 0
