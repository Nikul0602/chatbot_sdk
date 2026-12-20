"""Bot-scoped knowledge ingestion, update, deletion, reindex, and retrieval service."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.database.repositories.knowledge_repository import (
    ChunkInsertRecord,
    KnowledgeRepository,
    RetrievedChunkRow,
)
from app.database.session import get_session_factory
from app.integrations.ai_provider import AIProviderError
from app.integrations.embedding_provider import (
    EMBEDDING_REQUEST_TIMEOUT_SECONDS,
    EmbeddingProvider,
    create_embedding_provider,
    get_embedding_fingerprint,
    get_embedding_provider_async,
    resolve_settings_embedding_identity,
)
from app.models.bot import Bot
from app.models.knowledge import KnowledgeDocument
from app.schemas.knowledge import (
    KnowledgeChunkMatch,
    KnowledgeReindexItemResult,
    KnowledgeReindexResponse,
    KnowledgeRetrievalResult,
    KnowledgeSourceFormat,
)
from app.services.knowledge_chunking import (
    ChunkDraft,
    KnowledgeValidationError,
    chunk_normalized_content,
    parse_and_chunk_bytes,
)

_EMBEDDING_BATCH_SIZE = 64
EMBEDDING_INGESTION_DEADLINE_SECONDS = 120.0


class KnowledgeBotNotFoundError(LookupError):
    """Raised when the requested bot does not exist or is not owned by the operator."""


class KnowledgeDocumentNotFoundError(LookupError):
    """Raised when the requested knowledge document does not exist for the bot."""


class KnowledgeDocumentConflictError(Exception):
    """Raised when creating a document whose filename already exists on that bot."""


class KnowledgeLimitExceededError(Exception):
    """Raised when a document or bot exceeds configured knowledge-base limits."""


class EmbeddingModelMismatchError(AIProviderError):
    """Raised when indexed KB vectors do not match the active embedding configuration."""


def _assert_embedding_compatible(
    identities: list[tuple[str, str | None]],
    *,
    active_model: str | None,
    active_fingerprint: str | None,
) -> None:
    """Fail closed when indexed documents mix or mismatch the active embedding space."""
    for doc_model, doc_fingerprint in identities:
        if active_fingerprint is not None:
            if doc_fingerprint is not None:
                compatible = doc_fingerprint == active_fingerprint
            else:
                compatible = active_model is not None and doc_model == active_model
        elif active_model:
            compatible = doc_model == active_model
        else:
            compatible = True
        if not compatible:
            raise EmbeddingModelMismatchError(
                "Knowledge base embeddings do not match the active embedding configuration. "
                "Reindex this bot's knowledge base."
            )


async def _require_bot(
    session: AsyncSession,
    bot_id: UUID,
    *,
    owner_id: UUID | None = None,
) -> Bot:
    filters = [Bot.id == bot_id]
    if owner_id is not None:
        filters.append(Bot.owner_id == owner_id)
    bot = await session.scalar(select(Bot).where(*filters))
    if bot is None:
        raise KnowledgeBotNotFoundError("Bot not found.")
    return bot


async def _lock_bot(session: AsyncSession, bot_id: UUID, owner_id: UUID | None) -> None:
    """Serialize knowledge writes for this bot, after any provider work."""
    statement = select(Bot.id).where(Bot.id == bot_id)
    if owner_id is not None:
        statement = statement.where(Bot.owner_id == owner_id)
    if await session.scalar(statement.with_for_update()) is None:
        raise KnowledgeBotNotFoundError("Bot not found.")


def _translate_filename_conflict(exc: IntegrityError) -> None:
    diag = getattr(exc.orig, "diag", None)
    if getattr(diag, "constraint_name", None) == "uq_knowledge_documents_bot_filename":
        raise KnowledgeDocumentConflictError("Filename already in use.") from exc


async def _embed_chunks_before_write(
    provider: EmbeddingProvider,
    chunks: list[ChunkDraft],
    *,
    deadline_seconds: float = EMBEDDING_INGESTION_DEADLINE_SECONDS,
) -> list[ChunkInsertRecord]:
    texts = [chunk.content for chunk in chunks]
    vectors: list[list[float]] = []
    try:
        async with asyncio.timeout(deadline_seconds):
            for start in range(0, len(texts), _EMBEDDING_BATCH_SIZE):
                batch = texts[start : start + _EMBEDDING_BATCH_SIZE]
                batch_vectors = await provider.embed_texts(batch, task_type="document")
                vectors.extend(batch_vectors)
    except TimeoutError:
        raise AIProviderError("Embedding ingestion timed out.") from None

    if len(vectors) != len(chunks):
        raise AIProviderError("Embedding provider returned an unexpected vector count.")

    return [
        ChunkInsertRecord(
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            embedding=vector,
            metadata=chunk.metadata,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]


def _normalize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    return dict(metadata) if metadata is not None else {}


def _format_chunk_header(match: KnowledgeChunkMatch) -> str:
    parts = [f"Source: {match.filename}"]
    if "heading_breadcrumb" in match.metadata:
        parts.append(f"Section: {match.metadata['heading_breadcrumb']}")
    if "page_number" in match.metadata:
        parts.append(f"Page: {match.metadata['page_number']}")
    return f"[{' | '.join(parts)}]"


def _format_retrieval_context(
    rows: list[RetrievedChunkRow],
    *,
    max_context_chars: int,
) -> tuple[list[KnowledgeChunkMatch], str | None]:
    selected: list[KnowledgeChunkMatch] = []
    sections: list[str] = []
    total_chars = 0

    for row in rows:
        match = KnowledgeChunkMatch(
            chunk_id=row.chunk.id,
            document_id=row.chunk.document_id,
            bot_id=row.chunk.bot_id,
            filename=row.filename,
            source_format=row.source_format,  # type: ignore[arg-type]
            chunk_index=row.chunk.chunk_index,
            content=row.chunk.content,
            similarity=row.similarity,
            metadata=dict(row.chunk.chunk_metadata),
        )
        block = f"{_format_chunk_header(match)}\n{match.content}"
        sep_len = 2 if sections else 0
        if total_chars + sep_len + len(block) > max_context_chars:
            if not sections:
                available = max_context_chars
                if available <= 0:
                    break
                sections.append(block[:available])
                selected.append(match)
            break

        sections.append(block)
        selected.append(match)
        total_chars += sep_len + len(block)

    formatted = "\n\n".join(sections) if sections else None
    return selected, formatted


class KnowledgeService:
    """Coordinate validation, embeddings, persistence, and retrieval for bot KBs."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    async def _check_capacity(
        self,
        repo: KnowledgeRepository,
        bot_id: UUID,
        new_chunks: int,
        *,
        replacing: UUID | None = None,
    ) -> None:
        if replacing is None:
            if (
                await repo.count_documents_for_bot(bot_id)
                >= self._settings.kb_max_documents_per_bot
            ):
                raise KnowledgeLimitExceededError(
                    f"Bot has the maximum of {self._settings.kb_max_documents_per_bot} documents."
                )
        current = await repo.count_chunks_for_bot(bot_id, exclude_document_id=replacing)
        if current + new_chunks > self._settings.kb_max_chunks_per_bot:
            raise KnowledgeLimitExceededError(
                f"Would exceed the {self._settings.kb_max_chunks_per_bot}-chunk limit."
            )

    async def list_documents(
        self,
        session: AsyncSession,
        bot_id: UUID,
        *,
        owner_id: UUID | None = None,
    ) -> list[KnowledgeDocument]:
        """List all knowledge documents owned by one bot."""
        await _require_bot(session, bot_id, owner_id=owner_id)
        return await KnowledgeRepository(session).list_documents_for_bot(bot_id)

    async def get_document(
        self,
        session: AsyncSession,
        bot_id: UUID,
        document_id: UUID,
        *,
        owner_id: UUID | None = None,
    ) -> KnowledgeDocument:
        """Return one knowledge document strictly scoped to its bot."""
        await _require_bot(session, bot_id, owner_id=owner_id)
        doc = await KnowledgeRepository(session).get_document(bot_id, document_id)
        if doc is None:
            raise KnowledgeDocumentNotFoundError("Knowledge document not found.")
        return doc

    async def create_document(
        self,
        session: AsyncSession,
        bot_id: UUID,
        filename: str,
        raw_bytes: bytes,
        embedding_provider: EmbeddingProvider,
        *,
        metadata: dict[str, Any] | None = None,
        owner_id: UUID | None = None,
        replace_existing: bool = False,
    ) -> KnowledgeDocument:
        """Validate, embed, and store a new bot knowledge document (or replace by filename)."""
        await _require_bot(session, bot_id, owner_id=owner_id)
        normalized_metadata = _normalize_metadata(metadata)
        parsed = await asyncio.to_thread(
            parse_and_chunk_bytes,
            filename,
            raw_bytes,
            max_bytes=self._settings.kb_max_document_bytes,
            max_chars=self._settings.kb_max_document_chars,
            max_pdf_pages=self._settings.kb_max_pdf_pages,
        )

        repo = KnowledgeRepository(session)
        existing = await repo.get_document_by_filename(bot_id, parsed.filename)
        if existing is not None:
            if not replace_existing:
                raise KnowledgeDocumentConflictError(
                    "A knowledge document with this filename already exists for this bot."
                )
            return await self._apply_document_update(
                session,
                repo,
                existing,
                filename=parsed.filename,
                source_format=parsed.source_format,
                raw_content=parsed.raw_content,
                content_sha256=parsed.content_sha256,
                chunks=parsed.chunks,
                metadata=normalized_metadata,
                embedding_provider=embedding_provider,
                owner_id=owner_id,
            )

        await self._check_capacity(repo, bot_id, len(parsed.chunks))

        # End any implicit read transaction before calling external embedding APIs.
        await session.rollback()
        prepared_chunks = await _embed_chunks_before_write(embedding_provider, parsed.chunks)

        try:
            await _lock_bot(session, bot_id, owner_id)
            if await repo.get_document_by_filename(bot_id, parsed.filename) is not None:
                raise KnowledgeDocumentConflictError("Filename already in use.")
            await self._check_capacity(repo, bot_id, len(prepared_chunks))
            document = await repo.create_document_with_chunks(
                bot_id=bot_id,
                filename=parsed.filename,
                source_format=parsed.source_format,
                raw_content=parsed.raw_content,
                content_sha256=parsed.content_sha256,
                embedding_model=embedding_provider.model_name,
                embedding_fingerprint=get_embedding_fingerprint(embedding_provider),
                metadata=normalized_metadata,
                chunks=prepared_chunks,
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            _translate_filename_conflict(exc)
            raise
        except Exception:
            await session.rollback()
            raise
        return document

    async def update_document(
        self,
        session: AsyncSession,
        bot_id: UUID,
        document_id: UUID,
        filename: str,
        raw_bytes: bytes,
        embedding_provider: EmbeddingProvider,
        *,
        metadata: dict[str, Any] | None = None,
        owner_id: UUID | None = None,
    ) -> KnowledgeDocument:
        """Replace an existing bot knowledge document, preserving prior chunks on failure."""
        await _require_bot(session, bot_id, owner_id=owner_id)
        repo = KnowledgeRepository(session)
        existing = await repo.get_document(bot_id, document_id)
        if existing is None:
            raise KnowledgeDocumentNotFoundError("Knowledge document not found.")

        normalized_metadata = _normalize_metadata(metadata)
        parsed = await asyncio.to_thread(
            parse_and_chunk_bytes,
            filename,
            raw_bytes,
            max_bytes=self._settings.kb_max_document_bytes,
            max_chars=self._settings.kb_max_document_chars,
            max_pdf_pages=self._settings.kb_max_pdf_pages,
        )

        if parsed.filename != existing.filename:
            conflicting = await repo.get_document_by_filename(bot_id, parsed.filename)
            if conflicting is not None and conflicting.id != existing.id:
                raise KnowledgeDocumentConflictError(
                    "Another knowledge document already uses this filename for this bot."
                )

        return await self._apply_document_update(
            session,
            repo,
            existing,
            filename=parsed.filename,
            source_format=parsed.source_format,
            raw_content=parsed.raw_content,
            content_sha256=parsed.content_sha256,
            chunks=parsed.chunks,
            metadata=normalized_metadata,
            embedding_provider=embedding_provider,
            owner_id=owner_id,
        )

    async def _apply_document_update(
        self,
        session: AsyncSession,
        repo: KnowledgeRepository,
        existing: KnowledgeDocument,
        *,
        owner_id: UUID | None,
        filename: str,
        source_format: KnowledgeSourceFormat,
        raw_content: str,
        content_sha256: str,
        chunks: list[ChunkDraft],
        metadata: dict[str, Any],
        embedding_provider: EmbeddingProvider,
    ) -> KnowledgeDocument:
        active_fingerprint = get_embedding_fingerprint(embedding_provider)
        fingerprint_matches = (
            existing.embedding_fingerprint == active_fingerprint
            if active_fingerprint is not None
            else existing.embedding_fingerprint is None
        )
        if (
            existing.filename == filename
            and existing.content_sha256 == content_sha256
            and existing.document_metadata == metadata
            and embedding_provider.model_name in ("", existing.embedding_model)
            and fingerprint_matches
        ):
            return existing

        await self._check_capacity(repo, existing.bot_id, len(chunks), replacing=existing.id)

        version = existing.updated_at
        existing_id = existing.id
        bot_id = existing.bot_id
        # Compute all embeddings before opening the DB write transaction.
        await session.rollback()
        prepared_chunks = await _embed_chunks_before_write(embedding_provider, chunks)

        try:
            await _lock_bot(session, bot_id, owner_id)
            target = await repo.get_document(bot_id, existing_id)
            if target is None:
                raise KnowledgeDocumentNotFoundError("Knowledge document not found.")
            if target.updated_at != version:
                raise KnowledgeDocumentConflictError("Document changed during indexing.")
            if filename != target.filename:
                conflicting = await repo.get_document_by_filename(bot_id, filename)
                if conflicting is not None and conflicting.id != existing_id:
                    raise KnowledgeDocumentConflictError("Filename already in use.")
            await self._check_capacity(repo, bot_id, len(prepared_chunks), replacing=existing_id)
            updated = await repo.replace_document_with_chunks(
                target,
                filename=filename,
                source_format=source_format,
                raw_content=raw_content,
                content_sha256=content_sha256,
                embedding_model=embedding_provider.model_name,
                embedding_fingerprint=active_fingerprint,
                metadata=metadata,
                chunks=prepared_chunks,
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            _translate_filename_conflict(exc)
            raise
        except Exception:
            await session.rollback()
            raise
        return updated

    async def delete_document(
        self,
        session: AsyncSession,
        bot_id: UUID,
        document_id: UUID,
        *,
        owner_id: UUID | None = None,
    ) -> None:
        """Delete one bot-scoped document and cascade its indexed chunks."""
        await _lock_bot(session, bot_id, owner_id)
        deleted = await KnowledgeRepository(session).delete_document(bot_id, document_id)
        if not deleted:
            raise KnowledgeDocumentNotFoundError("Knowledge document not found.")
        await session.commit()

    async def reindex_bot(
        self,
        bot_id: UUID,
        embedding_provider: EmbeddingProvider,
        *,
        owner_id: UUID | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> KnowledgeReindexResponse:
        """Re-chunk and re-embed stored raw_content per document in independent transactions."""
        factory = session_factory or get_session_factory()
        async with factory() as read_session:
            await _require_bot(read_session, bot_id, owner_id=owner_id)
            docs = await KnowledgeRepository(read_session).list_documents_for_bot(bot_id)
            snapshots = [
                (
                    doc.id,
                    doc.filename,
                    doc.source_format,
                    doc.raw_content,
                    doc.content_sha256,
                    dict(doc.document_metadata),
                    doc.chunk_count,
                    doc.updated_at,
                )
                for doc in docs
            ]

        results: list[KnowledgeReindexItemResult] = []
        reindexed_count = 0
        skipped_count = 0
        failed_count = 0

        for (
            doc_id,
            filename,
            raw_format,
            raw_content,
            sha256,
            meta,
            old_count,
            version,
        ) in snapshots:
            source_format: KnowledgeSourceFormat = raw_format  # type: ignore[assignment]
            try:
                chunks = await asyncio.to_thread(
                    chunk_normalized_content,
                    raw_content,
                    source_format=source_format,
                )
                if not chunks:
                    raise KnowledgeValidationError("Stored document produced no indexable chunks.")

                prepared = await _embed_chunks_before_write(embedding_provider, chunks)

                async with factory() as write_session:
                    repo = KnowledgeRepository(write_session)
                    await _lock_bot(write_session, bot_id, owner_id)
                    target = await repo.get_document(bot_id, doc_id)
                    if (
                        target is None
                        or target.updated_at != version
                        or target.content_sha256 != sha256
                    ):
                        skipped_count += 1
                        results.append(
                            KnowledgeReindexItemResult(
                                document_id=doc_id,
                                filename=filename,
                                status="skipped",
                                chunk_count=target.chunk_count if target else 0,
                                error="Document changed or was deleted during reindex.",
                            )
                        )
                        continue
                    await self._check_capacity(repo, bot_id, len(prepared), replacing=doc_id)

                    await repo.replace_document_with_chunks(
                        target,
                        filename=filename,
                        source_format=source_format,
                        raw_content=raw_content,
                        content_sha256=sha256,
                        embedding_model=embedding_provider.model_name,
                        embedding_fingerprint=get_embedding_fingerprint(embedding_provider),
                        metadata=meta,
                        chunks=prepared,
                    )
                    await write_session.commit()

                reindexed_count += 1
                results.append(
                    KnowledgeReindexItemResult(
                        document_id=doc_id,
                        filename=filename,
                        status="reindexed",
                        chunk_count=len(prepared),
                    )
                )
            except (KnowledgeValidationError, KnowledgeLimitExceededError) as exc:
                failed_count += 1
                results.append(
                    KnowledgeReindexItemResult(
                        document_id=doc_id,
                        filename=filename,
                        status="failed",
                        chunk_count=old_count,
                        error=str(exc),
                    )
                )
            except AIProviderError:
                failed_count += 1
                results.append(
                    KnowledgeReindexItemResult(
                        document_id=doc_id,
                        filename=filename,
                        status="failed",
                        chunk_count=old_count,
                        error="Embedding provider error.",
                    )
                )
            except Exception:
                failed_count += 1
                results.append(
                    KnowledgeReindexItemResult(
                        document_id=doc_id,
                        filename=filename,
                        status="failed",
                        chunk_count=old_count,
                        error="Reindex transaction failed.",
                    )
                )

        return KnowledgeReindexResponse(
            bot_id=bot_id,
            total_documents=len(snapshots),
            reindexed_count=reindexed_count,
            skipped_count=skipped_count,
            failed_count=failed_count,
            results=results,
        )

    async def retrieve_relevant_context(
        self,
        session: AsyncSession,
        bot_id: UUID,
        query: str,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> KnowledgeRetrievalResult:
        """Retrieve passages using separate read transactions around query embedding."""
        normalized_query = query.strip()
        if not normalized_query:
            return KnowledgeRetrievalResult(chunks=[], formatted_context=None)

        repo = KnowledgeRepository(session)
        async with session.begin():
            identities = await repo.list_indexed_embedding_identities(bot_id)
            if not identities:
                return KnowledgeRetrievalResult(chunks=[], formatted_context=None)

        if embedding_provider is not None:
            active_model: str | None = embedding_provider.model_name
            active_fingerprint: str | None = get_embedding_fingerprint(embedding_provider)
        else:
            active_model, active_fingerprint = resolve_settings_embedding_identity(self._settings)
        _assert_embedding_compatible(
            identities,
            active_model=active_model,
            active_fingerprint=active_fingerprint,
        )

        owns_provider = embedding_provider is None
        if embedding_provider is not None:
            provider = embedding_provider
        else:
            provider = await get_embedding_provider_async(
                self._settings,
                provider_factory=create_embedding_provider,
            )
            active_model = provider.model_name
            active_fingerprint = get_embedding_fingerprint(provider)
            try:
                _assert_embedding_compatible(
                    identities,
                    active_model=active_model,
                    active_fingerprint=active_fingerprint,
                )
            except BaseException:
                await provider.aclose()
                raise
        try:
            async with asyncio.timeout(EMBEDDING_REQUEST_TIMEOUT_SECONDS):
                vectors = await provider.embed_texts([normalized_query], task_type="query")
        except AIProviderError:
            raise
        except TimeoutError:
            raise AIProviderError("Query embedding request timed out.") from None
        except Exception:
            raise AIProviderError("Query embedding request failed.") from None
        finally:
            if owns_provider:
                await provider.aclose()

        if len(vectors) != 1:
            raise AIProviderError("Query embedding provider returned no vector.")

        async with session.begin():
            current_identities = await repo.list_indexed_embedding_identities(bot_id)
            if not current_identities:
                return KnowledgeRetrievalResult(chunks=[], formatted_context=None)
            _assert_embedding_compatible(
                current_identities,
                active_model=active_model,
                active_fingerprint=active_fingerprint,
            )
            rows = await repo.search_similar_chunks(
                bot_id,
                vectors[0],
                top_k=self._settings.kb_retrieval_top_k,
                min_similarity=self._settings.kb_retrieval_min_similarity,
                embedding_model=active_model,
                embedding_fingerprint=active_fingerprint,
            )
            matches, formatted = _format_retrieval_context(
                rows, max_context_chars=self._settings.kb_retrieval_max_context_chars
            )
        return KnowledgeRetrievalResult(chunks=matches, formatted_context=formatted)


def parse_metadata_json(raw_metadata: str | None) -> dict[str, Any]:
    """Parse optional operator-supplied JSON metadata string into a dict."""
    if raw_metadata is None or not raw_metadata.strip():
        return {}
    try:
        loaded = json.loads(raw_metadata)
    except json.JSONDecodeError as exc:
        raise KnowledgeValidationError("Metadata must be valid JSON.") from exc
    if not isinstance(loaded, dict):
        raise KnowledgeValidationError("Metadata must be a JSON object.")
    return loaded
