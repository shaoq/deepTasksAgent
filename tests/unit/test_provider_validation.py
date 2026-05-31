"""Unit tests for provider validation and secret handling."""

import os
from unittest.mock import patch

import pytest

from deeptasks.core.provider_service import ProviderService
from deeptasks.schemas.provider import ProviderCreate, ProviderType
from deeptasks.storage.database import Database


@pytest.fixture
async def db() -> Database:
    database = Database(":memory:")
    await database.initialize()
    yield database
    await database.close()


@pytest.fixture
def svc(db: Database) -> ProviderService:
    return ProviderService(db)


class TestProviderValidation:
    """Tests for provider configuration validation."""

    async def test_create_provider_stores_config(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test-openai",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="OPENAI_API_KEY",
            base_url="https://api.openai.com",
        )
        provider = await svc.create(data)
        assert provider.id
        assert provider.name == "test-openai"
        assert provider.provider_type == ProviderType.OPENAI_COMPATIBLE
        assert provider.enabled is True

    async def test_create_anthropic_provider(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test-anthropic",
            provider_type=ProviderType.ANTHROPIC,
            default_model="claude-sonnet-4-20250514",
            api_key_env="ANTHROPIC_API_KEY",
        )
        provider = await svc.create(data)
        assert provider.provider_type == ProviderType.ANTHROPIC

    async def test_get_provider(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="TEST_KEY",
        )
        created = await svc.create(data)
        fetched = await svc.get(created.id)
        assert fetched is not None
        assert fetched.name == "test"

    async def test_get_nonexistent_returns_none(self, svc: ProviderService) -> None:
        result = await svc.get("nonexistent-id")
        assert result is None

    async def test_disable_provider(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="TEST_KEY",
        )
        created = await svc.create(data)
        disabled = await svc.disable(created.id)
        assert disabled is not None
        assert disabled.enabled is False

    async def test_list_providers(self, svc: ProviderService) -> None:
        await svc.create(
            ProviderCreate(
                name="p1",
                provider_type=ProviderType.OPENAI_COMPATIBLE,
                default_model="gpt-4o",
                api_key_env="K1",
            )
        )
        await svc.create(
            ProviderCreate(
                name="p2",
                provider_type=ProviderType.ANTHROPIC,
                default_model="claude-3",
                api_key_env="K2",
            )
        )
        providers = await svc.list_all()
        assert len(providers) == 2


class TestProviderSecretHandling:
    """Tests for secret resolution in provider context."""

    async def test_validate_with_set_env(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="MY_SECRET_KEY",
        )
        created = await svc.create(data)
        with patch.dict(os.environ, {"MY_SECRET_KEY": "sk-test"}):
            result = await svc.validate_connectivity(created.id)
        assert result["valid"] is True

    async def test_validate_with_missing_env(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="MISSING_KEY",
        )
        created = await svc.create(data)
        with patch.dict(os.environ, {}, clear=True):
            result = await svc.validate_connectivity(created.id)
        assert result["valid"] is False
        assert "MISSING_KEY" in result["message"]

    async def test_resolve_api_key(self, svc: ProviderService) -> None:
        data = ProviderCreate(
            name="test",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="RESOLVE_ME",
        )
        created = await svc.create(data)
        with patch.dict(os.environ, {"RESOLVE_ME": "sk-resolved"}):
            key = await svc.resolve_api_key(created.id)
        assert key == "sk-resolved"

    async def test_resolve_api_key_missing_provider(self, svc: ProviderService) -> None:
        with pytest.raises(RuntimeError, match="not found"):
            await svc.resolve_api_key("nonexistent")
