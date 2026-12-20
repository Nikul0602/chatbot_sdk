"""Focused mocked tests for EmbeddingProvider implementations and secret safety."""

from __future__ import annotations

import asyncio
import threading
import time
from threading import get_ident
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
    EMBEDDING_REQUEST_TIMEOUT_SECONDS,
    GeminiEmbeddingProvider,
    LazyEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAIEmbeddingProvider,
    Qwen3LocalEmbeddingProvider,
    clear_local_embedding_cache,
    close_shared_embedding_providers,
    compute_embedding_fingerprint,
    create_embedding_provider,
    get_embedding_provider_async,
    resolve_settings_embedding_identity,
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


@pytest.mark.parametrize("blank_model", [None, "", "   \t  "])
def test_embedding_providers_fall_back_to_default_model_when_blank(
    monkeypatch: pytest.MonkeyPatch,
    blank_model: str | None,
) -> None:
    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", lambda **_kwargs: SimpleNamespace())
    monkeypatch.setattr(embedding_provider.genai, "Client", lambda **_kwargs: SimpleNamespace())
    monkeypatch.setattr(
        embedding_provider,
        "_load_sentence_transformer_class",
        lambda: lambda _model_name: SimpleNamespace(),
    )

    raw_settings = SimpleNamespace(
        embedding_dimensions=1024,
        embedding_model=blank_model,
        embedding_base_url="http://127.0.0.1:11434/v1",
        embedding_api_key=None,
        openai_api_key=SecretStr("openai-test-secret"),
        gemini_api_key=SecretStr("gemini-test-secret"),
    )

    assert (
        OpenAIEmbeddingProvider(raw_settings).model_name  # type: ignore[arg-type]
        == DEFAULT_OPENAI_EMBEDDING_MODEL
    )
    assert (
        GeminiEmbeddingProvider(raw_settings).model_name  # type: ignore[arg-type]
        == DEFAULT_GEMINI_EMBEDDING_MODEL
    )
    assert (
        OpenAICompatibleEmbeddingProvider(raw_settings).model_name  # type: ignore[arg-type]
        == DEFAULT_QWEN3_EMBEDDING_MODEL
    )
    assert (
        Qwen3LocalEmbeddingProvider(raw_settings).model_name  # type: ignore[arg-type]
        == DEFAULT_QWEN3_EMBEDDING_MODEL
    )


def test_embedding_providers_configure_timeout_and_disable_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    openai_calls: list[dict[str, object]] = []
    gemini_calls: list[dict[str, object]] = []

    def fake_async_openai(**kwargs: object) -> SimpleNamespace:
        openai_calls.append(kwargs)
        return SimpleNamespace()

    def fake_genai_client(**kwargs: object) -> SimpleNamespace:
        gemini_calls.append(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", fake_async_openai)
    monkeypatch.setattr(embedding_provider.genai, "Client", fake_genai_client)

    settings = _settings(embedding_base_url="http://127.0.0.1:11434/v1")
    OpenAIEmbeddingProvider(settings)
    OpenAICompatibleEmbeddingProvider(settings)
    GeminiEmbeddingProvider(settings)

    assert len(openai_calls) == 2
    for call in openai_calls:
        assert call["timeout"] == EMBEDDING_REQUEST_TIMEOUT_SECONDS
        assert call["max_retries"] == 0

    assert len(gemini_calls) == 1
    http_options = gemini_calls[0]["http_options"]
    assert http_options.timeout == int(EMBEDDING_REQUEST_TIMEOUT_SECONDS * 1000)  # type: ignore[attr-defined]
    assert http_options.retry_options.attempts == 1  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_embedding_providers_normalize_timeout_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_detail = "timeout-secret-token"
    timeout_openai = SimpleNamespace(
        embeddings=SimpleNamespace(create=AsyncMock(side_effect=TimeoutError(secret_detail))),
        close=AsyncMock(),
    )
    timeout_gemini = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                embed_content=AsyncMock(side_effect=TimeoutError(secret_detail))
            ),
            aclose=AsyncMock(),
        )
    )

    class TimeoutEncoder:
        def __init__(self, _model_name: str) -> None:
            pass

        def encode(self, _inputs: list[str], *, normalize_embeddings: bool) -> list[list[float]]:
            del normalize_embeddings
            raise TimeoutError(secret_detail)

    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", lambda **_kwargs: timeout_openai)
    monkeypatch.setattr(embedding_provider.genai, "Client", lambda **_kwargs: timeout_gemini)
    monkeypatch.setattr(
        embedding_provider, "_load_sentence_transformer_class", lambda: TimeoutEncoder
    )

    settings = _settings(embedding_base_url="http://127.0.0.1:11434/v1")
    providers = [
        OpenAIEmbeddingProvider(settings),
        GeminiEmbeddingProvider(settings),
        OpenAICompatibleEmbeddingProvider(settings),
        Qwen3LocalEmbeddingProvider(settings),
    ]
    for provider in providers:
        with pytest.raises(AIProviderError, match="Embedding provider request timed out.") as exc:
            await provider.embed_texts(["sample"])
        assert secret_detail not in str(exc.value)
        assert exc.value.__cause__ is None


