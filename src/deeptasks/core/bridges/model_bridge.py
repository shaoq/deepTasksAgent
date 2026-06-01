"""Bridge from DeepTasks model providers to LangChain-compatible chat models.

Resolves a DeepTasks model provider configuration into a LangChain
BaseChatModel instance suitable for use with Deep Agents.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from deeptasks.schemas.provider import ProviderRole

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel

    from deeptasks.storage.database import Database

logger = logging.getLogger(__name__)


class ModelBridgeError(RuntimeError):
    """Raised when the model bridge cannot construct a LangChain model."""


async def resolve_langchain_model(
    db: Database,
    role: ProviderRole = ProviderRole.EXECUTION,
    provider_id: str | None = None,
) -> BaseChatModel:
    """Construct a LangChain BaseChatModel from DeepTasks provider configuration.

    Args:
        db: Database for provider lookups.
        role: Provider role to resolve when no specific provider is given.
        provider_id: Optional specific provider ID to use.

    Returns:
        A langchain_core BaseChatModel instance.

    Raises:
        ModelBridgeError: If no compatible provider is available or
            the langchain-openai package is not installed.
    """
    try:
        from langchain_openai import ChatOpenAI
    except ImportError as exc:
        raise ModelBridgeError(
            "langchain-openai is required for the Deep Agents model bridge. "
            "Install it with: pip install langchain-openai"
        ) from exc

    from deeptasks.core.provider_service import ProviderService
    from deeptasks.core.secrets import resolve_secret
    from deeptasks.schemas.provider import ProviderType

    service = ProviderService(db)

    if provider_id:
        provider = await service.get(provider_id)
    else:
        provider = await service.get_default_for_role(role)

    if not provider:
        raise ModelBridgeError(f"No provider assigned for role '{role.value}'")
    if not provider.enabled:
        raise ModelBridgeError(
            f"Provider '{provider.id}' assigned to role '{role.value}' is disabled"
        )

    if not provider.api_key_env:
        raise ModelBridgeError(
            f"Provider '{provider.id}' has no API key environment variable configured"
        )

    api_key = resolve_secret(f"${{{provider.api_key_env}}}")

    if not api_key:
        raise ModelBridgeError(
            f"API key for provider '{provider.id}' resolved to an empty value "
            f"(env var: {provider.api_key_env})"
        )

    if provider.provider_type == ProviderType.OPENAI_COMPATIBLE:
        return ChatOpenAI(
            model=provider.default_model,
            api_key=api_key,
            base_url=provider.base_url,
            temperature=0.3,
            max_retries=provider.max_retries,
            request_timeout=provider.timeout_seconds,
        )

    if provider.provider_type == ProviderType.ANTHROPIC:
        try:
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=provider.default_model,
                api_key=api_key,
                temperature=0.3,
                max_retries=provider.max_retries,
                timeout=provider.timeout_seconds,
            )
        except ImportError as anthropic_exc:
            raise ModelBridgeError(
                "langchain-anthropic is required for Anthropic providers. "
                "Install it with: pip install langchain-anthropic"
            ) from anthropic_exc

    raise ModelBridgeError(
        f"Unsupported provider type: {provider.provider_type}"
    )
