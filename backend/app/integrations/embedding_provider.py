"""Embedding provider contracts and implementations for knowledge indexing and retrieval."""

from __future__ import annotations

import asyncio
import hashlib
import json
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import import_module
from typing import Any, Literal, Protocol
from weakref import WeakKeyDictionary

from google import genai
from google.genai import types
from openai import AsyncOpenAI

from app.core.config import Settings
from app.integrations.ai_provider import (
    AIProviderConfigurationError,
    AIProviderError,
    get_provider_settings,
    require_provider_config,
)
from app.models.knowledge import EMBEDDING_DIMENSIONS

EmbeddingTaskType = Literal["document", "query"]

DEFAULT_OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_QWEN3_EMBEDDING_MODEL = "Qwen/Qwen3-Embedding-0.6B"
EMBEDDING_REQUEST_TIMEOUT_SECONDS = 30.0
LOCAL_EMBEDDING_MAX_CONCURRENCY = 1
_QWEN3_QUERY_INSTRUCTION = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: "
)
_DEFAULT_MODELS_BY_PROVIDER: dict[str, str] = {
    "openai": DEFAULT_OPENAI_EMBEDDING_MODEL,
    "gemini": DEFAULT_GEMINI_EMBEDDING_MODEL,
    "openai_compatible": DEFAULT_QWEN3_EMBEDDING_MODEL,
    "qwen3_local": DEFAULT_QWEN3_EMBEDDING_MODEL,
}


@dataclass(frozen=True)
class _SharedLocalEncoderEntry:
    cache_key: tuple[str, int]
    encoder: Any


_local_cache_lock = threading.Lock()
_cached_local_entry: _SharedLocalEncoderEntry | None = None
_loop_init_locks: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()
_loop_inference_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    WeakKeyDictionary()
)


class EmbeddingProvider(Protocol):
    """Normalized asynchronous embedding contract shared across backends."""

    @property
    def model_name(self) -> str:
        """Return the identifier of the embedding model producing vectors."""

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        task_type: EmbeddingTaskType = "document",
    ) -> list[list[float]]:
        """Return 1024-dimensional float embeddings aligned one-to-one with inputs."""

    async def aclose(self) -> None:
        """Release reusable client resources if any."""


def _validate_dimensions(settings: Settings) -> int:
    if settings.embedding_dimensions != EMBEDDING_DIMENSIONS:
        raise AIProviderConfigurationError(
            f"EMBEDDING_DIMENSIONS must be {EMBEDDING_DIMENSIONS} for pgvector storage."
        )
    return settings.embedding_dimensions


def _validate_vectors(
    vectors: Sequence[Sequence[float]],
    *,
    expected_count: int,
    expected_dimensions: int,
) -> list[list[float]]:
    if len(vectors) != expected_count:
        raise AIProviderError("Embedding provider returned an unexpected number of vectors.")

    normalized: list[list[float]] = []
    for vector in vectors:
        if len(vector) != expected_dimensions:
            raise AIProviderError("Embedding provider returned vectors with unexpected dimensions.")
        normalized.append([float(value) for value in vector])
    return normalized


def _format_qwen_inputs(
    texts: Sequence[str],
    *,
    model: str,
    task_type: EmbeddingTaskType,
    force_qwen: bool = False,
) -> list[str]:
    if task_type == "query" and (force_qwen or "qwen3" in model.casefold()):
        return [f"{_QWEN3_QUERY_INSTRUCTION}{text}" for text in texts]
    return list(texts)


def _resolve_embedding_model(configured: str | None, default: str) -> str:
    """Strip configured model name and fall back to default when blank."""
    return (configured or "").strip() or default