@pytest.mark.asyncio
async def test_lazy_embedding_provider_defers_init_offloads_local_and_resets_on_close() -> None:
    event_loop_thread = get_ident()
    factory_threads: list[int] = []
    close_mock = AsyncMock()

    class InnerProvider:
        model_name = "resolved-local-model"

        async def embed_texts(self, texts, *, task_type="document"):
            del task_type
            return [_vec(0.1) for _ in texts]

        aclose = close_mock

    def factory(_settings: Settings) -> InnerProvider:
        factory_threads.append(get_ident())
        return InnerProvider()

    lazy = LazyEmbeddingProvider(
        _settings(embedding_provider="qwen3_local"),
        provider_factory=factory,
    )

    assert lazy.model_name == DEFAULT_QWEN3_EMBEDDING_MODEL
    await lazy.aclose()
    assert factory_threads == []

    vectors_first = await lazy.embed_texts(["one"])
    vectors_second = await lazy.embed_texts(["two"])

    assert len(vectors_first) == 1 and len(vectors_second) == 1
    assert len(factory_threads) == 1
    assert factory_threads[0] != event_loop_thread
    assert lazy.model_name == "resolved-local-model"

    await lazy.aclose()
    assert lazy.provider is None
    close_mock.assert_awaited_once()
    await lazy.aclose()
    close_mock.assert_awaited_once()
    assert asyncio.iscoroutinefunction(lazy.aclose)


def test_embedding_fingerprint_distinguishes_provider_model_and_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local_fp = compute_embedding_fingerprint("qwen3_local", DEFAULT_QWEN3_EMBEDDING_MODEL, 1024)
    compat_fp = compute_embedding_fingerprint(
        "openai_compatible", DEFAULT_QWEN3_EMBEDDING_MODEL, 1024
    )
    openai_fp = compute_embedding_fingerprint("openai", DEFAULT_OPENAI_EMBEDDING_MODEL, 1024)
    dim_fp = compute_embedding_fingerprint("openai", DEFAULT_OPENAI_EMBEDDING_MODEL, 512)

    assert len(local_fp) == 64
    assert len({local_fp, compat_fp, openai_fp, dim_fp}) == 4

    assert resolve_settings_embedding_identity(_settings(embedding_provider=None)) == (None, None)

    monkeypatch.setattr(
        embedding_provider,
        "_load_sentence_transformer_class",
        lambda: (_ for _ in ()).throw(AssertionError("must not load encoder")),
    )
    local_settings = _settings(embedding_provider="qwen3_local")
    assert resolve_settings_embedding_identity(local_settings) == (
        DEFAULT_QWEN3_EMBEDDING_MODEL,
        local_fp,
    )
    lazy = LazyEmbeddingProvider(local_settings)
    assert lazy.embedding_fingerprint == local_fp

    monkeypatch.setattr(embedding_provider, "AsyncOpenAI", lambda **_kwargs: SimpleNamespace())
    openai_provider = OpenAIEmbeddingProvider(_settings(embedding_provider="openai"))
    assert openai_provider.embedding_fingerprint == openai_fp


