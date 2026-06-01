"""CLI entry point with argument parsing and command dispatch."""

from __future__ import annotations

import argparse
import asyncio
import sys

from deeptasks.cli.context import OutputMode, close_db, init_db, make_context
from deeptasks.observability.logging import init_logging


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="deeptasks",
        description="DeepTasks – local AI task orchestration",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=False,
        help="Output results as JSON instead of human-readable text",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Enable debug logging",
    )

    sub = parser.add_subparsers(dest="command", help="Available commands")

    # serve
    serve_p = sub.add_parser("serve", help="Start the local FastAPI service")
    serve_p.add_argument("--host", default=None, help="Bind host (default from config)")
    serve_p.add_argument("--port", type=int, default=None, help="Bind port (default from config)")

    # plan
    plan_p = sub.add_parser("plan", help="Create a plan from a goal")
    plan_p.add_argument("goal", help="Natural-language goal to plan")

    # do
    do_p = sub.add_parser("do", help="Plan and optionally execute a goal")
    do_p.add_argument("goal", help="Natural-language goal to execute")
    execute_group = do_p.add_mutually_exclusive_group()
    execute_group.add_argument("--execute", action="store_true", default=False, help="Execute after planning")
    execute_group.add_argument("--dry-run", action="store_true", default=False, help="Show plan without executing")

    # continue
    cont_p = sub.add_parser("continue", help="Continue an existing run")
    cont_p.add_argument("run_id", nargs="?", default=None, help="Run ID to continue")
    cont_p.add_argument("--latest", action="store_true", default=False, help="Continue the latest continuable run")

    # status
    status_p = sub.add_parser("status", help="View plans, runs, and pending actions")
    status_p.add_argument("id", nargs="?", default=None, help="Plan or run ID to inspect")
    status_p.add_argument("--plans", action="store_true", default=False, help="List recent plans")
    status_p.add_argument("--runs", action="store_true", default=False, help="List recent runs")
    status_p.add_argument("--actions", action="store_true", default=False, help="List pending actions")
    status_p.add_argument("--latest", action="store_true", default=False, help="Show the latest plan or run")

    # approve
    approve_p = sub.add_parser("approve", help="Approve a pending plan or run")
    approve_p.add_argument("id", help="Plan or run ID to approve")

    # deny
    deny_p = sub.add_parser("deny", help="Deny a pending plan or run")
    deny_p.add_argument("id", help="Plan or run ID to deny")
    deny_p.add_argument("--reason", default="", help="Reason for denial")

    # retry
    retry_p = sub.add_parser("retry", help="Retry a failed run")
    retry_p.add_argument("run_id", help="Run ID to retry")

    # cancel
    cancel_p = sub.add_parser("cancel", help="Cancel a run")
    cancel_p.add_argument("run_id", help="Run ID to cancel")

    # config
    config_p = sub.add_parser("config", help="Runtime configuration")
    config_sub = config_p.add_subparsers(dest="config_command", help="Config subcommands")
    config_sub.add_parser("check", help="Check runtime configuration")
    config_sub.add_parser("providers", help="List configured providers")

    return parser


async def _dispatch(args: argparse.Namespace) -> int:
    """Route parsed arguments to the appropriate command handler."""
    output_mode = OutputMode.JSON if args.json else OutputMode.HUMAN
    ctx = make_context(output_mode=output_mode)

    log_level = "DEBUG" if args.debug else "INFO"
    init_logging(level=log_level)  # type: ignore[arg-type]

    # Bare invocation or explicit "serve" -> start the FastAPI service (sync)
    if args.command is None or args.command == "serve":
        from deeptasks.cli.commands.serve import handle_serve

        return handle_serve(ctx, args)

    # All other commands need a database
    ctx = await init_db(ctx)
    try:
        if args.command == "plan":
            from deeptasks.cli.commands.plan import handle_plan

            return await handle_plan(ctx, args)
        if args.command == "do":
            from deeptasks.cli.commands.do_task import handle_do

            return await handle_do(ctx, args)
        if args.command == "continue":
            from deeptasks.cli.commands.continue_cmd import handle_continue

            return await handle_continue(ctx, args)
        if args.command == "status":
            from deeptasks.cli.commands.status import handle_status

            return await handle_status(ctx, args)
        if args.command == "approve":
            from deeptasks.cli.commands.intervene import handle_approve

            return await handle_approve(ctx, args)
        if args.command == "deny":
            from deeptasks.cli.commands.intervene import handle_deny

            return await handle_deny(ctx, args)
        if args.command == "retry":
            from deeptasks.cli.commands.intervene import handle_retry

            return await handle_retry(ctx, args)
        if args.command == "cancel":
            from deeptasks.cli.commands.intervene import handle_cancel

            return await handle_cancel(ctx, args)
        if args.command == "config":
            from deeptasks.cli.commands.config import handle_config

            return await handle_config(ctx, args)
    finally:
        await close_db(ctx)

    return 1


def main() -> None:
    """Synchronous entry point for the CLI."""
    parser = build_parser()
    args = parser.parse_args()
    try:
        exit_code = asyncio.run(_dispatch(args))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    sys.exit(exit_code)
