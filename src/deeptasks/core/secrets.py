"""Secret reference resolution.

Resolves ``${ENV_VAR}`` placeholders in configuration values to environment
variable contents at runtime.  Plaintext secrets are never persisted.
"""

import os
import re
from typing import Any

_ENV_REF_PATTERN = re.compile(r"\$\{([^}]+)\}")


class SecretResolutionError(Exception):
    """Raised when a referenced environment variable is not set."""


def resolve_secret(value: str) -> str:
    """Resolve a single secret reference.

    Args:
        value: A string that may contain ``${ENV_VAR}`` references.

    Returns:
        The resolved string with all references replaced.

    Raises:
        SecretResolutionError: If a referenced variable is not set.
    """
    errors: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        var_name = match.group(1)
        resolved = os.environ.get(var_name)
        if resolved is None:
            errors.append(var_name)
            return match.group(0)
        return resolved

    result = _ENV_REF_PATTERN.sub(_replace, value)

    if errors:
        missing = ", ".join(errors)
        raise SecretResolutionError(f"Secret reference(s) could not be resolved: {missing}")

    return result


def resolve_secrets_in_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Resolve secret references in all string values within a dict.

    Non-string values are passed through unchanged.
    """
    resolved: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, str):
            resolved[key] = resolve_secret(value)
        elif isinstance(value, dict):
            resolved[key] = resolve_secrets_in_dict(value)
        else:
            resolved[key] = value
    return resolved
