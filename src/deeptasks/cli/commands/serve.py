"""Handler for the ``serve`` command."""

from __future__ import annotations

import argparse

from deeptasks.api.app import serve
from deeptasks.cli.context import CommandContext


async def handle_serve(ctx: CommandContext, args: argparse.Namespace) -> int:
    """Start the FastAPI service.

    Delegates to the shared ``serve()`` function so that both the legacy bare
    ``deeptasks`` invocation and ``deeptasks serve`` use identical code.
    """
    serve(host=args.host, port=args.port)
    return 0
