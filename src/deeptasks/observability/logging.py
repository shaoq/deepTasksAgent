"""Idempotent application logging initializer."""

import logging
import logging.config
from typing import Literal

_initialized = False

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S"


def init_logging(
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO",
) -> None:
    """Configure root logger exactly once.

    Subsequent calls are no-ops (idempotent), so the initializer is safe to
    call from multiple import paths or during Uvicorn reload cycles.
    """
    global _initialized  # noqa: PLW0603
    if _initialized:
        return

    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT))

    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)

    _initialized = True


def reset_logging() -> None:
    """Reset the initialization flag (for testing only)."""
    global _initialized  # noqa: PLW0603
    _initialized = False
