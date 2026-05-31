"""Default local configuration for single-user execution."""

from pathlib import Path

import yaml

from deeptasks.schemas.policy import ExecutionPolicy

DEFAULT_CONFIG_FILENAME = "deeptasks.config.yaml"


def get_default_policy() -> ExecutionPolicy:
    """Return the default execution policy for local single-user mode."""
    return ExecutionPolicy()


def generate_default_config(path: Path | None = None) -> Path:
    """Write the default configuration file to disk.

    Args:
        path: Target file path. Defaults to ``./deeptasks.config.yaml``.

    Returns:
        The path where the config was written.
    """
    target = path or Path(DEFAULT_CONFIG_FILENAME)
    policy = get_default_policy()
    target.write_text(yaml.dump(policy.model_dump(), default_flow_style=False, sort_keys=False))
    return target
