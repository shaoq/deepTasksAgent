"""Tests for executor registry lookup and policy-aware availability checks."""

from deeptasks.core.executor_registry import ExecutorRegistry
from deeptasks.schemas.executor import ExecutorMetadata, ExecutorType, Permission
from deeptasks.schemas.policy import (
    ApprovalLevel,
    ExecutionPolicy,
    FilesystemPolicy,
    NetworkPolicy,
    ShellPolicy,
)


def _make_executor(
    name: str = "test-exec",
    executor_type: ExecutorType = ExecutorType.TOOL,
    capabilities: list[str] | None = None,
    permissions: list[Permission] | None = None,
    enabled: bool = True,
    execution_status: str = "executable",
) -> ExecutorMetadata:
    return ExecutorMetadata(
        executor_type=executor_type,
        name=name,
        enabled=enabled,
        capabilities=capabilities or [],
        permissions=permissions or [],
        execution_status=execution_status,
    )


class TestRegistryRegister:
    """Tests for registering and unregistering executors."""

    def test_register_and_get(self):
        registry = ExecutorRegistry()
        executor = _make_executor("my-tool")
        registry.register(executor)
        assert registry.get("my-tool") is executor

    def test_register_overwrites(self):
        registry = ExecutorRegistry()
        first = _make_executor("tool-a", capabilities=["old"])
        second = _make_executor("tool-a", capabilities=["new"])
        registry.register(first)
        registry.register(second)
        result = registry.get("tool-a")
        assert result is second
        assert result.capabilities == ["new"]

    def test_unregister_existing(self):
        registry = ExecutorRegistry()
        registry.register(_make_executor("tool-a"))
        assert registry.unregister("tool-a") is True
        assert registry.get("tool-a") is None

    def test_unregister_missing(self):
        registry = ExecutorRegistry()
        assert registry.unregister("nonexistent") is False


class TestRegistryList:
    """Tests for listing and filtering executors."""

    def test_list_all_empty(self):
        registry = ExecutorRegistry()
        assert registry.list_all() == []

    def test_list_all_returns_all(self):
        registry = ExecutorRegistry()
        registry.register(_make_executor("a"))
        registry.register(_make_executor("b"))
        names = {e.name for e in registry.list_all()}
        assert names == {"a", "b"}

    def test_list_by_type_filters_enabled(self):
        registry = ExecutorRegistry()
        registry.register(_make_executor("tool-1", ExecutorType.TOOL))
        registry.register(_make_executor("mcp-1", ExecutorType.MCP))
        registry.register(_make_executor("tool-2", ExecutorType.TOOL, enabled=False))
        results = registry.list_by_type(ExecutorType.TOOL)
        assert len(results) == 1
        assert results[0].name == "tool-1"

    def test_list_by_capability(self):
        registry = ExecutorRegistry()
        registry.register(_make_executor("a", capabilities=["code-generation", "review"]))
        registry.register(_make_executor("b", capabilities=["review"]))
        registry.register(_make_executor("c", capabilities=["testing"]))
        results = registry.list_by_capability("review")
        names = {e.name for e in results}
        assert names == {"a", "b"}


class TestPolicyAvailability:
    """Tests for policy-aware executor availability checks."""

    def test_available_when_no_permissions(self):
        policy = ExecutionPolicy()
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("safe-tool", permissions=[]))
        avail = registry.check_availability("safe-tool")
        assert avail.available is True
        assert avail.requires_approval is False
        assert avail.blocked_reasons == []

    def test_not_found(self):
        registry = ExecutorRegistry()
        avail = registry.check_availability("missing")
        assert avail.available is False
        assert "Executor not found" in avail.blocked_reasons

    def test_disabled_executor(self):
        registry = ExecutorRegistry()
        registry.register(_make_executor("off", enabled=False))
        avail = registry.check_availability("off")
        assert avail.available is False
        assert "Executor is disabled" in avail.blocked_reasons

    def test_unsupported_executor_is_reported_unavailable(self):
        registry = ExecutorRegistry()
        registry.register(_make_executor("mcp-later", execution_status="unsupported"))
        avail = registry.check_availability("mcp-later")
        assert avail.available is False
        assert "unsupported" in avail.blocked_reasons[0]

    def test_shell_blocked_by_policy(self):
        policy = ExecutionPolicy(shell=ShellPolicy(allowed=False))
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("shell-tool", permissions=[Permission.SHELL]))
        avail = registry.check_availability("shell-tool")
        assert avail.available is False
        assert "shell" in avail.blocked_reasons[0].lower()

    def test_shell_requires_approval(self):
        policy = ExecutionPolicy(shell=ShellPolicy(approval=ApprovalLevel.ALWAYS))
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("shell-tool", permissions=[Permission.SHELL]))
        avail = registry.check_availability("shell-tool")
        assert avail.available is True
        assert avail.requires_approval is True

    def test_fs_write_blocked(self):
        policy = ExecutionPolicy(filesystem=FilesystemPolicy(write_allowed=False))
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("writer", permissions=[Permission.FS_WRITE]))
        avail = registry.check_availability("writer")
        assert avail.available is False

    def test_fs_write_requires_approval(self):
        policy = ExecutionPolicy(filesystem=FilesystemPolicy(write_approval=ApprovalLevel.ALWAYS))
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("writer", permissions=[Permission.FS_WRITE]))
        avail = registry.check_availability("writer")
        assert avail.available is True
        assert avail.requires_approval is True

    def test_network_blocked(self):
        policy = ExecutionPolicy(network=NetworkPolicy(allowed=False))
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("net-tool", permissions=[Permission.NETWORK]))
        avail = registry.check_availability("net-tool")
        assert avail.available is False

    def test_external_write_requires_approval(self):
        policy = ExecutionPolicy(
            network=NetworkPolicy(external_write_approval=ApprovalLevel.ALWAYS)
        )
        registry = ExecutorRegistry(policy=policy)
        registry.register(_make_executor("ext-tool", permissions=[Permission.EXTERNAL_WRITE]))
        avail = registry.check_availability("ext-tool")
        assert avail.available is True
        assert avail.requires_approval is True

    def test_mixed_permissions(self):
        policy = ExecutionPolicy(
            shell=ShellPolicy(allowed=True, approval=ApprovalLevel.ALWAYS),
            filesystem=FilesystemPolicy(write_allowed=False),
        )
        registry = ExecutorRegistry(policy=policy)
        registry.register(
            _make_executor(
                "mixed",
                permissions=[Permission.SHELL, Permission.FS_WRITE],
            )
        )
        avail = registry.check_availability("mixed")
        assert avail.available is False  # blocked due to fs_write
        assert avail.requires_approval is True  # shell needs approval
        assert len(avail.blocked_reasons) == 1
        assert len(avail.approval_reasons) == 1
