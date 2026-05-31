"""Model provider factory with role-based default selection."""

from typing import Any

from deeptasks.core.provider_service import ProviderService
from deeptasks.core.secrets import resolve_secret
from deeptasks.integrations.providers import (
    AnthropicAdapter,
    ChatModelAdapter,
    OpenAICompatibleAdapter,
)
from deeptasks.schemas.provider import ProviderRole, ProviderType
from deeptasks.storage.database import Database


class ModelProviderFactory:
    """Factory for creating runtime chat model instances from stored configurations."""

    def __init__(self, db: Database) -> None:
        self._service = ProviderService(db)

    async def get_model(self, provider_id: str) -> ChatModelAdapter:
        """Create a chat model adapter for a specific provider.

        Args:
            provider_id: The stored provider configuration ID.

        Returns:
            A ChatModelAdapter instance ready for use.

        Raises:
            RuntimeError: If the provider is not found or disabled.
            SecretResolutionError: If the API key cannot be resolved.
        """
        provider = await self._service.get(provider_id)
        if not provider:
            raise RuntimeError(f"Provider {provider_id} not found")
        if not provider.enabled:
            raise RuntimeError(f"Provider {provider_id} is disabled")

        api_key = resolve_secret(f"${{{provider.api_key_env}}}")
        return self._build_adapter(provider, api_key)

    async def get_default_model(self, role: ProviderRole) -> ChatModelAdapter:
        """Create a chat model adapter for the default provider of a given role.

        The default provider for a role is the first enabled provider matching
        the role's typical provider type preference.

        Args:
            role: The usage role (intent, planning, execution, evaluation).

        Returns:
            A ChatModelAdapter instance.

        Raises:
            RuntimeError: If no enabled provider is found for the role.
        """
        assigned = await self._service.get_default_for_role(role)
        if assigned:
            if not assigned.enabled:
                raise RuntimeError(f"Default provider for role {role.value} is disabled")
            api_key = resolve_secret(f"${{{assigned.api_key_env}}}")
            return self._build_adapter(assigned, api_key)

        providers = await self._service.list_all()
        enabled = [p for p in providers if p.enabled]
        if not enabled:
            raise RuntimeError("No enabled providers available")
        provider = enabled[0]
        api_key = resolve_secret(f"${{{provider.api_key_env}}}")
        return self._build_adapter(provider, api_key)

    @staticmethod
    def _build_adapter(provider: Any, api_key: str) -> ChatModelAdapter:
        """Build the appropriate adapter from provider configuration."""
        if provider.provider_type == ProviderType.OPENAI_COMPATIBLE:
            return OpenAICompatibleAdapter(
                api_key=api_key,
                model=provider.default_model,
                base_url=provider.base_url,
                timeout_seconds=provider.timeout_seconds,
                max_retries=provider.max_retries,
            )
        elif provider.provider_type == ProviderType.ANTHROPIC:
            return AnthropicAdapter(
                api_key=api_key,
                model=provider.default_model,
                timeout_seconds=provider.timeout_seconds,
                max_retries=provider.max_retries,
            )
        else:
            raise RuntimeError(f"Unsupported provider type: {provider.provider_type}")
