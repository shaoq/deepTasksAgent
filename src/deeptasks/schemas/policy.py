"""Shared execution policy schemas.

Models the local execution policy for a single-user environment, covering
shell access, filesystem read/write, network access, external writes,
approval requirements, timeouts, step limits, and budget limits.
"""

from enum import StrEnum

from pydantic import BaseModel, Field


class ApprovalLevel(StrEnum):
    """Approval requirement levels for operations."""

    NEVER = "never"
    ALWAYS = "always"
    RISKY = "risky"  # Requires approval only for risky/destructive operations


class ShellPolicy(BaseModel):
    """Policy controlling shell command execution."""

    allowed: bool = Field(default=True, description="Whether shell commands are permitted")
    approval: ApprovalLevel = Field(
        default=ApprovalLevel.RISKY, description="Approval requirement for shell commands"
    )
    blocked_commands: list[str] = Field(
        default_factory=lambda: ["rm -rf /", "mkfs"], description="Commands that are always blocked"
    )


class FilesystemPolicy(BaseModel):
    """Policy controlling filesystem access."""

    read_allowed: bool = Field(default=True, description="Whether filesystem reads are permitted")
    write_allowed: bool = Field(default=True, description="Whether filesystem writes are permitted")
    write_approval: ApprovalLevel = Field(
        default=ApprovalLevel.RISKY, description="Approval requirement for writes"
    )
    blocked_paths: list[str] = Field(
        default_factory=list, description="Paths that cannot be accessed"
    )


class NetworkPolicy(BaseModel):
    """Policy controlling network access."""

    allowed: bool = Field(default=True, description="Whether network access is permitted")
    external_write_approval: ApprovalLevel = Field(
        default=ApprovalLevel.ALWAYS, description="Approval for external write operations"
    )


class ResourceLimits(BaseModel):
    """Resource consumption limits."""

    timeout_seconds: int = Field(
        default=300, description="Maximum execution time per step in seconds"
    )
    max_steps: int = Field(default=50, description="Maximum number of steps per task run")
    max_budget_usd: float = Field(default=1.0, description="Maximum budget in USD per task run")


class ExecutionPolicy(BaseModel):
    """Complete local execution policy for a single-user environment."""

    shell: ShellPolicy = Field(default_factory=ShellPolicy)
    filesystem: FilesystemPolicy = Field(default_factory=FilesystemPolicy)
    network: NetworkPolicy = Field(default_factory=NetworkPolicy)
    limits: ResourceLimits = Field(default_factory=ResourceLimits)

    def requires_approval(self, operation_type: str) -> bool:
        """Check whether a given operation type requires user approval.

        Args:
            operation_type: One of 'shell', 'fs_read', 'fs_write',
                'network', 'external_write'.

        Returns:
            True if the operation requires approval before execution.
        """
        approval_map = {
            "shell": self.shell.approval,
            "fs_write": self.filesystem.write_approval,
            "network": self.network.allowed,
            "external_write": self.network.external_write_approval,
        }
        level = approval_map.get(operation_type)
        if level is None:
            return False
        return level == ApprovalLevel.ALWAYS
