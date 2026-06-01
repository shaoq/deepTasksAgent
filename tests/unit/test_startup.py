"""Tests for configuration-driven Uvicorn startup and logging initialization."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from deeptasks.api.app import main
from deeptasks.core.config import ServiceSettings, get_settings
from deeptasks.observability.logging import init_logging, reset_logging


class TestConfigurationDrivenStartup:
    """Verify main() reads host, port, and reload from settings."""

    def test_main_reads_settings_defaults(self) -> None:
        get_settings.cache_clear()
        with patch("uvicorn.run") as mock_run:
            main()

        mock_run.assert_called_once()
        call_kwargs = mock_run.call_args[1]
        assert call_kwargs["host"] == "127.0.0.1"
        assert call_kwargs["port"] == 8000
        assert call_kwargs["reload"] is False
        get_settings.cache_clear()

    def test_main_passes_custom_settings(self) -> None:
        custom = ServiceSettings(host="0.0.0.0", port=9999, debug=True)
        with (
            patch("deeptasks.api.app.get_settings", return_value=custom),
            patch("uvicorn.run") as mock_run,
        ):
            main()

        call_kwargs = mock_run.call_args[1]
        assert call_kwargs["host"] == "0.0.0.0"
        assert call_kwargs["port"] == 9999
        assert call_kwargs["reload"] is True

    def test_main_uses_factory_true(self) -> None:
        get_settings.cache_clear()
        with patch("uvicorn.run") as mock_run:
            main()

        call_kwargs = mock_run.call_args[1]
        assert call_kwargs["factory"] is True
        get_settings.cache_clear()


class TestLoggingInitialization:
    """Verify init_logging is idempotent and respects level."""

    def setup_method(self) -> None:
        reset_logging()

    def teardown_method(self) -> None:
        reset_logging()

    def test_init_sets_level(self) -> None:
        root = logging.getLogger()
        original_level = root.level
        init_logging("DEBUG")
        assert root.level == logging.DEBUG
        root.setLevel(original_level)

    def test_init_adds_stream_handler(self) -> None:
        root = logging.getLogger()
        stream_handlers_before = [
            h for h in root.handlers if isinstance(h, logging.StreamHandler)
        ]
        init_logging("INFO")
        stream_handlers_after = [
            h for h in root.handlers if isinstance(h, logging.StreamHandler)
        ]
        assert len(stream_handlers_after) == len(stream_handlers_before) + 1
        # Cleanup
        new_handler = stream_handlers_after[-1]
        root.removeHandler(new_handler)

    def test_idempotent_no_duplicate_handlers(self) -> None:
        root = logging.getLogger()
        init_logging("INFO")
        count_after_first = sum(
            1 for h in root.handlers if isinstance(h, logging.StreamHandler)
        )
        init_logging("DEBUG")
        count_after_second = sum(
            1 for h in root.handlers if isinstance(h, logging.StreamHandler)
        )
        assert count_after_second == count_after_first
        # Cleanup
        for h in list(root.handlers):
            if isinstance(h, logging.StreamHandler) and not type(h).__name__.startswith("LogCapture"):
                root.removeHandler(h)

    def test_format_includes_required_fields(self) -> None:
        init_logging("INFO")
        root = logging.getLogger()
        our_handler = next(
            h
            for h in root.handlers
            if isinstance(h, logging.StreamHandler)
            and not type(h).__name__.startswith("LogCapture")
        )
        fmt = our_handler.formatter._fmt  # type: ignore[attr-defined]
        assert "%(asctime)s" in fmt
        assert "%(levelname)" in fmt
        assert "%(name)s" in fmt
        assert "%(message)s" in fmt
        # Cleanup
        root.removeHandler(our_handler)

    def test_debug_mode_sets_debug_level(self) -> None:
        get_settings.cache_clear()
        custom = ServiceSettings(debug=True)
        with (
            patch("deeptasks.api.app.get_settings", return_value=custom),
            patch("uvicorn.run"),
        ):
            main()

        assert logging.getLogger().level == logging.DEBUG
        get_settings.cache_clear()
