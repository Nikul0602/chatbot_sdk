"""Focused mocked tests for provider contracts, requests, and secret handling."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.integrations import (
    anthropic_provider,
    gemini_provider,
    openai_provider,
    openrouter_provider,
)
from app.integrations.ai_provider import (
    LLM_REQUEST_TIMEOUT_SECONDS,
    AIProviderConfigurationError,
    AIProviderError,
    prepare_chat_request,
)
from app.integrations.anthropic_provider import AnthropicProvider
from app.integrations.gemini_provider import GeminiProvider
from app.integrations.openai_provider import OpenAIProvider
from app.integrations.openrouter_provider import OpenRouterProvider


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+psycopg://postgres:postgres@localhost:5432/chatbot",
        "redis_url": "redis://localhost:6379/0",
        "operator_email": "operator@example.com",
        "jwt_secret": "j" * 32,
        "session_token_secret": "s" * 32,
        "allowed_origins": ["https://example.test"],
        "openai_api_key": SecretStr("openai-test-secret"),
        "openai_model": "openai-test-model",
        "gemini_api_key": SecretStr("gemini-test-secret"),
        "gemini_model": "gemini-test-model",
        "anthropic_api_key": SecretStr("anthropic-test-secret"),
        "anthropic_model": "anthropic-test-model",
        "openrouter_api_key": SecretStr("openrouter-test-secret"),
        "openrouter_model": "openrouter-test-model",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def _completion_client(text: str | None = "generated answer") -> SimpleNamespace:
    create = AsyncMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
        )
    )
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
        close=AsyncMock(),
    )


@pytest.mark.asyncio
async def test_openai_provider_passes_normalized_messages_and_system_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _completion_client()
    constructor = Mock(return_value=client)
    monkeypatch.setattr(openai_provider, "AsyncOpenAI", constructor)
    provider = OpenAIProvider(_settings())
    assert constructor.call_args.kwargs["timeout"] == LLM_REQUEST_TIMEOUT_SECONDS
    assert constructor.call_args.kwargs["max_retries"] == 0

    result = await provider.generate_response(
        [
            {"role": "system", "content": "Earlier system rule."},
            {"role": "user", "content": "Question"},
            {"role": "assistant", "content": "Previous answer"},
        ],
        system_prompt="Current system rule.",
    )

    assert result == "generated answer"
    assert client.chat.completions.create.await_args.kwargs == {
        "model": "openai-test-model",
        "messages": [
            {
                "role": "system",
                "content": "Current system rule.\n\nEarlier system rule.",
            },
            {"role": "user", "content": "Question"},
            {"role": "assistant", "content": "Previous answer"},
        ],
    }
    await provider.aclose()
    client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_gemini_provider_maps_assistant_history_and_system_instruction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    generate_content = AsyncMock(return_value=SimpleNamespace(text="Gemini answer"))
    client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=generate_content),
            aclose=AsyncMock(),
        )
    )
    client_ctor = Mock(return_value=client)
    monkeypatch.setattr(gemini_provider.genai, "Client", client_ctor)
    provider = GeminiProvider(_settings())
    http_options = client_ctor.call_args.kwargs["http_options"]
    assert http_options.timeout == int(LLM_REQUEST_TIMEOUT_SECONDS * 1000)
    assert http_options.retry_options.attempts == 1

    result = await provider.generate_response(
        [
            {"role": "user", "content": "Question"},
            {"role": "assistant", "content": "Previous answer"},
        ],
        system_prompt="Answer carefully.",
    )

    assert result == "Gemini answer"
    request = generate_content.await_args.kwargs
    assert request["model"] == "gemini-test-model"
    assert request["config"].system_instruction == "Answer carefully."
    assert [item.role for item in request["contents"]] == ["user", "model"]
    assert [item.parts[0].text for item in request["contents"]] == [
        "Question",
        "Previous answer",
    ]
    await provider.aclose()
    client.aio.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_anthropic_provider_passes_system_separately_and_returns_text_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create = AsyncMock(
        return_value=SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", text="hidden"),
                SimpleNamespace(type="text", text="Claude "),
                SimpleNamespace(type="text", text="answer"),
            ]
        )
    )
    client = SimpleNamespace(messages=SimpleNamespace(create=create), close=AsyncMock())
    client_ctor = Mock(return_value=client)
    monkeypatch.setattr(anthropic_provider, "AsyncAnthropic", client_ctor)
    provider = AnthropicProvider(_settings())
    assert client_ctor.call_args.kwargs["timeout"] == LLM_REQUEST_TIMEOUT_SECONDS
    assert client_ctor.call_args.kwargs["max_retries"] == 0

    result = await provider.generate_response(
        [{"role": "user", "content": "Question"}],
        system_prompt="Answer carefully.",
    )

    assert result == "Claude answer"
    assert create.await_args.kwargs == {
        "model": "anthropic-test-model",
        "max_tokens": anthropic_provider.DEFAULT_MAX_OUTPUT_TOKENS,
        "messages": [{"role": "user", "content": "Question"}],
        "system": "Answer carefully.",
    }
    await provider.aclose()
    client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_openrouter_provider_uses_compatible_endpoint_and_provider_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _completion_client("OpenRouter answer")
    constructor_args: dict[str, object] = {}

    def make_client(**kwargs: object) -> SimpleNamespace:
        constructor_args.update(kwargs)
        return client

    monkeypatch.setattr(openrouter_provider, "AsyncOpenAI", make_client)
    provider = OpenRouterProvider(_settings())

    result = await provider.generate_response(
        [{"role": "user", "content": "Question"}],
    )

    assert result == "OpenRouter answer"
    assert constructor_args == {
        "api_key": "openrouter-test-secret",
        "base_url": openrouter_provider.OPENROUTER_BASE_URL,
        "timeout": LLM_REQUEST_TIMEOUT_SECONDS,
        "max_retries": 0,
    }
    assert client.chat.completions.create.await_args.kwargs == {
        "model": "openrouter-test-model",
        "messages": [{"role": "user", "content": "Question"}],
    }
    await provider.aclose()
    client.close.assert_awaited_once()


def test_provider_configuration_errors_do_not_include_api_keys() -> None:
    sentinel_secret = "private-test-key"
    settings = _settings(
        openai_api_key=SecretStr(sentinel_secret),
        openai_model="replace-me",
    )

    with pytest.raises(AIProviderConfigurationError) as raised:
        OpenAIProvider(settings)

    assert "model is not configured" in str(raised.value)
    assert sentinel_secret not in str(raised.value)


@pytest.mark.asyncio
async def test_provider_request_errors_hide_sdk_exception_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel_secret = "private-test-key"
    client = _completion_client()
    client.chat.completions.create = AsyncMock(
        side_effect=RuntimeError(f"SDK error included {sentinel_secret}")
    )
    monkeypatch.setattr(openai_provider, "AsyncOpenAI", lambda **_kwargs: client)
    provider = OpenAIProvider(_settings(openai_api_key=SecretStr(sentinel_secret)))

    with pytest.raises(AIProviderError) as raised:
        await provider.generate_response([{"role": "user", "content": "Question"}])

    assert str(raised.value) == "AI provider request failed."
    assert sentinel_secret not in str(raised.value)
    assert raised.value.__cause__ is None


def test_prepare_chat_request_rejects_unsupported_roles() -> None:
    messages = [{"role": "tool", "content": "not supported"}]

    with pytest.raises(ValueError, match="supported role"):
        prepare_chat_request(messages, None)  # type: ignore[arg-type]