@pytest.mark.asyncio
async def test_local_qwen_cache_reuses_instance_serializes_cold_start_and_bounds_concurrency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_lock = threading.Lock()
    state = {"inits": 0, "active": 0, "max_active": 0}
    init_models: list[str] = []

    class FakeEncoder:
        def __init__(self, model_name: str) -> None:
            time.sleep(0.02)
            with state_lock:
                state["inits"] += 1
                init_models.append(model_name)

        def encode(self, inputs: list[str], *, normalize_embeddings: bool) -> list[list[float]]:
            del normalize_embeddings
            with state_lock:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
            try:
                time.sleep(0.02)
                return [_vec(0.2) for _ in inputs]
            finally:
                with state_lock:
                    state["active"] -= 1

    monkeypatch.setattr(embedding_provider, "_load_sentence_transformer_class", lambda: FakeEncoder)
    clear_local_embedding_cache()
    try:
        settings = _settings(embedding_provider="qwen3_local")
        providers = await asyncio.gather(
            *[get_embedding_provider_async(settings) for _ in range(5)]
        )
        assert state["inits"] == 1
        assert len({id(p._encoder) for p in providers}) == 1  # type: ignore[attr-defined]

        # Concurrent inference across shared wrappers stays bounded to 1.
        await asyncio.gather(*[p.embed_texts(["hello"]) for p in providers[:3]])
        assert state["max_active"] == 1

        # Repeated query reuses cached encoder.
        reused = await get_embedding_provider_async(settings)
        assert reused._encoder is providers[0]._encoder  # type: ignore[attr-defined]
        assert state["inits"] == 1

        # Config change evicts prior encoder and loads the new model.
        updated = await get_embedding_provider_async(
            _settings(embedding_provider="qwen3_local", embedding_model="Qwen/Qwen3-Embedding-4B")
        )
        assert state["inits"] == 2
        assert init_models == [DEFAULT_QWEN3_EMBEDDING_MODEL, "Qwen/Qwen3-Embedding-4B"]
        assert updated._encoder is not providers[0]._encoder  # type: ignore[attr-defined]

        # Shutdown hook releases cached encoder so subsequent use reloads cleanly.
        await close_shared_embedding_providers()
        reloaded = await get_embedding_provider_async(settings)
        assert state["inits"] == 3
        assert reloaded._encoder is not providers[0]._encoder  # type: ignore[attr-defined]

        from app.main import create_app

        application = create_app(_settings())
        assert close_shared_embedding_providers in application.router.on_shutdown
    finally:
        clear_local_embedding_cache()


@pytest.mark.asyncio
async def test_local_qwen_cache_recovers_after_init_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = {"count": 0}

    class FlakyEncoder:
        def __init__(self, _model_name: str) -> None:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("transient download failure")

        def encode(self, inputs: list[str], *, normalize_embeddings: bool) -> list[list[float]]:
            del normalize_embeddings
            return [_vec(0.3) for _ in inputs]

    monkeypatch.setattr(
        embedding_provider, "_load_sentence_transformer_class", lambda: FlakyEncoder
    )
    clear_local_embedding_cache()
    try:
        settings = _settings(embedding_provider="qwen3_local")
        with pytest.raises(RuntimeError, match="transient download failure"):
            await get_embedding_provider_async(settings)

        first_ok = await get_embedding_provider_async(settings)
        second_ok = await get_embedding_provider_async(settings)
        assert attempts["count"] == 2
        assert first_ok._encoder is second_ok._encoder  # type: ignore[attr-defined]
    finally:
        clear_local_embedding_cache()
