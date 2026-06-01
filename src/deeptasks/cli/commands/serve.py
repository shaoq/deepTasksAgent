"""Handler for the ``serve`` command."""

from __future__ import annotations

import argparse

from deeptasks.api.app import serve
from deeptasks.cli.context import CommandContext


def handle_serve(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Start the FastAPI service.

    Delegates to the shared ``serve()`` function so that both the legacy bare
    ``deeptasks`` invocation and ``deeptasks serve`` use identical code.
    """
    host = getattr(args, "host", None)
    port = getattr(args, "port", None)
    try:
        serve(host=host, port=port)
    except KeyboardInterrupt:
        return 0
    return 0
