"""Focused mocked tests for EmbeddingProvider implementations and secret safety."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.integrations import embedding_provider
from app.integrations.ai_provider import AIProviderConfigurationError, AIProviderError
from app.integrations.embedding_provider import (
    DEFAULT_GEMINI_EMBEDDING_MODEL,
    DEFAULT_OPENAI_EMBEDDING_MODEL,
    DEFAULT_QWEN3_EMBEDDING_MODEL,
    GeminiEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAIEmbeddingProvider,
    Qwen3LocalEmbeddingProvider,
    create_embedding_provider,
)


def _vec(value: float = 0.1, dims: int = 1024) -> list[float]:
    return [value] * dims


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/chatbot",
        "redis_url": "redis://127.0.0.1:6379/0",
        "operator_email": "operator@example.com",
        "jwt_secret": "j" * 32,
        "session_token_secret": "s" * 32,
        "allowed_origins": ["https://example.test"],
        "openai_api_key": SecretStr("openai-test-secret"),
        "gemini_api_key": SecretStr("gemini-test-secret"),
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_openai_embedding_provider_uses_1024_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create = AsyncMock(
        return_value=SimpleNamespace(data=[SimpleNamespace(embedding=_vec(0.25))])
    )
    client = SimpleNamespace(embeddings=SimpleNamespace(create=create), close=AsyncMock())
    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", lambda **_kwargs: client)

    provider = OpenAIEmbeddingProvider(_settings())
    vectors = await provider.embed_texts(["return policy"], task_type="document")

    assert provider.model_name == DEFAULT_OPENAI_EMBEDDING_MODEL
    assert len(vectors) == 1 and len(vectors[0]) == 1024
    assert create.await_args.kwargs == {
        "model": DEFAULT_OPENAI_EMBEDDING_MODEL,
        "input": ["return policy"],
        "dimensions": 1024,
    }
    await provider.aclose()
    client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_gemini_embedding_provider_sets_output_dimensionality_and_task_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    embed_content = AsyncMock(
        return_value=SimpleNamespace(embeddings=[SimpleNamespace(values=_vec(0.5))])
    )
    client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(embed_content=embed_content),
            aclose=AsyncMock(),
        )
    )
    monkeypatch.setattr(embedding_provider.genai, "Client", lambda **_kwargs: client)

    provider = GeminiEmbeddingProvider(_settings())
    vectors = await provider.embed_texts(["how do returns work?"], task_type="query")

    assert provider.model_name == DEFAULT_GEMINI_EMBEDDING_MODEL
    assert len(vectors) == 1 and len(vectors[0]) == 1024
    req = embed_content.await_args.kwargs
    assert req["model"] == DEFAULT_GEMINI_EMBEDDING_MODEL
    assert req["contents"] == ["how do returns work?"]
    assert req["config"].output_dimensionality == 1024
    assert req["config"].task_type == "RETRIEVAL_QUERY"
    await provider.aclose()
    client.aio.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_openai_compatible_provider_adds_qwen3_query_instruction_and_optional_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create = AsyncMock(
        return_value=SimpleNamespace(data=[SimpleNamespace(embedding=_vec(0.3))])
    )
    client = SimpleNamespace(embeddings=SimpleNamespace(create=create), close=AsyncMock())
    ctor_kwargs: dict[str, object] = {}

    def make_client(**kwargs: object) -> SimpleNamespace:
        ctor_kwargs.update(kwargs)
        return client

    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", make_client)

    provider = OpenAICompatibleEmbeddingProvider(
        _settings(embedding_base_url="http://127.0.0.1:11434/v1")
    )
    await provider.embed_texts(["shipping times"], task_type="query")

    assert provider.model_name == DEFAULT_QWEN3_EMBEDDING_MODEL
    assert ctor_kwargs["base_url"] == "http://127.0.0.1:11434/v1"
    assert ctor_kwargs["api_key"] == "not-required"
    sent_input = create.await_args.kwargs["input"][0]
    assert sent_input.startswith("Instruct:") and "Query: shipping times" in sent_input


@pytest.mark.asyncio
async def test_qwen3_local_provider_frames_queries_and_handles_missing_optional_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, object] = {}

    class FakeEncoder:
        def __init__(self, model_name: str) -> None:
            recorded["model"] = model_name

        def encode(self, inputs: list[str], *, normalize_embeddings: bool) -> list[list[float]]:
            recorded["inputs"] = inputs
            recorded["normalized"] = normalize_embeddings
            return [_vec(0.4)]

    monkeypatch.setattr(embedding_provider, "_load_sentence_transformer_class", lambda: FakeEncoder)
    provider = Qwen3LocalEmbeddingProvider(_settings())
    vectors = await provider.embed_texts(["refund window"], task_type="query")

    assert recorded["model"] == DEFAULT_QWEN3_EMBEDDING_MODEL
    assert recorded["normalized"] is True
    assert str(recorded["inputs"][0]).startswith("Instruct:")
    assert len(vectors) == 1 and len(vectors[0]) == 1024

    def missing_dep() -> type[object]:
        raise AIProviderConfigurationError(
            "Local Qwen3 embeddings require the optional [local-embeddings] dependency."
        )

    monkeypatch.setattr(embedding_provider, "_load_sentence_transformer_class", missing_dep)
    with pytest.raises(AIProviderConfigurationError, match="local-embeddings"):
        Qwen3LocalEmbeddingProvider(_settings())


@pytest.mark.asyncio
async def test_embedding_provider_sanitizes_errors_and_validates_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel_secret = "super-secret-embed-key"
    bad_dim_client = SimpleNamespace(
        embeddings=SimpleNamespace(
            create=AsyncMock(
                return_value=SimpleNamespace(
                    data=[SimpleNamespace(embedding=[0.1, 0.2])]
                )
            ),
        ),
        close=AsyncMock(),
    )
    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", lambda **_kwargs: bad_dim_client)
    provider = OpenAIEmbeddingProvider(_settings(openai_api_key=SecretStr(sentinel_secret)))

    with pytest.raises(AIProviderError, match="unexpected dimensions"):
        await provider.embed_texts(["doc"])

    failing_client = SimpleNamespace(
        embeddings=SimpleNamespace(
            create=AsyncMock(side_effect=RuntimeError(f"boom {sentinel_secret}"))
        ),
        close=AsyncMock(),
    )
    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", lambda **_kwargs: failing_client)
    provider_err = OpenAIEmbeddingProvider(_settings(openai_api_key=SecretStr(sentinel_secret)))

    with pytest.raises(AIProviderError) as raised:
        await provider_err.embed_texts(["doc"])
    assert sentinel_secret not in str(raised.value)
    assert raised.value.__cause__ is None


def test_create_embedding_provider_requires_configured_provider() -> None:
    with pytest.raises(AIProviderConfigurationError, match="EMBEDDING_PROVIDER"):
        create_embedding_provider(_settings(embedding_provider=None))