def compute_embedding_fingerprint(provider: str, model: str, dimensions: int) -> str:
    """Compute a deterministic SHA-256 fingerprint for an embedding vector space."""
    if provider == "qwen3_local":
        query_framing = "qwen3-instruct-v1"
        normalized: bool | None = True
    elif provider == "openai_compatible" and "qwen3" in model.casefold():
        query_framing = "qwen3-instruct-v1"
        normalized = None
    elif provider == "gemini":
        query_framing = "gemini-retrieval-task-v1"
        normalized = None
    else:
        query_framing = "none"
        normalized = None

    payload = json.dumps(
        {
            "dimensions": dimensions,
            "model": model,
            "normalized": normalized,
            "provider": provider,
            "query_framing": query_framing,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def resolve_settings_embedding_identity(settings: Settings) -> tuple[str | None, str | None]:
    """Return (model_name, fingerprint) from settings without constructing a provider."""
    provider_key = settings.embedding_provider
    if provider_key is None or provider_key not in _DEFAULT_MODELS_BY_PROVIDER:
        return None, None
    model = _resolve_embedding_model(
        settings.embedding_model,
        _DEFAULT_MODELS_BY_PROVIDER[provider_key],
    )
    fingerprint = compute_embedding_fingerprint(
        provider_key,
        model,
        settings.embedding_dimensions,
    )
    return model, fingerprint


def get_embedding_fingerprint(provider: EmbeddingProvider) -> str | None:
    """Read an embedding provider's configuration fingerprint when exposed."""
    value = getattr(provider, "embedding_fingerprint", None)
    return value if isinstance(value, str) and value else None


def _get_loop_init_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _loop_init_locks.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _loop_init_locks[loop] = lock
    return lock


def _get_loop_inference_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    semaphore = _loop_inference_semaphores.get(loop)
    if semaphore is None:
        semaphore = asyncio.Semaphore(LOCAL_EMBEDDING_MAX_CONCURRENCY)
        _loop_inference_semaphores[loop] = semaphore
    return semaphore


def _get_or_load_local_encoder(model: str, dimensions: int) -> Any:
    """Cache one local SentenceTransformer encoder per process and (model, dimensions)."""
    # Each API worker process maintains its own model instance; size deployment RAM per worker.
    global _cached_local_entry
    cache_key = (model, dimensions)
    with _local_cache_lock:
        if _cached_local_entry is not None and _cached_local_entry.cache_key == cache_key:
            return _cached_local_entry.encoder
        encoder_cls = _load_sentence_transformer_class()
        encoder = encoder_cls(model)
        _cached_local_entry = _SharedLocalEncoderEntry(cache_key=cache_key, encoder=encoder)
        return encoder


def clear_local_embedding_cache() -> None:
    """Clear the process-local cached Qwen3 encoder reference for shutdown or reset."""
    global _cached_local_entry
    with _local_cache_lock:
        _cached_local_entry = None


async def close_shared_embedding_providers() -> None:
    """Application shutdown hook releasing shared local embedding model references."""
    clear_local_embedding_cache()


async def get_embedding_provider_async(
    settings: Settings,
    *,
    provider_factory: Callable[[Settings], EmbeddingProvider] | None = None,
) -> EmbeddingProvider:
    """Instantiate an embedding provider, serializing off-loop local Qwen3 initialization."""
    factory = provider_factory or create_embedding_provider
    if settings.embedding_provider == "qwen3_local":
        async with _get_loop_init_lock():
            return await asyncio.to_thread(factory, settings)
    return factory(settings)


def _load_sentence_transformer_class() -> type[Any]:
    try:
        module = import_module("sentence_transformers")
        return module.SentenceTransformer  # type: ignore[no-any-return]
    except (ImportError, AttributeError) as exc:
        raise AIProviderConfigurationError(
            "Local Qwen3 embeddings require the optional [local-embeddings] dependency."
        ) from exc


class OpenAIEmbeddingProvider:
    """Compute embeddings via OpenAI's embeddings API with MRL 1024-d truncation."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        self._dimensions = _validate_dimensions(provider_settings)
        model = _resolve_embedding_model(
            provider_settings.embedding_model,
            DEFAULT_OPENAI_EMBEDDING_MODEL,
        )
        api_key, self._model = require_provider_config(
            provider_settings.openai_api_key,
            model,
            "OpenAI",
        )
        self._client = AsyncOpenAI(
            api_key=api_key,
            timeout=EMBEDDING_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )
        self._fingerprint = compute_embedding_fingerprint("openai", self._model, self._dimensions)

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def embedding_fingerprint(self) -> str:
        return self._fingerprint

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        task_type: EmbeddingTaskType = "document",
    ) -> list[list[float]]:
        del task_type
        if not texts:
            return []
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=list(texts),
                dimensions=self._dimensions,
            )
            vectors = [item.embedding for item in response.data]
        except AIProviderError:
            raise
        except TimeoutError:
            raise AIProviderError("Embedding provider request timed out.") from None
        except Exception:
            raise AIProviderError("Embedding provider request failed.") from None

        return _validate_vectors(
            vectors, expected_count=len(texts), expected_dimensions=self._dimensions
        )

    async def aclose(self) -> None:
        await self._client.close()


class GeminiEmbeddingProvider:
    """Compute embeddings via Google GenAI with output_dimensionality=1024."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        self._dimensions = _validate_dimensions(provider_settings)
        model = _resolve_embedding_model(
            provider_settings.embedding_model,
            DEFAULT_GEMINI_EMBEDDING_MODEL,
        )
        api_key, self._model = require_provider_config(
            provider_settings.gemini_api_key,
            model,
            "Gemini",
        )
        http_options = types.HttpOptions(
            timeout=int(EMBEDDING_REQUEST_TIMEOUT_SECONDS * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        self._client = genai.Client(api_key=api_key, http_options=http_options)
        self._fingerprint = compute_embedding_fingerprint("gemini", self._model, self._dimensions)

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def embedding_fingerprint(self) -> str:
        return self._fingerprint

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        task_type: EmbeddingTaskType = "document",
    ) -> list[list[float]]:
        if not texts:
            return []
        gemini_task = "RETRIEVAL_QUERY" if task_type == "query" else "RETRIEVAL_DOCUMENT"
        config = types.EmbedContentConfig(
            output_dimensionality=self._dimensions,
            task_type=gemini_task,
        )
        try:
            response = await self._client.aio.models.embed_content(
                model=self._model,
                contents=list(texts),
                config=config,
            )
            embeddings = response.embeddings or []
            vectors = [list(item.values or []) for item in embeddings]
        except AIProviderError:
            raise
        except TimeoutError:
            raise AIProviderError("Embedding provider request timed out.") from None
        except Exception:
            raise AIProviderError("Embedding provider request failed.") from None

        return _validate_vectors(
            vectors, expected_count=len(texts), expected_dimensions=self._dimensions
        )

    async def aclose(self) -> None:
        await self._client.aio.aclose()


class OpenAICompatibleEmbeddingProvider:
    """Compute embeddings via a self-hosted OpenAI-compatible server (Ollama/vLLM/TEI)."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        self._dimensions = _validate_dimensions(provider_settings)
        base_url = (provider_settings.embedding_base_url or "").strip()
        if not base_url:
            raise AIProviderConfigurationError(
                "EMBEDDING_BASE_URL is required for openai_compatible embeddings."
            )
        self._model = _resolve_embedding_model(
            provider_settings.embedding_model,
            DEFAULT_QWEN3_EMBEDDING_MODEL,
        )
        api_key = (
            provider_settings.embedding_api_key.get_secret_value().strip()
            if provider_settings.embedding_api_key is not None
            else ""
        )
        self._client = AsyncOpenAI(
            api_key=api_key or "not-required",
            base_url=base_url,
            timeout=EMBEDDING_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )
        self._fingerprint = compute_embedding_fingerprint(
            "openai_compatible", self._model, self._dimensions
        )

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def embedding_fingerprint(self) -> str:
        return self._fingerprint

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        task_type: EmbeddingTaskType = "document",
    ) -> list[list[float]]:
        if not texts:
            return []
        inputs = _format_qwen_inputs(texts, model=self._model, task_type=task_type)
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=inputs,
                dimensions=self._dimensions,
            )
            vectors = [item.embedding for item in response.data]
        except AIProviderError:
            raise
        except TimeoutError:
            raise AIProviderError("Embedding provider request timed out.") from None
        except Exception:
            raise AIProviderError("Embedding provider request failed.") from None

        return _validate_vectors(
            vectors, expected_count=len(texts), expected_dimensions=self._dimensions
        )

    async def aclose(self) -> None:
        await self._client.close()


class Qwen3LocalEmbeddingProvider:
    """Compute embeddings in-process using Qwen3-Embedding via sentence-transformers."""

    def __init__(self, settings: Settings | None = None, *, _encoder: Any | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        self._dimensions = _validate_dimensions(provider_settings)
        self._model = _resolve_embedding_model(
            provider_settings.embedding_model,
            DEFAULT_QWEN3_EMBEDDING_MODEL,
        )
        self._fingerprint = compute_embedding_fingerprint(
            "qwen3_local", self._model, self._dimensions
        )
        if _encoder is not None:
            self._encoder = _encoder
        else:
            encoder_cls = _load_sentence_transformer_class()
            self._encoder = encoder_cls(self._model)

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def embedding_fingerprint(self) -> str:
        return self._fingerprint

    def _encode_sync(self, inputs: list[str]) -> list[list[float]]:
        encoded = self._encoder.encode(inputs, normalize_embeddings=True)
        if hasattr(encoded, "tolist"):
            return [[float(v) for v in row] for row in encoded.tolist()]
        return [[float(v) for v in row] for row in encoded]

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        task_type: EmbeddingTaskType = "document",
    ) -> list[list[float]]:
        if not texts:
            return []
        inputs = _format_qwen_inputs(
            texts,
            model=self._model,
            task_type=task_type,
            force_qwen=True,
        )
        try:
            async with _get_loop_inference_semaphore():
                vectors = await asyncio.to_thread(self._encode_sync, inputs)
        except AIProviderError:
            raise
        except TimeoutError:
            raise AIProviderError("Embedding provider request timed out.") from None
        except Exception:
            raise AIProviderError("Embedding provider request failed.") from None

        return _validate_vectors(
            vectors, expected_count=len(texts), expected_dimensions=self._dimensions
        )

    async def aclose(self) -> None:
        return None


_PROVIDER_BUILDERS: dict[str, type[Any]] = {
    "openai": OpenAIEmbeddingProvider,
    "gemini": GeminiEmbeddingProvider,
    "qwen3_local": Qwen3LocalEmbeddingProvider,
    "openai_compatible": OpenAICompatibleEmbeddingProvider,
}


def create_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Instantiate the configured EmbeddingProvider or raise a safe configuration error."""
    provider_settings = get_provider_settings(settings)
    provider_key = provider_settings.embedding_provider
    if provider_key is None or provider_key not in _PROVIDER_BUILDERS:
        raise AIProviderConfigurationError("EMBEDDING_PROVIDER is not configured.")
    if provider_key == "qwen3_local":
        dimensions = _validate_dimensions(provider_settings)
        model = _resolve_embedding_model(
            provider_settings.embedding_model,
            DEFAULT_QWEN3_EMBEDDING_MODEL,
        )
        encoder = _get_or_load_local_encoder(model, dimensions)
        return Qwen3LocalEmbeddingProvider(provider_settings, _encoder=encoder)
    builder = _PROVIDER_BUILDERS[provider_key]
    return builder(provider_settings)  # type: ignore[no-any-return]


class LazyEmbeddingProvider:
    """Resolve the configured embedding model lazily without initializing eagerly."""

    def __init__(
        self,
        settings: Settings,
        *,
        provider_factory: Callable[[Settings], EmbeddingProvider] = create_embedding_provider,
    ) -> None:
        self.settings = settings
        self._provider_factory = provider_factory
        self.provider: EmbeddingProvider | None = None

    @property
    def model_name(self) -> str:
        if self.provider is not None:
            return self.provider.model_name
        configured = (self.settings.embedding_model or "").strip()
        return (
            configured
            or _DEFAULT_MODELS_BY_PROVIDER.get(self.settings.embedding_provider or "", "")
        ).strip()

    @property
    def embedding_fingerprint(self) -> str | None:
        if self.provider is not None:
            return get_embedding_fingerprint(self.provider)
        _model, fingerprint = resolve_settings_embedding_identity(self.settings)
        return fingerprint

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        task_type: EmbeddingTaskType = "document",
    ) -> list[list[float]]:
        if self.provider is None:
            self.provider = await get_embedding_provider_async(
                self.settings,
                provider_factory=self._provider_factory,
            )
        return await self.provider.embed_texts(texts, task_type=task_type)

    async def aclose(self) -> None:
        if self.provider is not None:
            provider = self.provider
            self.provider = None
            await provider.aclose()
