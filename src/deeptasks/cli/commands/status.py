"""Handler for the ``status`` command."""

from __future__ import annotations

import argparse

from deeptasks.cli.context import CommandContext, OutputMode
from deeptasks.cli.output import emit, emit_error
from deeptasks.core.task_flow_service import PendingAction, PlanSummary, RunSummary, TaskFlowService


async def handle_status(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Display plans, runs, pending actions, or details for a specific ID."""
    svc = TaskFlowService(ctx.db)

    # Detailed view for a specific ID
    if args.id:
        return await _show_detail(ctx, svc, args.id)

    # Default: show summary if no filters specified
    show_plans = args.plans or not (args.runs or args.actions)
    show_runs = args.runs or not (args.plans or args.actions)
    show_actions = args.actions or not (args.plans or args.runs)

    data: dict = {}

    if show_plans:
        plans = await svc.get_recent_plans()
        data["plans"] = [_plan_summary_to_dict(p) for p in plans]

    if show_runs:
        runs = await svc.get_recent_runs()
        data["runs"] = [_run_summary_to_dict(r) for r in runs]

    if show_actions:
        actions = await svc.get_pending_actions()
        data["pending_actions"] = [_action_to_dict(a) for a in actions]

    if ctx.output_mode == OutputMode.JSON:
        emit(ctx, data)
    else:
        _print_status_human(data, show_plans, show_runs, show_actions)

    return 0


async def _show_detail(ctx: CommandContext, svc: TaskFlowService, target_id: str) -> int:
    """Try plan detail first, then run detail."""
    plan_detail = await svc.get_plan_detail(target_id)
    if plan_detail:
        if ctx.output_mode == OutputMode.JSON:
            emit(ctx, plan_detail)
        else:
            _print_plan_detail(plan_detail)
        return 0

    run_detail = await svc.get_run_detail(target_id)
    if run_detail:
        if ctx.output_mode == OutputMode.JSON:
            emit(ctx, run_detail)
        else:
            _print_run_detail(run_detail)
        return 0

    emit_error(f"ID '{target_id}' not found as plan or run.")
    return 1


def _plan_summary_to_dict(p: PlanSummary) -> dict:
    return {
        "id": p.id,
        "title": p.title,
        "status": p.status,
        "tasks": p.task_count,
        "approved": p.approved,
        "created_at": p.created_at,
    }


def _run_summary_to_dict(r: RunSummary) -> dict:
    return {
        "id": r.id,
        "plan_id": r.plan_id,
        "status": r.status,
        "started_at": r.started_at,
        "finished_at": r.finished_at,
        "created_at": r.created_at,
    }


def _action_to_dict(a: PendingAction) -> dict:
    return {
        "id": a.id,
        "type": a.type,
        "target_id": a.target_id,
        "reason": a.reason,
        "recommended_command": a.recommended_command,
    }


def _print_status_human(
    data: dict,
    show_plans: bool,
    show_runs: bool,
    show_actions: bool,
) -> None:
    """Print human-readable status overview."""
    if show_plans and data.get("plans"):
        print("Recent Plans:")
        headers = ["ID", "Title", "Status", "Tasks", "Approved"]
        rows = [
            [p["id"][:8], p["title"][:40], p["status"], str(p["tasks"]), str(p["approved"])]
            for p in data["plans"]
        ]
        _print_simple_table(headers, rows)
        print()

    if show_runs and data.get("runs"):
        print("Recent Runs:")
        headers = ["ID", "Plan", "Status", "Created"]
        rows = [
            [r["id"][:8], r["plan_id"][:8], r["status"], r["created_at"][:19]]
            for r in data["runs"]
        ]
        _print_simple_table(headers, rows)
        print()

    if show_actions and data.get("pending_actions"):
        print("Pending Actions:")
        for a in data["pending_actions"]:
            print(f"  [{a['type']}] {a['target_id'][:8]}  {a['reason']}")
            print(f"    -> {a['recommended_command']}")
        print()


def _print_plan_detail(plan: dict) -> None:
    """Print detailed plan information."""
    print(f"Plan: {plan.get('id', '')}")
    print(f"  Title: {plan.get('title', '')}")
    print(f"  Status: {plan.get('status', '')}")
    print(f"  Approved: {plan.get('approved', False)}")

    tasks = plan.get("tasks", [])
    if tasks:
        print(f"\n  Tasks ({len(tasks)}):")
        for i, task in enumerate(tasks, 1):
            title = task.get("title", task.get("description", f"Task {i}"))
            print(f"    {i}. {title}")

    progress = plan.get("progress", {})
    if progress:
        print(f"\n  Progress: {progress}")


def _print_run_detail(run: dict) -> None:
    """Print detailed run information."""
    print(f"Run: {run.get('id', '')}")
    print(f"  Plan: {run.get('plan_id', '')}")
    print(f"  Status: {run.get('status', '')}")

    steps = run.get("steps", [])
    if steps:
        print(f"\n  Steps ({len(steps)}):")
        for step in steps:
            desc = step.get("description", step.get("task_description", step["id"]))
            status = step.get("status", "")
            print(f"    [{status}] {desc}")

    progress = run.get("progress", {})
    if progress:
        pct = progress.get("progress_ratio", 0)
        print(f"\n  Progress: {pct:.0%}")

    events = run.get("events", [])
    if events:
        print(f"\n  Recent Events ({min(len(events), 5)}):")
        for event in events[:5]:
            print(f"    {event.get('event_type', '')}: {event.get('timestamp', '')}")


def _print_simple_table(headers: list[str], rows: list[list[str]]) -> None:
    """Print a simple aligned table."""
    if not rows:
        print("  No items found.")
        return
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(f"  {fmt.format(*headers)}")
    print(f"  {fmt.format(*['-' * w for w in widths])}")
    for row in rows:
        padded = row + [""] * (len(headers) - len(row))
        print(f"  {fmt.format(*padded[: len(headers)])}")
