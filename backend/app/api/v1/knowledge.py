"""Protected operator HTTP endpoints for managing bot-scoped knowledge bases."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile
from starlette.types import Message

from app.api.dependencies import get_operator_user
from app.core.config import Settings, get_settings
from app.database.session import get_session
from app.integrations.embedding_provider import (
    DEFAULT_GEMINI_EMBEDDING_MODEL,
    DEFAULT_OPENAI_EMBEDDING_MODEL,
    DEFAULT_QWEN3_EMBEDDING_MODEL,
    EmbeddingProvider,
    EmbeddingTaskType,
    create_embedding_provider,
)
from app.models.user import User
from app.schemas.knowledge import (
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
    KnowledgeReindexResponse,
)
from app.services.knowledge_chunking import KnowledgeValidationError
from app.services.knowledge_service import (
    KnowledgeBotNotFoundError,
    KnowledgeDocumentConflictError,
    KnowledgeDocumentNotFoundError,
    KnowledgeLimitExceededError,
    KnowledgeService,
    parse_metadata_json,
)

router = APIRouter(prefix="/bots/{bot_id}/knowledge", tags=["knowledge"])


class _LazyEmbeddingProvider:
    """Resolve the configured model for no-op checks without loading an encoder."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider: EmbeddingProvider | None = None

    @property
    def model_name(self) -> str:
        if self.provider is not None:
            return self.provider.model_name
        defaults = {
            "openai": DEFAULT_OPENAI_EMBEDDING_MODEL,
            "gemini": DEFAULT_GEMINI_EMBEDDING_MODEL,
            "openai_compatible": DEFAULT_QWEN3_EMBEDDING_MODEL,
            "qwen3_local": DEFAULT_QWEN3_EMBEDDING_MODEL,
        }
        configured = (self.settings.embedding_model or "").strip()
        return (
            configured
            or defaults.get(self.settings.embedding_provider or "", "")
        ).strip()

    async def embed_texts(
        self, texts: Sequence[str], *, task_type: EmbeddingTaskType = "document"
    ) -> list[list[float]]:
        if self.provider is None:
            if self.settings.embedding_provider == "qwen3_local":
                self.provider = await asyncio.to_thread(create_embedding_provider, self.settings)
            else:
                self.provider = create_embedding_provider(self.settings)
        return await self.provider.embed_texts(texts, task_type=task_type)

    async def aclose(self) -> None:
        if self.provider is not None:
            await self.provider.aclose()


async def get_embedding_provider() -> AsyncGenerator[EmbeddingProvider, None]:
    """Yield the configured embedding provider and release its client after the request."""
    provider = _LazyEmbeddingProvider(get_settings())
    try:
        yield provider
    finally:
        await provider.aclose()


_MULTIPART_MARGIN = 64 * 1024
_UPLOAD_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "metadata": {"type": "string"},
                    },
                }
            }
        },
    }
}


async def _read_bounded_upload(
    request: Request, *, max_bytes: int
) -> tuple[str, bytes, str | None]:
    # A FastAPI File/Form parameter would parse the body before operator authentication.
    remaining = max_bytes + _MULTIPART_MARGIN
    try:
        content_length = int(request.headers.get("content-length", "0"))
    except ValueError:
        raise HTTPException(400, "Invalid content length.") from None
    if content_length < 0:
        raise HTTPException(400, "Invalid content length.")
    if content_length > remaining:
        raise HTTPException(413, "Knowledge upload is too large.")

    async def receive() -> Message:
        nonlocal remaining
        message = await request.receive()
        remaining -= len(message.get("body", b""))
        if remaining < 0:
            raise HTTPException(413, "Knowledge upload is too large.")
        return message

    bounded = Request(request.scope, receive)
    async with bounded.form(max_files=1, max_fields=1, max_part_size=_MULTIPART_MARGIN) as form:
        upload = form.get("file")
        metadata = form.get("metadata")
        if not isinstance(upload, UploadFile) or (
            metadata is not None and not isinstance(metadata, str)
        ):
            raise HTTPException(422, "Invalid knowledge upload.")
        filename = upload.filename or ""
        raw_bytes = await upload.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Knowledge document exceeds the maximum allowed size.",
        )
    return filename, raw_bytes, metadata


