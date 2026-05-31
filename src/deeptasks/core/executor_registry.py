"""Executor registry service with capability-based lookup.

Maintains a catalog of registered executors and supports lookup by
executor type, capability tags, and policy-aware availability checks.
"""

from deeptasks.schemas.executor import (
    ExecutorAvailability,
    ExecutorMetadata,
    ExecutorType,
    Permission,
)
from deeptasks.schemas.policy import ApprovalLevel, ExecutionPolicy


class ExecutorRegistry:
    """In-memory registry of executor metadata with lookup and policy checks."""

    def __init__(self, policy: ExecutionPolicy | None = None) -> None:
        self._executors: dict[str, ExecutorMetadata] = {}
        self._policy = policy or ExecutionPolicy()

    def register(self, executor: ExecutorMetadata) -> None:
        """Register an executor by name. Overwrites any existing entry."""
        self._executors[executor.name] = executor

    def unregister(self, name: str) -> bool:
        """Remove an executor from the registry. Returns True if found."""
        return self._executors.pop(name, None) is not None

    def get(self, name: str) -> ExecutorMetadata | None:
        """Look up a single executor by name."""
        return self._executors.get(name)

    def list_all(self) -> list[ExecutorMetadata]:
        """Return all registered executors."""
        return list(self._executors.values())

    def list_by_type(self, executor_type: ExecutorType) -> list[ExecutorMetadata]:
        """Return enabled executors matching a given type."""
        return [
            e for e in self._executors.values() if e.executor_type == executor_type and e.enabled
        ]

    def list_by_capability(self, capability: str) -> list[ExecutorMetadata]:
        """Return enabled executors that declare a given capability tag."""
        return [e for e in self._executors.values() if capability in e.capabilities and e.enabled]

    def check_availability(self, name: str) -> ExecutorAvailability:
        """Check whether an executor is available for use under the current policy.

        Evaluates executor permissions against the execution policy and reports
        whether approval is required or whether execution is blocked entirely.
        """
        executor = self._executors.get(name)
        if executor is None:
            return ExecutorAvailability(
                name=name,
                available=False,
                blocked_reasons=["Executor not found"],
                metadata=ExecutorMetadata(
                    executor_type=ExecutorType.TOOL,
                    name=name,
                ),
            )

        if not executor.enabled:
            return ExecutorAvailability(
                name=name,
                available=False,
                blocked_reasons=["Executor is disabled"],
                metadata=executor,
            )

        if executor.execution_status == "unsupported":
            return ExecutorAvailability(
                name=name,
                available=False,
                blocked_reasons=["Executor is configured but unsupported for runtime execution"],
                metadata=executor,
            )

        requires_approval = False
        approval_reasons: list[str] = []
        blocked_reasons: list[str] = []

        for perm in executor.permissions:
            policy_result = self._evaluate_permission(perm)
            if policy_result == "blocked":
                blocked_reasons.append(f"Policy blocks permission: {perm.value}")
            elif policy_result == "approval":
                requires_approval = True
                approval_reasons.append(f"Policy requires approval for: {perm.value}")

        available = len(blocked_reasons) == 0
        return ExecutorAvailability(
            name=name,
            available=available,
            requires_approval=requires_approval,
            approval_reasons=approval_reasons,
            blocked_reasons=blocked_reasons,
            metadata=executor,
        )

    def _evaluate_permission(self, permission: Permission) -> str:
        """Evaluate a permission against the execution policy.

        Returns 'allowed', 'approval', or 'blocked'.
        """
        if permission == Permission.SHELL:
            if not self._policy.shell.allowed:
                return "blocked"
            if self._policy.shell.approval == ApprovalLevel.ALWAYS:
                return "approval"
            return "allowed"

        if permission == Permission.FS_READ:
            if not self._policy.filesystem.read_allowed:
                return "blocked"
            return "allowed"

        if permission == Permission.FS_WRITE:
            if not self._policy.filesystem.write_allowed:
                return "blocked"
            if self._policy.filesystem.write_approval == ApprovalLevel.ALWAYS:
                return "approval"
            return "allowed"

        if permission == Permission.NETWORK:
            if not self._policy.network.allowed:
                return "blocked"
            return "allowed"

        if permission == Permission.EXTERNAL_WRITE:
            if not self._policy.network.allowed:
                return "blocked"
            if self._policy.network.external_write_approval == ApprovalLevel.ALWAYS:
                return "approval"
            return "allowed"

        return "allowed"
