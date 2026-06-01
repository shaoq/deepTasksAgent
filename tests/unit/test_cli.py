"""Unit tests for the CLI layer: command parsing, output formatting, and context management."""

import argparse
import json
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from deeptasks.cli.context import OutputMode, make_context
from deeptasks.cli.main import build_parser
from deeptasks.cli.output import emit, emit_error, emit_table

# ---------- Parser tests ----------


class TestBuildParser:
    """Tests for the argument parser structure."""

    def test_parse_serve(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["serve"])
        assert args.command == "serve"

    def test_parse_serve_with_options(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["serve", "--host", "0.0.0.0", "--port", "9000"])
        assert args.host == "0.0.0.0"
        assert args.port == 9000

    def test_parse_plan(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["plan", "build a REST API"])
        assert args.command == "plan"
        assert args.goal == "build a REST API"

    def test_parse_do(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["do", "refactor the codebase"])
        assert args.command == "do"
        assert args.goal == "refactor the codebase"
        assert args.execute is False
        assert args.dry_run is False

    def test_parse_do_execute(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["do", "refactor", "--execute"])
        assert args.execute is True

    def test_parse_do_dry_run(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["do", "test goal", "--dry-run"])
        assert args.dry_run is True

    def test_parse_do_execute_and_dry_run_mutually_exclusive(self) -> None:
        parser = build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["do", "goal", "--execute", "--dry-run"])

    def test_parse_continue_with_id(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["continue", "run-123"])
        assert args.command == "continue"
        assert args.run_id == "run-123"
        assert args.latest is False

    def test_parse_continue_latest(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["continue", "--latest"])
        assert args.run_id is None
        assert args.latest is True

    def test_parse_status_default(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["status"])
        assert args.command == "status"
        assert args.id is None
        assert args.plans is False
        assert args.runs is False
        assert args.actions is False

    def test_parse_status_with_id(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["status", "plan-456"])
        assert args.id == "plan-456"

    def test_parse_status_filters(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["status", "--plans", "--runs"])
        assert args.plans is True
        assert args.runs is True
        assert args.actions is False

    def test_parse_approve(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["approve", "abc-123"])
        assert args.command == "approve"
        assert args.id == "abc-123"

    def test_parse_deny_with_reason(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["deny", "abc-123", "--reason", "needs work"])
        assert args.command == "deny"
        assert args.id == "abc-123"
        assert args.reason == "needs work"

    def test_parse_retry(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["retry", "run-789"])
        assert args.command == "retry"
        assert args.run_id == "run-789"

    def test_parse_cancel(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["cancel", "run-789"])
        assert args.command == "cancel"
        assert args.run_id == "run-789"

    def test_parse_config_check(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["config", "check"])
        assert args.command == "config"
        assert args.config_command == "check"

    def test_parse_json_flag(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--json", "status"])
        assert args.json is True

    def test_parse_bare_invocation(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.command is None

    def test_parse_debug_flag(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--debug", "serve"])
        assert args.debug is True


# ---------- Context tests ----------


class TestCommandContext:
    """Tests for CommandContext and output mode."""

    def test_make_context_defaults(self) -> None:
        ctx = make_context()
        assert ctx.output_mode == OutputMode.HUMAN
        assert ctx.settings is not None

    def test_make_context_json_mode(self) -> None:
        ctx = make_context(output_mode=OutputMode.JSON)
        assert ctx.output_mode == OutputMode.JSON

    def test_with_db_returns_new_instance(self) -> None:
        ctx = make_context()
        db = MagicMock()
        new_ctx = ctx.with_db(db)
        assert new_ctx is not ctx
        assert new_ctx._db is db

    def test_db_property_raises_without_init(self) -> None:
        ctx = make_context()
        with pytest.raises(RuntimeError, match="Database not initialized"):
            _ = ctx.db

    def test_db_property_returns_when_set(self) -> None:
        ctx = make_context()
        db = MagicMock()
        ctx_with_db = ctx.with_db(db)
        assert ctx_with_db.db is db

    def test_db_or_none_returns_none_without_init(self) -> None:
        ctx = make_context()
        assert ctx.db_or_none is None

    def test_db_or_none_returns_db_when_set(self) -> None:
        ctx = make_context()
        db = MagicMock()
        ctx_with_db = ctx.with_db(db)
        assert ctx_with_db.db_or_none is db


class TestOutputMode:
    """Tests for OutputMode enum."""

    def test_human_value(self) -> None:
        assert OutputMode.HUMAN == "human"

    def test_json_value(self) -> None:
        assert OutputMode.JSON == "json"


# ---------- Output tests ----------


class TestEmit:
    """Tests for output formatting helpers."""

    def test_emit_json_mode(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = make_context(output_mode=OutputMode.JSON)
        emit(ctx, {"key": "value"})
        output = capsys.readouterr().out.strip()
        parsed = json.loads(output)
        assert parsed["key"] == "value"

    def test_emit_human_dict(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = make_context(output_mode=OutputMode.HUMAN)
        emit(ctx, {"name": "test"})
        output = capsys.readouterr().out
        assert "Name" in output
        assert "test" in output

    def test_emit_human_string(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = make_context(output_mode=OutputMode.HUMAN)
        emit(ctx, "hello world")
        output = capsys.readouterr().out.strip()
        assert output == "hello world"

    def test_emit_table_json(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = make_context(output_mode=OutputMode.JSON)
        emit_table(ctx, ["ID", "Name"], [["1", "test"]])
        output = capsys.readouterr().out.strip()
        parsed = json.loads(output)
        assert len(parsed) == 1
        assert parsed[0]["ID"] == "1"
        assert parsed[0]["Name"] == "test"

    def test_emit_table_human(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = make_context(output_mode=OutputMode.HUMAN)
        emit_table(ctx, ["ID", "Name"], [["1", "test"]])
        output = capsys.readouterr().out
        assert "ID" in output
        assert "1" in output
        assert "test" in output

    def test_emit_table_empty(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = make_context(output_mode=OutputMode.HUMAN)
        emit_table(ctx, ["ID"], [])
        output = capsys.readouterr().out.strip()
        assert "No items found" in output

    def test_emit_error_prints_to_stderr(self, capsys: pytest.CaptureFixture[str]) -> None:
        emit_error("something went wrong")
        err = capsys.readouterr().err
        assert "something went wrong" in err


# ---------- Command handler integration tests ----------


class TestStatusHandler:
    """Tests for the status command handler."""

    @pytest.mark.asyncio
    async def test_status_shows_plans_and_runs(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.status import handle_status
        from deeptasks.core.task_flow_service import PlanSummary

        ctx = make_context(output_mode=OutputMode.JSON)

        with patch("deeptasks.cli.commands.status.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.get_recent_plans.return_value = [
                PlanSummary(
                    id="plan-1", title="Test", status="draft",
                    risk={}, task_count=0, approved=False,
                    created_at="2026-01-01",
                )
            ]
            mock_svc.get_recent_runs.return_value = []
            mock_svc.get_pending_actions.return_value = []
            mock_svc_cls.return_value = mock_svc

            mock_db = MagicMock()
            ctx = ctx.with_db(mock_db)

            args = argparse.Namespace(id=None, plans=False, runs=False, actions=False, latest=False)
            result = await handle_status(ctx, args)
            assert result == 0

            output = capsys.readouterr().out.strip()
            parsed = json.loads(output)
            assert "plans" in parsed
            assert len(parsed["plans"]) == 1


class TestContinueHandler:
    """Tests for the continue command handler."""

    @pytest.mark.asyncio
    async def test_continue_no_run_found(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.continue_cmd import handle_continue

        ctx = make_context()

        with patch("deeptasks.cli.commands.continue_cmd.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.continue_run.return_value = {
                "ok": False,
                "error": "No continuable run found.",
            }
            mock_svc_cls.return_value = mock_svc

            mock_db = MagicMock()
            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(run_id=None, latest=True)

            result = await handle_continue(ctx, args)
            assert result == 1
            err = capsys.readouterr().err
            assert "No continuable run found" in err


class TestInterveneHandler:
    """Tests for approve/deny/retry/cancel command handlers."""

    @pytest.mark.asyncio
    async def test_approve_not_found(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.intervene import handle_approve

        ctx = make_context()

        with patch("deeptasks.cli.commands.intervene.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.approve.return_value = {
                "ok": False,
                "error": "Target 'nonexistent' not found as plan or run.",
            }
            mock_svc_cls.return_value = mock_svc

            mock_db = MagicMock()
            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(id="nonexistent")

            result = await handle_approve(ctx, args)
            assert result == 1
            err = capsys.readouterr().err
            assert "not found" in err

    @pytest.mark.asyncio
    async def test_retry_not_found(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.intervene import handle_retry

        ctx = make_context()

        with patch("deeptasks.cli.commands.intervene.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.retry.return_value = {
                "ok": False,
                "error": "Run 'nonexistent' not found.",
            }
            mock_svc_cls.return_value = mock_svc

            mock_db = MagicMock()
            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(run_id="nonexistent")

            result = await handle_retry(ctx, args)
            assert result == 1
            err = capsys.readouterr().err
            assert "not found" in err


# ---------- Exit code tests ----------


class TestExitCodes:
    """Tests that commands return expected exit codes."""

    @pytest.mark.asyncio
    async def test_plan_success_returns_zero(self) -> None:
        from deeptasks.cli.commands.plan import handle_plan

        ctx = make_context()
        mock_db = MagicMock()

        with patch("deeptasks.cli.commands.plan.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.plan_task.return_value = {
                "ok": True,
                "plan_id": "p-1",
                "title": "Test",
                "status": "draft",
                "task_count": 2,
                "tasks": [],
                "next_actions": [],
            }
            mock_svc_cls.return_value = mock_svc

            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(goal="test goal")
            result = await handle_plan(ctx, args)
            assert result == 0

    @pytest.mark.asyncio
    async def test_plan_failure_returns_one(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.plan import handle_plan

        ctx = make_context()
        mock_db = MagicMock()

        with patch("deeptasks.cli.commands.plan.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.plan_task.return_value = {
                "ok": False,
                "error": "Model error",
            }
            mock_svc_cls.return_value = mock_svc

            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(goal="test goal")
            result = await handle_plan(ctx, args)
            assert result == 1

    @pytest.mark.asyncio
    async def test_do_success_returns_zero(self) -> None:
        from deeptasks.cli.commands.do_task import handle_do

        ctx = make_context()
        mock_db = MagicMock()

        with patch("deeptasks.cli.commands.do_task.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.do_task.return_value = {
                "ok": True,
                "plan_id": "p-1",
                "title": "Test",
                "task_count": 1,
                "stopped_at": "planning",
                "next_actions": [],
            }
            mock_svc_cls.return_value = mock_svc

            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(goal="test goal", execute=False, dry_run=False)
            result = await handle_do(ctx, args)
            assert result == 0

    @pytest.mark.asyncio
    async def test_do_failure_returns_one(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.do_task import handle_do

        ctx = make_context()
        mock_db = MagicMock()

        with patch("deeptasks.cli.commands.do_task.TaskFlowService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.do_task.return_value = {
                "ok": False,
                "error": "Task execution failed.",
            }
            mock_svc_cls.return_value = mock_svc

            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(goal="test goal", execute=False, dry_run=False)
            result = await handle_do(ctx, args)
            assert result == 1


# ---------- Config command tests ----------


class TestConfigHandler:
    """Tests for the config command handler."""

    @pytest.mark.asyncio
    async def test_config_no_subcommand_returns_one(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.config import handle_config

        ctx = make_context()
        mock_db = MagicMock()
        ctx = ctx.with_db(mock_db)
        args = argparse.Namespace(config_command=None)

        result = await handle_config(ctx, args)
        assert result == 1

    @pytest.mark.asyncio
    async def test_config_check_success(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.config import handle_config

        ctx = make_context(output_mode=OutputMode.JSON)
        mock_db = MagicMock()

        # Mock database check
        mock_cursor = AsyncMock()
        mock_cursor.fetchone.return_value = (1,)
        mock_db.conn.execute = AsyncMock(return_value=mock_cursor)

        with patch("deeptasks.cli.commands.config.ProviderService") as mock_provider_svc_cls, \
             patch("deeptasks.cli.commands.config.ToolService") as mock_tool_svc_cls, \
             patch("deeptasks.cli.commands.config.McpServerService") as mock_mcp_svc_cls, \
             patch("deeptasks.cli.commands.config.SkillService") as mock_skill_svc_cls:
            mock_provider_svc = AsyncMock()
            mock_provider_svc.list_all.return_value = []
            mock_provider_svc.get_default_for_role.return_value = None
            mock_provider_svc_cls.return_value = mock_provider_svc

            mock_tool_svc = AsyncMock()
            mock_tool_svc.list_all.return_value = []
            mock_tool_svc_cls.return_value = mock_tool_svc

            mock_mcp_svc = AsyncMock()
            mock_mcp_svc.list_all.return_value = []
            mock_mcp_svc_cls.return_value = mock_mcp_svc

            mock_skill_svc = AsyncMock()
            mock_skill_svc.list_skills.return_value = []
            mock_skill_svc_cls.return_value = mock_skill_svc

            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(config_command="check")

            result = await handle_config(ctx, args)
            assert result == 0

            output = capsys.readouterr().out.strip()
            parsed = json.loads(output)
            assert "database" in parsed

    @pytest.mark.asyncio
    async def test_config_providers_empty(self, capsys: pytest.CaptureFixture[str]) -> None:
        from deeptasks.cli.commands.config import handle_config

        ctx = make_context(output_mode=OutputMode.JSON)

        with patch("deeptasks.cli.commands.config.ProviderService") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.list_all.return_value = []
            mock_svc_cls.return_value = mock_svc

            mock_db = MagicMock()
            ctx = ctx.with_db(mock_db)
            args = argparse.Namespace(config_command="providers")

            result = await handle_config(ctx, args)
            assert result == 0

            output = capsys.readouterr().out.strip()
            parsed = json.loads(output)
            assert parsed == []
