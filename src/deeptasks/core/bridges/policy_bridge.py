"""Bridge from DeepTasks ExecutionPolicy to Deep Agents permission controls.

Maps ExecutionPolicy and executor permissions into Deep Agents
filesystem, shell, network, and HITL configuration.
"""

from __future__ import annotations

from typing import Any

from deeptasks.schemas.policy import ApprovalLevel, ExecutionPolicy


def map_policy_to_agent_config(
    policy: ExecutionPolicy,
    executor_permissions: list[str] | None = None,
) -> dict[str, Any]:
    """Map DeepTasks execution policy into Deep Agents configuration.

    Args:
        policy: The execution policy to map.
        executor_permissions: Additional executor-specific permissions.

    Returns:
        A dict with Deep Agents-compatible permission and HITL configuration.
    """
    config: dict[str, Any] = {
        "filesystem": {
            "read_allowed": policy.filesystem.read_allowed,
            "write_allowed": policy.filesystem.write_allowed,
            "blocked_paths": list(policy.filesystem.blocked_paths),
            "write_requires_approval": (
                policy.filesystem.write_approval
                in (ApprovalLevel.ALWAYS, ApprovalLevel.RISKY)
            ),
        },
        "shell": {
            "allowed": policy.shell.allowed,
            "blocked_commands": list(policy.shell.blocked_commands),
            "requires_approval": (
                policy.shell.approval in (ApprovalLevel.ALWAYS, ApprovalLevel.RISKY)
            ),
        },
        "network": {
            "allowed": policy.network.allowed,
            "external_write_requires_approval": (
                policy.network.external_write_approval
                in (ApprovalLevel.ALWAYS, ApprovalLevel.RISKY)
            ),
        },
        "hitl": {
            "enabled": _should_enable_hitl(policy),
            "approval_gated_operations": _approval_gated_operations(policy),
        },
        "limits": {
            "timeout_seconds": policy.limits.timeout_seconds,
            "max_steps": policy.limits.max_steps,
            "max_budget_usd": policy.limits.max_budget_usd,
        },
    }

    if executor_permissions:
        config["executor_permissions"] = executor_permissions

    return config


def _should_enable_hitl(policy: ExecutionPolicy) -> bool:
    """Determine if human-in-the-loop should be enabled."""
    return (
        policy.shell.approval != ApprovalLevel.NEVER
        or policy.filesystem.write_approval != ApprovalLevel.NEVER
        or policy.network.external_write_approval != ApprovalLevel.NEVER
    )


def _approval_gated_operations(policy: ExecutionPolicy) -> list[str]:
    """Return a list of operation types that require approval."""
    operations: list[str] = []
    if policy.shell.approval in (ApprovalLevel.ALWAYS, ApprovalLevel.RISKY):
        operations.append("shell")
    if policy.filesystem.write_approval in (ApprovalLevel.ALWAYS, ApprovalLevel.RISKY):
        operations.append("fs_write")
    if policy.network.external_write_approval in (
        ApprovalLevel.ALWAYS,
        ApprovalLevel.RISKY,
    ):
        operations.append("external_write")
    return operations