@router.get("/documents", response_model=KnowledgeDocumentListResponse)
async def list_knowledge_documents(
    bot_id: UUID,
    operator: Annotated[User, Depends(get_operator_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> KnowledgeDocumentListResponse:
    """List all knowledge documents belonging to one operator-owned bot."""
    service = KnowledgeService(get_settings())
    try:
        docs = await service.list_documents(session, bot_id, owner_id=operator.id)
    except KnowledgeBotNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found."
        ) from None
    return KnowledgeDocumentListResponse(
        bot_id=bot_id,
        documents=[KnowledgeDocumentResponse.model_validate(doc) for doc in docs],
    )


@router.post(
    "/documents",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=_UPLOAD_SCHEMA,
)
async def upload_knowledge_document(
    bot_id: UUID,
    operator: Annotated[User, Depends(get_operator_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    request: Request,
) -> KnowledgeDocumentResponse:
    """Ingest, validate, embed, and store a knowledge document for one bot."""
    settings = get_settings()
    filename, raw_bytes, metadata = await _read_bounded_upload(
        request, max_bytes=settings.kb_max_document_bytes
    )
    try:
        parsed_metadata = parse_metadata_json(metadata)
        document = await KnowledgeService(settings).create_document(
            session,
            bot_id,
            filename,
            raw_bytes,
            embedding_provider,
            metadata=parsed_metadata,
            owner_id=operator.id,
        )
    except KnowledgeBotNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found."
        ) from None
    except KnowledgeDocumentConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A knowledge document with this filename already exists for this bot.",
        ) from None
    except (KnowledgeValidationError, KnowledgeLimitExceededError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid knowledge document or knowledge-base limit exceeded.",
        ) from None
    return KnowledgeDocumentResponse.model_validate(document)


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentResponse)
async def get_knowledge_document(
    bot_id: UUID,
    document_id: UUID,
    operator: Annotated[User, Depends(get_operator_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> KnowledgeDocumentResponse:
    """Return metadata for a single bot-scoped knowledge document."""
    service = KnowledgeService(get_settings())
    try:
        document = await service.get_document(session, bot_id, document_id, owner_id=operator.id)
    except (KnowledgeBotNotFoundError, KnowledgeDocumentNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge resource not found."
        ) from None
    return KnowledgeDocumentResponse.model_validate(document)


@router.put(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentResponse,
    openapi_extra=_UPLOAD_SCHEMA,
)
async def replace_knowledge_document(
    bot_id: UUID,
    document_id: UUID,
    operator: Annotated[User, Depends(get_operator_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    request: Request,
) -> KnowledgeDocumentResponse:
    """Replace an existing bot knowledge document, preserving prior chunks on failure."""
    settings = get_settings()
    filename, raw_bytes, metadata = await _read_bounded_upload(
        request, max_bytes=settings.kb_max_document_bytes
    )
    try:
        parsed_metadata = parse_metadata_json(metadata)
        document = await KnowledgeService(settings).update_document(
            session,
            bot_id,
            document_id,
            filename,
            raw_bytes,
            embedding_provider,
            metadata=parsed_metadata,
            owner_id=operator.id,
        )
    except (KnowledgeBotNotFoundError, KnowledgeDocumentNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge resource not found."
        ) from None
    except KnowledgeDocumentConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document changed or filename already in use.",
        ) from None
    except (KnowledgeValidationError, KnowledgeLimitExceededError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid knowledge document or knowledge-base limit exceeded.",
        ) from None
    return KnowledgeDocumentResponse.model_validate(document)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_document(
    bot_id: UUID,
    document_id: UUID,
    operator: Annotated[User, Depends(get_operator_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Delete one bot-scoped knowledge document and cascade its indexed chunks."""
    try:
        await KnowledgeService(get_settings()).delete_document(
            session, bot_id, document_id, owner_id=operator.id
        )
    except (KnowledgeBotNotFoundError, KnowledgeDocumentNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge resource not found."
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/reindex", response_model=KnowledgeReindexResponse)
async def reindex_bot_knowledge(
    bot_id: UUID,
    operator: Annotated[User, Depends(get_operator_user)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> KnowledgeReindexResponse:
    """Re-chunk and re-embed all stored documents for one operator-owned bot."""
    try:
        return await KnowledgeService(get_settings()).reindex_bot(
            bot_id,
            embedding_provider,
            owner_id=operator.id,
        )
    except KnowledgeBotNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found."
        ) from None
