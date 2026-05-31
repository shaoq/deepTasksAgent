"""Provider adapter interface and implementations."""

from typing import Any, Protocol


class ChatMessage(dict):
    """A chat message with role and content."""

    def __init__(self, role: str, content: str, **kwargs: Any) -> None:
        super().__init__(role=role, content=content, **kwargs)


class ChatResponse(dict):
    """A chat model response."""

    def __init__(self, content: str, model: str, **kwargs: Any) -> None:
        super().__init__(content=content, model=model, **kwargs)


class ChatModelAdapter(Protocol):
    """Protocol for chat model adapters."""

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> ChatResponse: ...


class OpenAICompatibleAdapter:
    """Adapter for OpenAI-compatible API providers."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str | None = None,
        timeout_seconds: int = 60,
        max_retries: int = 3,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> ChatResponse:
        """Send a chat completion request to an OpenAI-compatible API."""
        import httpx

        url = f"{self._base_url or 'https://api.openai.com'}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            **kwargs,
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for attempt in range(self._max_retries):
                try:
                    response = await client.post(url, json=payload, headers=headers)
                    response.raise_for_status()
                    data = response.json()
                    content = data["choices"][0]["message"]["content"]
                    return ChatResponse(content=content, model=data.get("model", self._model))
                except httpx.HTTPStatusError:
                    if attempt == self._max_retries - 1:
                        raise
                except httpx.RequestError:
                    if attempt == self._max_retries - 1:
                        raise

        raise RuntimeError("Unreachable")  # pragma: no cover


class AnthropicAdapter:
    """Adapter for the Anthropic API."""

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: int = 60,
        max_retries: int = 3,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> ChatResponse:
        """Send a messages request to the Anthropic API."""
        import httpx

        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        system_msg = None
        chat_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                chat_messages.append({"role": msg["role"], "content": msg["content"]})

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": chat_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            **kwargs,
        }
        if system_msg:
            payload["system"] = system_msg

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for attempt in range(self._max_retries):
                try:
                    response = await client.post(url, json=payload, headers=headers)
                    response.raise_for_status()
                    data = response.json()
                    content = data["content"][0]["text"]
                    return ChatResponse(content=content, model=data.get("model", self._model))
                except httpx.HTTPStatusError:
                    if attempt == self._max_retries - 1:
                        raise
                except httpx.RequestError:
                    if attempt == self._max_retries - 1:
                        raise

        raise RuntimeError("Unreachable")  # pragma: no cover
