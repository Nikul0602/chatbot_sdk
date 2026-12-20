"""Gemini implementation of the normalized LLM provider contract."""

from __future__ import annotations

from google import genai
from google.genai import types

from app.core.config import Settings
from app.integrations.ai_provider import (
    LLM_REQUEST_TIMEOUT_SECONDS,
    AIProviderError,
    ChatMessage,
    get_provider_settings,
    prepare_chat_request,
    require_provider_config,
)


class GeminiProvider:
    """Generate assistant responses through Google's asynchronous GenAI SDK."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        api_key, self._model = require_provider_config(
            provider_settings.gemini_api_key,
            provider_settings.gemini_model,
            "Gemini",
        )
        http_options = types.HttpOptions(
            timeout=int(LLM_REQUEST_TIMEOUT_SECONDS * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        self._client = genai.Client(api_key=api_key, http_options=http_options)

    async def generate_response(
        self, messages: list[ChatMessage], system_prompt: str | None = None
    ) -> str:
        combined_prompt, conversation = prepare_chat_request(messages, system_prompt)
        contents = [
            types.Content(
                role="model" if message["role"] == "assistant" else "user",
                parts=[types.Part(text=message["content"])],
            )
            for message in conversation
        ]
        config = (
            types.GenerateContentConfig(system_instruction=combined_prompt)
            if combined_prompt is not None
            else None
        )

        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=contents,
                config=config,
            )
            text = response.text
        except Exception:
            raise AIProviderError("AI provider request failed.") from None

        if text is None:
            raise AIProviderError("AI provider returned no text response.")
        return text

    async def aclose(self) -> None:
        """Close the SDK's reusable async HTTP client."""

        await self._client.aio.aclose()
