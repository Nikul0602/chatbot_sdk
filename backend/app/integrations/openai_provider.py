"""OpenAI implementation of the normalized LLM provider contract."""

from __future__ import annotations

from typing import cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from app.core.config import Settings
from app.integrations.ai_provider import (
    AIProviderError,
    ChatMessage,
    get_provider_settings,
    prepare_chat_request,
    require_provider_config,
)

_OPENAI_REQUEST_TIMEOUT_SECONDS = 90.0


class OpenAIProvider:
    """Generate assistant responses through the asynchronous OpenAI SDK."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        api_key, self._model = require_provider_config(
            provider_settings.openai_api_key,
            provider_settings.openai_model,
            "OpenAI",
        )
        self._client = AsyncOpenAI(
            api_key=api_key, timeout=_OPENAI_REQUEST_TIMEOUT_SECONDS, max_retries=0
        )

    async def generate_response(
        self, messages: list[ChatMessage], system_prompt: str | None = None
    ) -> str:
        combined_prompt, conversation = prepare_chat_request(messages, system_prompt)
        request_messages = cast(list[ChatCompletionMessageParam], conversation)
        if combined_prompt is not None:
            request_messages.insert(0, {"role": "system", "content": combined_prompt})

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=request_messages,
            )
            text = response.choices[0].message.content
        except Exception:
            raise AIProviderError("AI provider request failed.") from None

        if text is None:
            raise AIProviderError("AI provider returned no text response.")
        return text

    async def aclose(self) -> None:
        """Close the SDK's reusable async HTTP client."""

        await self._client.close()
