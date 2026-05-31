"""Unit tests for OpenAI-compatible and Anthropic factory behavior."""

import os
from unittest.mock import patch

import pytest

from deeptasks.core.provider_service import ProviderService
from deeptasks.integrations.factory import ModelProviderFactory
from deeptasks.integrations.providers import AnthropicAdapter, OpenAICompatibleAdapter
from deeptasks.schemas.provider import ProviderCreate, ProviderRole, ProviderType
from deeptasks.storage.database import Database


@pytest.fixture
async def db() -> Database:
    database = Database(":memory:")
    await database.initialize()
    yield database
    await database.close()


@pytest.fixture
def factory(db: Database) -> ModelProviderFactory:
    return ModelProviderFactory(db)


async def _create_test_provider(
    db: Database, provider_type: ProviderType = ProviderType.OPENAI_COMPATIBLE
) -> str:
    svc = ProviderService(db)
    data = ProviderCreate(
        name="test",
        provider_type=provider_type,
        default_model="gpt-4o" if provider_type == ProviderType.OPENAI_COMPATIBLE else "claude-3",
        api_key_env="TEST_API_KEY",
    )
    provider = await svc.create(data)
    return provider.id


class TestFactoryOpenAI:
    """Tests for OpenAI-compatible adapter creation."""

    async def test_get_model_returns_adapter(
        self, db: Database, factory: ModelProviderFactory
    ) -> None:
        provider_id = await _create_test_provider(db)
        with patch.dict(os.environ, {"TEST_API_KEY": "sk-test"}):
            adapter = await factory.get_model(provider_id)
        assert isinstance(adapter, OpenAICompatibleAdapter)

    async def test_get_model_disabled_raises(
        self, db: Database, factory: ModelProviderFactory
    ) -> None:
        svc = ProviderService(db)
        data = ProviderCreate(
            name="disabled",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="K",
            enabled=False,
        )
        provider = await svc.create(data)
        with (
            patch.dict(os.environ, {"K": "sk-test"}),
            pytest.raises(RuntimeError, match="disabled"),
        ):
            await factory.get_model(provider.id)

    async def test_get_model_nonexistent_raises(self, factory: ModelProviderFactory) -> None:
        with pytest.raises(RuntimeError, match="not found"):
            await factory.get_model("nonexistent")


class TestFactoryAnthropic:
    """Tests for Anthropic adapter creation."""

    async def test_get_anthropic_adapter(self, db: Database, factory: ModelProviderFactory) -> None:
        provider_id = await _create_test_provider(db, ProviderType.ANTHROPIC)
        with patch.dict(os.environ, {"TEST_API_KEY": "sk-ant-test"}):
            adapter = await factory.get_model(provider_id)
        assert isinstance(adapter, AnthropicAdapter)


class TestFactoryDefaults:
    """Tests for role-based default model selection."""

    async def test_get_default_model(self, db: Database, factory: ModelProviderFactory) -> None:
        await _create_test_provider(db)
        with patch.dict(os.environ, {"TEST_API_KEY": "sk-test"}):
            adapter = await factory.get_default_model(ProviderRole.PLANNING)
        assert isinstance(adapter, OpenAICompatibleAdapter)

    async def test_get_default_no_enabled_raises(
        self, db: Database, factory: ModelProviderFactory
    ) -> None:
        svc = ProviderService(db)
        data = ProviderCreate(
            name="disabled",
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            default_model="gpt-4o",
            api_key_env="K",
            enabled=False,
        )
        await svc.create(data)
        with pytest.raises(RuntimeError, match="No enabled providers"):
            await factory.get_default_model(ProviderRole.INTENT)
