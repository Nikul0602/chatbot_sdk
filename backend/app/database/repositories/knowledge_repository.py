"""Persistence and pgvector retrieval operations for bot knowledge bases."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KnowledgeChunk, KnowledgeDocument


@dataclass(frozen=True)
class ChunkInsertRecord:
    """Prepared chunk text, vector embedding, and source metadata ready for persistence."""

    chunk_index: int
    content: str
    embedding: list[float]
    metadata: dict[str, Any]


@dataclass(frozen=True)
class RetrievedChunkRow:
    """One vector search result returned strictly within one bot's knowledge base."""

    chunk: KnowledgeChunk
    filename: str
    source_format: str
    similarity: float


class KnowledgeRepository:
    """Read, write, and query bot-scoped knowledge documents and chunks."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def count_documents_for_bot(self, bot_id: UUID) -> int:
        """Return total number of knowledge documents indexed for one bot."""
        count = await self._session.scalar(
            select(func.count())
            .select_from(KnowledgeDocument)
            .where(KnowledgeDocument.bot_id == bot_id)
        )
        return int(count or 0)

    async def count_chunks_for_bot(
        self, bot_id: UUID, *, exclude_document_id: UUID | None = None
    ) -> int:
        """Return chunk count for one bot, optionally excluding a document being replaced."""
        filters = [KnowledgeChunk.bot_id == bot_id]
        if exclude_document_id is not None:
            filters.append(KnowledgeChunk.document_id != exclude_document_id)
        count = await self._session.scalar(
            select(func.count()).select_from(KnowledgeChunk).where(*filters)
        )
        return int(count or 0)

    async def has_indexed_chunks(self, bot_id: UUID) -> bool:
        """Return whether the bot currently has at least one indexed chunk."""
        chunk_id = await self._session.scalar(
            select(KnowledgeChunk.id).where(KnowledgeChunk.bot_id == bot_id).limit(1)
        )
        return chunk_id is not None

    async def list_indexed_embedding_identities(self, bot_id: UUID) -> list[tuple[str, str | None]]:
        """Return distinct (embedding_model, embedding_fingerprint) for indexed bot chunks."""
        statement = (
            select(
                KnowledgeDocument.embedding_model,
                KnowledgeDocument.embedding_fingerprint,
            )
            .join(KnowledgeChunk, KnowledgeChunk.document_id == KnowledgeDocument.id)
            .where(
                KnowledgeChunk.bot_id == bot_id,
                KnowledgeDocument.bot_id == bot_id,
            )
            .distinct()
        )
        result = await self._session.execute(statement)
        return [
            (str(model), str(fingerprint) if fingerprint is not None else None)
            for model, fingerprint in result.all()
        ]

    async def list_documents_for_bot(self, bot_id: UUID) -> list[KnowledgeDocument]:
        """Return all knowledge documents owned by one bot in deterministic order."""
        statement = (
            select(KnowledgeDocument)
            .where(KnowledgeDocument.bot_id == bot_id)
            .order_by(KnowledgeDocument.created_at.asc(), KnowledgeDocument.id.asc())
        )
        result = await self._session.scalars(statement)
        return list(result.all())

    async def get_document(self, bot_id: UUID, document_id: UUID) -> KnowledgeDocument | None:
        """Return a single document only when it belongs to the requested bot."""
        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.bot_id == bot_id,
        )
        return await self._session.scalar(statement)

    async def get_document_by_filename(
        self, bot_id: UUID, filename: str
    ) -> KnowledgeDocument | None:
        """Return a document matching (bot_id, filename) if present."""
        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.bot_id == bot_id,
            KnowledgeDocument.filename == filename,
        )
        return await self._session.scalar(statement)

    async def create_document_with_chunks(
        self,
        *,
        bot_id: UUID,
        filename: str,
        source_format: str,
        raw_content: str,
        content_sha256: str,
        embedding_model: str,
        embedding_fingerprint: str | None = None,
        metadata: dict[str, Any],
        chunks: list[ChunkInsertRecord],
    ) -> KnowledgeDocument:
        """Persist a new knowledge document and its chunks within the caller transaction."""
        document = KnowledgeDocument(
            bot_id=bot_id,
            filename=filename,
            source_format=source_format,
            raw_content=raw_content,
            content_sha256=content_sha256,
            embedding_model=embedding_model,
            embedding_fingerprint=embedding_fingerprint,
            document_metadata=metadata,
            chunk_count=len(chunks),
        )
        self._session.add(document)
        await self._session.flush()
        self._add_chunk_rows(bot_id=bot_id, document_id=document.id, chunks=chunks)
        await self._session.flush()
        return document

    async def replace_document_with_chunks(
        self,
        document: KnowledgeDocument,
        *,
        filename: str,
        source_format: str,
        raw_content: str,
        content_sha256: str,
        embedding_model: str,
        embedding_fingerprint: str | None = None,
        metadata: dict[str, Any],
        chunks: list[ChunkInsertRecord],
    ) -> KnowledgeDocument:
        """Replace an existing document's text, metadata, and indexed chunks atomically."""
        await self._session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.document_id == document.id,
                KnowledgeChunk.bot_id == document.bot_id,
            )
        )
        document.filename = filename
        document.source_format = source_format
        document.raw_content = raw_content
        document.content_sha256 = content_sha256
        document.embedding_model = embedding_model
        document.embedding_fingerprint = embedding_fingerprint
        document.document_metadata = metadata
        document.chunk_count = len(chunks)
        document.updated_at = datetime.now(UTC)
        await self._session.flush()
        self._add_chunk_rows(bot_id=document.bot_id, document_id=document.id, chunks=chunks)
        await self._session.flush()
        return document

    async def delete_document(self, bot_id: UUID, document_id: UUID) -> bool:
        """Delete one bot-scoped document (and its chunks via cascade); return whether found."""
        await self._session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.document_id == document_id,
                KnowledgeChunk.bot_id == bot_id,
            )
        )
        result = await self._session.execute(
            delete(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.bot_id == bot_id,
            )
        )
        rowcount = getattr(result, "rowcount", 0) or 0
        return rowcount > 0

    async def search_similar_chunks(
        self,
        bot_id: UUID,
        query_embedding: list[float],
        *,
        top_k: int,
        min_similarity: float,
        embedding_model: str | None = None,
        embedding_fingerprint: str | None = None,
    ) -> list[RetrievedChunkRow]:
        """Search cosine similarity strictly within one bot's compatible indexed chunks."""
        if top_k <= 0:
            return []

        # Enable pgvector iterative HNSW scanning so per-bot WHERE filters do not truncate top_k.
        await self._session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))

        distance = KnowledgeChunk.embedding.cosine_distance(query_embedding)
        similarity = (1.0 - distance).label("similarity")
        max_distance = 1.0 - min_similarity

        filters = [
            KnowledgeChunk.bot_id == bot_id,
            KnowledgeDocument.bot_id == bot_id,
            distance <= max_distance,
        ]
        if embedding_fingerprint and embedding_model:
            filters.append(
                or_(
                    KnowledgeDocument.embedding_fingerprint == embedding_fingerprint,
                    and_(
                        KnowledgeDocument.embedding_fingerprint.is_(None),
                        KnowledgeDocument.embedding_model == embedding_model,
                    ),
                )
            )
        elif embedding_fingerprint:
            filters.append(KnowledgeDocument.embedding_fingerprint == embedding_fingerprint)
        elif embedding_model:
            filters.append(KnowledgeDocument.embedding_model == embedding_model)

        statement = (
            select(
                KnowledgeChunk,
                KnowledgeDocument.filename,
                KnowledgeDocument.source_format,
                similarity,
            )
            .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
            .where(*filters)
            .order_by(distance.asc(), KnowledgeChunk.chunk_index.asc())
            .limit(top_k)
        )
        result = await self._session.execute(statement)
        rows = cast(Sequence[tuple[KnowledgeChunk, str, str, float]], result.all())
        return [
            RetrievedChunkRow(
                chunk=chunk,
                filename=filename,
                source_format=source_format,
                similarity=float(sim),
            )
            for chunk, filename, source_format, sim in rows
        ]

    def _add_chunk_rows(
        self,
        *,
        bot_id: UUID,
        document_id: UUID,
        chunks: list[ChunkInsertRecord],
    ) -> None:
        for item in chunks:
            self._session.add(
                KnowledgeChunk(
                    document_id=document_id,
                    bot_id=bot_id,
                    chunk_index=item.chunk_index,
                    content=item.content,
                    embedding=item.embedding,
                    chunk_metadata=item.metadata,
                )
            )
