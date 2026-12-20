"""Anthropic implementation of the normalized LLM provider contract."""

from __future__ import annotations

from typing import cast

from anthropic import AsyncAnthropic
from anthropic.types import MessageParam

from app.core.config import Settings
from app.integrations.ai_provider import (
    LLM_REQUEST_TIMEOUT_SECONDS,
    AIProviderError,
    ChatMessage,
    get_provider_settings,
    prepare_chat_request,
    require_provider_config,
)

DEFAULT_MAX_OUTPUT_TOKENS = 1024


class AnthropicProvider:
    """Generate assistant responses through the asynchronous Anthropic SDK."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        api_key, self._model = require_provider_config(
            provider_settings.anthropic_api_key,
            provider_settings.anthropic_model,
            "Anthropic",
        )
        self._client = AsyncAnthropic(
            api_key=api_key, timeout=LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0
        )

    async def generate_response(
        self, messages: list[ChatMessage], system_prompt: str | None = None
    ) -> str:
        combined_prompt, conversation = prepare_chat_request(messages, system_prompt)

        provider_messages = cast(list[MessageParam], conversation)
        try:
            if combined_prompt is None:
                response = await self._client.messages.create(
                    model=self._model,
                    max_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
                    messages=provider_messages,
                )
            else:
                response = await self._client.messages.create(
                    model=self._model,
                    max_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
                    messages=provider_messages,
                    system=combined_prompt,
                )
        except Exception:
            raise AIProviderError("AI provider request failed.") from None

        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise AIProviderError("AI provider returned no text response.")
        return text

    async def aclose(self) -> None:
        """Close the SDK's reusable async HTTP client."""

        await self._client.close()
