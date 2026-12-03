"""Embedding provider contracts and implementations for knowledge indexing and retrieval."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from importlib import import_module
from typing import Any, Literal, Protocol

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
_QWEN3_QUERY_INSTRUCTION = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: "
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


def _load_sentence_transformer_class() -> type[Any]:
    try:
        module = import_module("sentence_transformers")
        return getattr(module, "SentenceTransformer")  # type: ignore[no-any-return]
    except (ImportError, AttributeError) as exc:
        raise AIProviderConfigurationError(
            "Local Qwen3 embeddings require the optional [local-embeddings] dependency."
        ) from exc


class OpenAIEmbeddingProvider:
    """Compute embeddings via OpenAI's embeddings API with MRL 1024-d truncation."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        self._dimensions = _validate_dimensions(provider_settings)
        model = (provider_settings.embedding_model or DEFAULT_OPENAI_EMBEDDING_MODEL).strip()
        api_key, self._model = require_provider_config(
            provider_settings.openai_api_key,
            model,
            "OpenAI",
        )
        self._client = AsyncOpenAI(api_key=api_key)

    @property
    def model_name(self) -> str:
        return self._model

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
        model = (provider_settings.embedding_model or DEFAULT_GEMINI_EMBEDDING_MODEL).strip()
        api_key, self._model = require_provider_config(
            provider_settings.gemini_api_key,
            model,
            "Gemini",
        )
        self._client = genai.Client(api_key=api_key)

    @property
    def model_name(self) -> str:
        return self._model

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
        self._model = (provider_settings.embedding_model or DEFAULT_QWEN3_EMBEDDING_MODEL).strip()
        api_key = (
            provider_settings.embedding_api_key.get_secret_value().strip()
            if provider_settings.embedding_api_key is not None
            else ""
        )
        self._client = AsyncOpenAI(api_key=api_key or "not-required", base_url=base_url)

    @property
    def model_name(self) -> str:
        return self._model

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
        except Exception:
            raise AIProviderError("Embedding provider request failed.") from None

        return _validate_vectors(
            vectors, expected_count=len(texts), expected_dimensions=self._dimensions
        )

    async def aclose(self) -> None:
        await self._client.close()


class Qwen3LocalEmbeddingProvider:
    """Compute embeddings in-process using Qwen3-Embedding via sentence-transformers."""

    def __init__(self, settings: Settings | None = None) -> None:
        provider_settings = get_provider_settings(settings)
        self._dimensions = _validate_dimensions(provider_settings)
        self._model = (provider_settings.embedding_model or DEFAULT_QWEN3_EMBEDDING_MODEL).strip()
        encoder_cls = _load_sentence_transformer_class()
        self._encoder = encoder_cls(self._model)

    @property
    def model_name(self) -> str:
        return self._model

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
            vectors = await asyncio.to_thread(self._encode_sync, inputs)
        except AIProviderError:
            raise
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
    builder = _PROVIDER_BUILDERS[provider_key]
    return builder(provider_settings)  # type: ignore[no-any-return]
