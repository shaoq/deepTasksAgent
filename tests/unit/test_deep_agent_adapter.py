"""Unit tests for Deep Agent adapter, policy mapping, and result normalization.

Covers Task 8.1: DeepAgentAdapter construction, unsupported runtime handling,
policy bridge mapping, and result normalization (_normalize_agent_result).
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from deeptasks.core.deep_agent_adapter import DeepAgentAdapter
from deeptasks.core.bridges.model_bridge import ModelBridgeError
from deeptasks.core.bridges.policy_bridge import (
    map_policy_to_agent_config,
    _should_enable_hitl,
    _approval_gated_operations,
)
from deeptasks.schemas.executor import ExecutorResult
from deeptasks.schemas.policy import (
    ApprovalLevel,
    ExecutionPolicy,
    FilesystemPolicy,
    NetworkPolicy,
    ShellPolicy,
)
from deeptasks.schemas.reasoning import WorkflowStatus, RoutingAction
from deeptasks.storage.database import Database


# ---------------------------------------------------------------------------
# DeepAgentAdapter construction
# ---------------------------------------------------------------------------


class TestDeepAgentAdapterConstruction:
    """Tests for DeepAgentAdapter __init__."""

    @pytest.mark.unit
    async def test_stores_database_reference(self) -> None:
        """Constructor should store the provided Database instance."""
        db = Database(":memory:")
        await db.initialize()
        try:
            adapter = DeepAgentAdapter(db)
            assert adapter._db is db
        finally:
            await db.close()

    @pytest.mark.unit
    async def test_creates_event_store(self) -> None:
        """Constructor should create an SQLiteEventStore from the database."""
        db = Database(":memory:")
        await db.initialize()
        try:
            adapter = DeepAgentAdapter(db)
            assert adapter._event_store is not None
        finally:
            await db.close()


# ---------------------------------------------------------------------------
# Unsupported runtime handling
# ---------------------------------------------------------------------------


class TestUnsupportedRuntime:
    """Tests for graceful fallback when no model provider is available."""

    @pytest.mark.unit
    async def test_returns_unsupported_runtime_when_model_bridge_fails(self) -> None:
        """Should return ExecutorResult with unsupported_runtime=True when model resolution fails."""
        db = Database(":memory:")
        await db.initialize()
        try:
            adapter = DeepAgentAdapter(db)
            policy = ExecutionPolicy()

            with patch(
                "deeptasks.core.deep_agent_adapter.resolve_langchain_model",
                side_effect=ModelBridgeError("No model provider configured"),
            ) as mock_resolve:
                result = await adapter.execute(
                    input_data={"task_description": "test task"},
                    policy=policy,
                )

            assert isinstance(result, ExecutorResult)
            assert result.success is False
            assert "Unsupported runtime" in result.error
            assert result.metadata.get("unsupported_runtime") is True
            assert result.executor_name == "deep-agent"
            assert result.started_at is not None
            assert result.finished_at is not None
        finally:
            await db.close()

    @pytest.mark.unit
    async def test_unsupported_runtime_includes_reason(self) -> None:
        """The error metadata should contain the original exception reason."""
        db = Database(":memory:")
        await db.initialize()
        try:
            adapter = DeepAgentAdapter(db)
            policy = ExecutionPolicy()

            with patch(
                "deeptasks.core.deep_agent_adapter.resolve_langchain_model",
                side_effect=ModelBridgeError("API key not found"),
            ):
                result = await adapter.execute(
                    input_data={"task_description": "do something"},
                    policy=policy,
                )

            assert result.metadata.get("reason") == "API key not found"
        finally:
            await db.close()

    @pytest.mark.unit
    async def test_unsupported_runtime_timestamps_populated(self) -> None:
        """Both started_at and finished_at should be set on unsupported runtime result."""
        db = Database(":memory:")
        await db.initialize()
        try:
            adapter = DeepAgentAdapter(db)
            policy = ExecutionPolicy()

            with patch(
                "deeptasks.core.deep_agent_adapter.resolve_langchain_model",
                side_effect=ModelBridgeError("no model"),
            ):
                result = await adapter.execute(
                    input_data={},
                    policy=policy,
                )

            assert result.started_at is not None
            assert result.finished_at is not None
            assert result.finished_at >= result.started_at
        finally:
            await db.close()


# ---------------------------------------------------------------------------
# Policy bridge: map_policy_to_agent_config
# ---------------------------------------------------------------------------


class TestPolicyBridgeMapping:
    """Tests for map_policy_to_agent_config and helper functions."""

    @pytest.mark.unit
    def test_maps_default_policy(self) -> None:
        """Default ExecutionPolicy should produce a complete agent config."""
        policy = ExecutionPolicy()
        config = map_policy_to_agent_config(policy)

        assert "filesystem" in config
        assert "shell" in config
        assert "network" in config
        assert "hitl" in config
        assert "limits" in config

    @pytest.mark.unit
    def test_filesystem_mapping(self) -> None:
        """Filesystem section should reflect policy filesystem settings."""
        policy = ExecutionPolicy(
            filesystem=FilesystemPolicy(
                read_allowed=False,
                write_allowed=False,
                write_approval=ApprovalLevel.ALWAYS,
                blocked_paths=["/etc/passwd", "/var/log"],
            )
        )
        config = map_policy_to_agent_config(policy)
        fs = config["filesystem"]

        assert fs["read_allowed"] is False
        assert fs["write_allowed"] is False
        assert fs["write_requires_approval"] is True
        assert "/etc/passwd" in fs["blocked_paths"]
        assert len(fs["blocked_paths"]) == 2

    @pytest.mark.unit
    def test_shell_mapping_allowed(self) -> None:
        """Shell section should map allowed, blocked_commands, and approval."""
        policy = ExecutionPolicy(
            shell=ShellPolicy(
                allowed=True,
                approval=ApprovalLevel.ALWAYS,
                blocked_commands=["rm -rf /", "mkfs", "dd"],
            )
        )
        config = map_policy_to_agent_config(policy)
        shell = config["shell"]

        assert shell["allowed"] is True
        assert shell["requires_approval"] is True
        assert "dd" in shell["blocked_commands"]

    @pytest.mark.unit
    def test_shell_mapping_blocked(self) -> None:
        """Shell should map allowed=False correctly."""
        policy = ExecutionPolicy(
            shell=ShellPolicy(allowed=False),
        )
        config = map_policy_to_agent_config(policy)
        assert config["shell"]["allowed"] is False

    @pytest.mark.unit
    def test_network_mapping(self) -> None:
        """Network section should reflect allowed and external_write_approval."""
        policy = ExecutionPolicy(
            network=NetworkPolicy(
                allowed=False,
                external_write_approval=ApprovalLevel.NEVER,
            )
        )
        config = map_policy_to_agent_config(policy)
        net = config["network"]

        assert net["allowed"] is False
        assert net["external_write_requires_approval"] is False

    @pytest.mark.unit
    def test_limits_mapping(self) -> None:
        """Limits section should mirror policy limits."""
        policy = ExecutionPolicy()
        config = map_policy_to_agent_config(policy)
        limits = config["limits"]

        assert limits["timeout_seconds"] == policy.limits.timeout_seconds
        assert limits["max_steps"] == policy.limits.max_steps
        assert limits["max_budget_usd"] == policy.limits.max_budget_usd

    @pytest.mark.unit
    def test_executor_permissions_included_when_provided(self) -> None:
        """executor_permissions should be included when passed as argument."""
        policy = ExecutionPolicy()
        perms = ["shell", "fs_write"]
        config = map_policy_to_agent_config(policy, executor_permissions=perms)

        assert config["executor_permissions"] == perms

    @pytest.mark.unit
    def test_executor_permissions_absent_when_omitted(self) -> None:
        """executor_permissions key should not appear when not provided."""
        policy = ExecutionPolicy()
        config = map_policy_to_agent_config(policy)

        assert "executor_permissions" not in config

    @pytest.mark.unit
    def test_hitl_enabled_when_any_approval_set(self) -> None:
        """HITL should be enabled when any approval level is not NEVER."""
        policy = ExecutionPolicy(
            shell=ShellPolicy(approval=ApprovalLevel.ALWAYS),
        )
        assert _should_enable_hitl(policy) is True

    @pytest.mark.unit
    def test_hitl_disabled_when_all_never(self) -> None:
        """HITL should be disabled when all approvals are NEVER."""
        policy = ExecutionPolicy(
            shell=ShellPolicy(approval=ApprovalLevel.NEVER),
            filesystem=FilesystemPolicy(write_approval=ApprovalLevel.NEVER),
            network=NetworkPolicy(external_write_approval=ApprovalLevel.NEVER),
        )
        assert _should_enable_hitl(policy) is False

    @pytest.mark.unit
    def test_approval_gated_operations_shell(self) -> None:
        """Shell should be in approval-gated operations when set to ALWAYS."""
        policy = ExecutionPolicy(
            shell=ShellPolicy(approval=ApprovalLevel.ALWAYS),
        )
        ops = _approval_gated_operations(policy)
        assert "shell" in ops

    @pytest.mark.unit
    def test_approval_gated_operations_filesystem(self) -> None:
        """fs_write should be in approval-gated operations when write_approval is ALWAYS."""
        policy = ExecutionPolicy(
            filesystem=FilesystemPolicy(write_approval=ApprovalLevel.ALWAYS),
        )
        ops = _approval_gated_operations(policy)
        assert "fs_write" in ops

    @pytest.mark.unit
    def test_approval_gated_operations_external_write(self) -> None:
        """external_write should be in approval-gated operations when set to ALWAYS."""
        policy = ExecutionPolicy(
            network=NetworkPolicy(external_write_approval=ApprovalLevel.ALWAYS),
        )
        ops = _approval_gated_operations(policy)
        assert "external_write" in ops

    @pytest.mark.unit
    def test_approval_gated_operations_empty_when_all_never(self) -> None:
        """No operations should be gated when all approvals are NEVER."""
        policy = ExecutionPolicy(
            shell=ShellPolicy(approval=ApprovalLevel.NEVER),
            filesystem=FilesystemPolicy(write_approval=ApprovalLevel.NEVER),
            network=NetworkPolicy(external_write_approval=ApprovalLevel.NEVER),
        )
        ops = _approval_gated_operations(policy)
        assert ops == []


# ---------------------------------------------------------------------------
# Result normalization: _normalize_agent_result
# ---------------------------------------------------------------------------


class TestNormalizeAgentResult:
    """Tests for _normalize_agent_result converting LangGraph output to ExecutorResult."""

    @pytest.mark.unit
    def test_empty_messages_produces_empty_output(self) -> None:
        """An empty messages list should produce an empty-string output."""
        adapter = _make_adapter()
        started = datetime.now()
        result = adapter._normalize_agent_result({"messages": []}, started)

        assert isinstance(result, ExecutorResult)
        assert result.output == ""
        assert result.artifacts == []
        assert result.facts == []
        assert result.success is True
        assert result.metadata["invocation"] == "langgraph"

    @pytest.mark.unit
    def test_ai_message_becomes_output(self) -> None:
        """AI messages should be extracted as the primary output text."""
        adapter = _make_adapter()
        started = datetime.now()

        ai_msg = MagicMock()
        ai_msg.type = "ai"
        ai_msg.content = "Task completed successfully."

        result = adapter._normalize_agent_result({"messages": [ai_msg]}, started)

        assert result.output == "Task completed successfully."
        assert result.artifacts == []

    @pytest.mark.unit
    def test_tool_message_becomes_artifact(self) -> None:
        """Tool messages should be collected as artifacts."""
        adapter = _make_adapter()
        started = datetime.now()

        tool_msg = MagicMock()
        tool_msg.type = "tool"
        tool_msg.name = "file_reader"
        tool_msg.content = "file contents here"

        result = adapter._normalize_agent_result({"messages": [tool_msg]}, started)

        assert result.output == ""
        assert len(result.artifacts) == 1
        assert result.artifacts[0]["name"] == "file_reader"
        assert result.artifacts[0]["artifact_type"] == "tool_output"
        assert result.artifacts[0]["content"] == "file contents here"

    @pytest.mark.unit
    def test_mixed_messages(self) -> None:
        """A mix of AI and tool messages should populate both output and artifacts."""
        adapter = _make_adapter()
        started = datetime.now()

        ai_msg = MagicMock()
        ai_msg.type = "ai"
        ai_msg.content = "Here is the analysis."

        tool_msg = MagicMock()
        tool_msg.type = "tool"
        tool_msg.name = "calculator"
        tool_msg.content = "42"

        result = adapter._normalize_agent_result(
            {"messages": [tool_msg, ai_msg]}, started
        )

        assert result.output == "Here is the analysis."
        assert len(result.artifacts) == 1
        assert result.artifacts[0]["name"] == "calculator"

    @pytest.mark.unit
    def test_non_dict_result_produces_empty(self) -> None:
        """A non-dict result should produce empty output gracefully."""
        adapter = _make_adapter()
        started = datetime.now()

        result = adapter._normalize_agent_result("not a dict", started)

        assert result.output == ""
        assert result.artifacts == []

    @pytest.mark.unit
    def test_timestamps_populated(self) -> None:
        """started_at and finished_at should both be set."""
        adapter = _make_adapter()
        started = datetime.now()

        result = adapter._normalize_agent_result({"messages": []}, started)

        assert result.started_at == started
        assert result.finished_at is not None
        assert result.finished_at >= started

    @pytest.mark.unit
    def test_executor_name_is_deep_agent(self) -> None:
        """Normalized result should always have executor_name 'deep-agent'."""
        adapter = _make_adapter()
        started = datetime.now()

        result = adapter._normalize_agent_result({"messages": []}, started)

        assert result.executor_name == "deep-agent"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_adapter() -> DeepAgentAdapter:
    """Create a DeepAgentAdapter with a mocked Database (no I/O)."""
    db = MagicMock(spec=Database)
    return DeepAgentAdapter(db)
