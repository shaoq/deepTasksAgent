"""Unit tests for configuration loading and secret reference resolution."""

import os
from unittest.mock import patch

import pytest

from deeptasks.core.config import ServiceSettings, get_settings
from deeptasks.core.secrets import SecretResolutionError, resolve_secret, resolve_secrets_in_dict


class TestServiceSettings:
    """Tests for ServiceSettings loading."""

    def test_default_values(self) -> None:
        settings = ServiceSettings()
        assert settings.debug is False
        assert settings.host == "127.0.0.1"
        assert settings.port == 8000

    def test_env_override(self) -> None:
        with patch.dict(os.environ, {"DEEPTASKS_DEBUG": "true", "DEEPTASKS_PORT": "9000"}):
            settings = ServiceSettings()
            assert settings.debug is True
            assert settings.port == 9000

    def test_database_default_url(self) -> None:
        settings = ServiceSettings()
        assert "sqlite" in settings.database.url

    def test_get_settings_returns_cached(self) -> None:
        get_settings.cache_clear()
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2
        get_settings.cache_clear()


class TestResolveSecret:
    """Tests for single secret reference resolution."""

    def test_resolves_env_var(self) -> None:
        with patch.dict(os.environ, {"MY_API_KEY": "secret123"}):
            assert resolve_secret("${MY_API_KEY}") == "secret123"

    def test_no_ref_returns_unchanged(self) -> None:
        assert resolve_secret("plain_value") == "plain_value"

    def test_missing_env_raises(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=True),
            pytest.raises(SecretResolutionError, match="NOT_SET_VAR"),
        ):
            resolve_secret("${NOT_SET_VAR}")

    def test_multiple_refs_in_string(self) -> None:
        with patch.dict(os.environ, {"USER": "alice", "HOST": "localhost"}):
            result = resolve_secret("${USER}@${HOST}")
            assert result == "alice@localhost"


class TestResolveSecretsInDict:
    """Tests for dict-level secret resolution."""

    def test_resolves_string_values(self) -> None:
        with patch.dict(os.environ, {"TOKEN": "abc"}):
            result = resolve_secrets_in_dict({"api_key": "${TOKEN}", "name": "test"})
            assert result["api_key"] == "abc"
            assert result["name"] == "test"

    def test_handles_nested_dicts(self) -> None:
        with patch.dict(os.environ, {"KEY": "val"}):
            result = resolve_secrets_in_dict({"outer": {"inner": "${KEY}"}})
            assert result["outer"]["inner"] == "val"

    def test_preserves_non_string_values(self) -> None:
        result = resolve_secrets_in_dict({"count": 42, "flag": True, "items": [1, 2]})
        assert result["count"] == 42
        assert result["flag"] is True
        assert result["items"] == [1, 2]
