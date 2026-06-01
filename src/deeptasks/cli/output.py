"""CLI output formatting helpers for human-readable and JSON output."""

from __future__ import annotations

import json
import sys
from typing import Any

from deeptasks.cli.context import CommandContext, OutputMode


def emit(ctx: CommandContext, data: Any) -> None:
    """Emit output according to the context output mode."""
    if ctx.output_mode == OutputMode.JSON:
        _emit_json(data)
    else:
        _emit_human(data)


def _emit_json(data: Any) -> None:
    """Write structured data as JSON to stdout."""
    print(json.dumps(data, indent=2, default=str))


def _emit_human(data: Any) -> None:
    """Write human-readable text to stdout."""
    if isinstance(data, str):
        print(data)
    elif isinstance(data, dict):
        _print_dict(data)
    elif isinstance(data, list):
        for item in data:
            _print_dict(item) if isinstance(item, dict) else print(item)
    else:
        print(data)


def _print_dict(data: dict) -> None:
    """Print a flat dict as key: value lines."""
    for key, value in data.items():
        label = key.replace("_", " ").title()
        print(f"  {label}: {value}")


def emit_table(ctx: CommandContext, headers: list[str], rows: list[list[str]]) -> None:
    """Emit a formatted table (human) or list of dicts (JSON)."""
    if ctx.output_mode == OutputMode.JSON:
        _emit_json([dict(zip(headers, row, strict=False)) for row in rows])
    else:
        _print_table(headers, rows)


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    """Print a simple aligned table."""
    if not rows:
        print("No items found.")
        return
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*["-" * w for w in widths]))
    for row in rows:
        padded = row + [""] * (len(headers) - len(row))
        print(fmt.format(*padded[: len(headers)]))


def emit_error(message: str, *, exit_code: int = 1) -> None:
    """Print an error message to stderr and exit."""
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(exit_code)


def emit_warning(message: str) -> None:
    """Print a warning message to stderr."""
    print(f"Warning: {message}", file=sys.stderr)
