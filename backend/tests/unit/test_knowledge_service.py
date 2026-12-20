"""Focused tests for KB ingestion, updates, delete, reindex, retrieval, and isolation."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from threading import get_ident
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.database.repositories.knowledge_repository import KnowledgeRepository, RetrievedChunkRow
from app.integrations.ai_provider import AIProviderError
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.services import knowledge_service as kb_service_module
from app.services.knowledge_service import (
    EmbeddingModelMismatchError,
    KnowledgeDocumentConflictError,
    KnowledgeDocumentNotFoundError,
    KnowledgeLimitExceededError,
    KnowledgeService,
)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/chatbot",
        "redis_url": "redis://127.0.0.1:6379/0",
        "operator_email": "operator@example.com",
        "jwt_secret": "j" * 32,
        "session_token_secret": "s" * 32,
        "allowed_origins": ["https://example.test"],
        "openai_api_key": SecretStr("test-key"),
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


class FakeEmbeddingProvider:
    def __init__(self, model_name: str = "fake-embed-v1", *, fail: bool = False) -> None:
        self._model = model_name
        self.fail = fail
        self.calls: list[tuple[list[str], str]] = []

    @property
    def model_name(self) -> str:
        return self._model

    async def embed_texts(self, texts, *, task_type="document"):
        self.calls.append((list(texts), task_type))
        if self.fail:
            raise AIProviderError("Embedding provider request failed.")
        return [[0.25] * 1024 for _ in texts]

    async def aclose(self) -> None:
        return None


def _fake_session(bot_present: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        scalar=AsyncMock(return_value=SimpleNamespace(id=uuid4()) if bot_present else None),
        rollback=AsyncMock(),
        commit=AsyncMock(),
        begin=nullcontext,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("race", ["documents", "chunks", "filename", "other"])
async def test_write_lock_rechecks_capacity_and_translates_only_filename(monkeypatch, race):
    session = _fake_session()
    repo = AsyncMock()
    repo.get_document_by_filename.return_value = None
    repo.count_documents_for_bot.side_effect = [0, 200 if race == "documents" else 0]
    repo.count_chunks_for_bot.side_effect = [0, 10000 if race == "chunks" else 0]
    constraint = "uq_knowledge_documents_bot_filename" if race == "filename" else "other"
    error = Exception()
    error.diag = SimpleNamespace(constraint_name=constraint)
    repo.create_document_with_chunks.side_effect = IntegrityError(None, None, error)
    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda s: repo)
    expected = {"filename": KnowledgeDocumentConflictError, "other": IntegrityError}
    with pytest.raises(expected.get(race, KnowledgeLimitExceededError)):
        await KnowledgeService(_settings()).create_document(
            session, uuid4(), "faq.txt", b"Hello", FakeEmbeddingProvider()
        )
    assert "FOR UPDATE" in str(session.scalar.await_args.args[0])
    assert session.rollback.await_count == 2
    session.commit.assert_not_awaited()
    if race in {"documents", "chunks"}:
        repo.create_document_with_chunks.assert_not_awaited()


@pytest.mark.asyncio
async def test_ingest_computes_embeddings_before_db_write_and_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session = _fake_session()
    events: list[str] = []

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def get_document_by_filename(self, *_args: object) -> None:
            return None

        async def count_documents_for_bot(self, *_args: object) -> int:
            return 0

        async def count_chunks_for_bot(self, *_args: object, **_kwargs: object) -> int:
            return 0

        async def create_document_with_chunks(self, **kwargs: object) -> SimpleNamespace:
            events.append("db_write")
            return SimpleNamespace(id=uuid4(), chunk_count=1, **kwargs)

    class RecordingProvider(FakeEmbeddingProvider):
        async def embed_texts(self, texts, *, task_type="document"):
            events.append("embed")
            return await super().embed_texts(texts, task_type=task_type)

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", FakeRepo)
    provider = RecordingProvider()

    doc = await KnowledgeService(_settings()).create_document(
        session, bot_id, "faq.txt", b"Returns take 30 days.", provider
    )

    assert events == ["embed", "db_write"]
    assert doc.chunk_count == 1
    session.rollback.assert_awaited_once()
    session.commit.assert_awaited_once()

    # Failing embedding leaves zero DB writes and zero commits.
    events.clear()
    failing_session = _fake_session()
    failing_provider = RecordingProvider(fail=True)
    with pytest.raises(AIProviderError):
        await KnowledgeService(_settings()).create_document(
            failing_session, bot_id, "faq.txt", b"Returns take 30 days.", failing_provider
        )
    assert events == ["embed"]
    failing_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_is_idempotent_and_preserves_prior_chunks_on_embedding_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    doc_id = uuid4()
    from app.services.knowledge_chunking import compute_content_sha256

    existing_doc = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="policy.txt",
        source_format="txt",
        raw_content="Same policy.",
        content_sha256=compute_content_sha256("Same policy."),
        embedding_model="fake-embed-v1",
        document_metadata={"env": "prod"},
        chunk_count=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    replace_mock = AsyncMock()

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def get_document(self, req_bot: UUID, req_doc: UUID) -> KnowledgeDocument | None:
            return existing_doc if (req_bot == bot_id and req_doc == doc_id) else None

        async def get_document_by_filename(self, *_args: object) -> None:
            return None

        async def count_chunks_for_bot(self, *_args: object, **_kwargs: object) -> int:
            return 0

        replace_document_with_chunks = replace_mock

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", FakeRepo)
    provider = FakeEmbeddingProvider()
    session = _fake_session()

    # Identical content + metadata + model -> idempotent no-op.
    unchanged = await KnowledgeService(_settings()).update_document(
        session,
        bot_id,
        doc_id,
        "policy.txt",
        b"Same policy.",
        provider,
        metadata={"env": "prod"},
    )
    assert unchanged is existing_doc
    assert provider.calls == []
    replace_mock.assert_not_awaited()
    session.commit.assert_not_awaited()

    # Modified content with failing embeddings -> prior document/chunks untouched.
    provider.fail = True
    with pytest.raises(AIProviderError):
        await KnowledgeService(_settings()).update_document(
            session,
            bot_id,
            doc_id,
            "policy.txt",
            b"Updated policy.",
            provider,
            metadata={"env": "prod"},
        )
    replace_mock.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_ingest_enforces_bot_document_and_chunk_limits_and_conflicts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session = _fake_session()
    state = {"by_name": None, "doc_count": 200, "chunk_count": 0}

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def get_document_by_filename(self, *_args: object):
            return state["by_name"]

        async def count_documents_for_bot(self, *_args: object) -> int:
            return int(state["doc_count"])

        async def count_chunks_for_bot(self, *_args: object, **_kwargs: object) -> int:
            return int(state["chunk_count"])

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", FakeRepo)
    provider = FakeEmbeddingProvider()

    with pytest.raises(KnowledgeLimitExceededError, match="maximum of 200 documents"):
        await KnowledgeService(_settings()).create_document(
            session, bot_id, "doc.txt", b"Hello", provider
        )

    state["doc_count"] = 1
    state["chunk_count"] = 10_000
    with pytest.raises(KnowledgeLimitExceededError, match="10000-chunk limit"):
        await KnowledgeService(_settings()).create_document(
            session, bot_id, "doc.txt", b"Hello", provider
        )

    state["by_name"] = SimpleNamespace(id=uuid4())
    with pytest.raises(KnowledgeDocumentConflictError):
        await KnowledgeService(_settings()).create_document(
            session, bot_id, "doc.txt", b"Hello", provider
        )
    assert provider.calls == []


@pytest.mark.asyncio
async def test_delete_document_is_bot_scoped(monkeypatch: pytest.MonkeyPatch) -> None:
    bot_a = uuid4()
    bot_b = uuid4()
    doc_id = uuid4()
    deleted_calls: list[tuple[UUID, UUID]] = []

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def delete_document(self, req_bot: UUID, req_doc: UUID) -> bool:
            deleted_calls.append((req_bot, req_doc))
            return req_bot == bot_a and req_doc == doc_id

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", FakeRepo)
    session = _fake_session()

    with pytest.raises(KnowledgeDocumentNotFoundError):
        await KnowledgeService(_settings()).delete_document(session, bot_b, doc_id)
    session.commit.assert_not_awaited()

    await KnowledgeService(_settings()).delete_document(session, bot_a, doc_id)
    assert deleted_calls == [(bot_b, doc_id), (bot_a, doc_id)]
    assert "FOR UPDATE" in str(session.scalar.await_args.args[0])
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", ["stale", "locked_filename", "integrity_filename", "update_quota", "reindex_quota"]
)
async def test_update_and_reindex_handle_conflicts_and_locked_quota(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    bot_id = uuid4()
    doc_id = uuid4()
    initial_time = datetime(2026, 12, 14, tzinfo=UTC)
    existing_doc = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="policy.txt",
        source_format="txt",
        raw_content="Old.",
        content_sha256="a" * 64,
        embedding_model="fake-embed",
        document_metadata={},
        chunk_count=1,
        updated_at=initial_time,
    )
    session = _fake_session()
    repo = AsyncMock()
    repo.list_documents_for_bot.return_value = [existing_doc]
    repo.count_chunks_for_bot.side_effect = (
        [0, 10_000]
        if failure == "update_quota"
        else [10_000]
        if failure == "reindex_quota"
        else [0, 0]
    )
    repo.get_document_by_filename.side_effect = (
        [None, SimpleNamespace(id=uuid4())] if failure == "locked_filename" else [None, None]
    )
    locked_target = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="policy.txt",
        source_format="txt",
        raw_content="Old.",
        content_sha256="a" * 64,
        embedding_model="fake-embed",
        document_metadata={},
        chunk_count=1,
        updated_at=initial_time + timedelta(seconds=1) if failure == "stale" else initial_time,
    )
    repo.get_document.side_effect = [existing_doc, locked_target]
    if failure == "integrity_filename":
        err = Exception()
        err.diag = SimpleNamespace(constraint_name="uq_knowledge_documents_bot_filename")
        repo.replace_document_with_chunks.side_effect = IntegrityError(None, None, err)
    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _s: repo)

    if failure == "reindex_quota":
        ctx = AsyncMock()
        ctx.__aenter__.return_value = session
        summary = await KnowledgeService(_settings()).reindex_bot(
            bot_id, FakeEmbeddingProvider(), session_factory=lambda: ctx  # type: ignore[arg-type]
        )
        assert summary.failed_count == 1
        assert summary.results[0].status == "failed"
        session.commit.assert_not_awaited()
        return

    expected = (
        KnowledgeLimitExceededError
        if failure == "update_quota"
        else KnowledgeDocumentConflictError
    )
    with pytest.raises(expected):
        await KnowledgeService(_settings()).update_document(
            session,
            bot_id,
            doc_id,
            "renamed.txt" if failure == "locked_filename" else "policy.txt",
            b"New content.",
            FakeEmbeddingProvider(),
        )
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("changed", [False, True])
async def test_reindex_processes_each_document_in_independent_transactions(
    monkeypatch: pytest.MonkeyPatch,
    changed: bool,
) -> None:
    bot_id = uuid4()
    doc1 = KnowledgeDocument(
        id=uuid4(),
        bot_id=bot_id,
        filename="good.txt",
        source_format="txt",
        raw_content="Valid text.",
        content_sha256="a" * 64,
        embedding_model="old-model",
        document_metadata={},
        chunk_count=1,
    )
    doc2 = KnowledgeDocument(
        id=uuid4(),
        bot_id=bot_id,
        filename="bad.txt",
        source_format="txt",
        raw_content="Fails embedding.",
        content_sha256="b" * 64,
        embedding_model="old-model",
        document_metadata={},
        chunk_count=1,
    )
    sessions_created: list[SimpleNamespace] = []

    class FakeSessionCtx:
        def __init__(self) -> None:
            self.sess = _fake_session()
            sessions_created.append(self.sess)

        async def __aenter__(self) -> SimpleNamespace:
            return self.sess

        async def __aexit__(self, *_args: object) -> None:
            return None

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def list_documents_for_bot(self, *_args: object) -> list[KnowledgeDocument]:
            return [doc1, doc2]

        async def count_chunks_for_bot(self, *_args: object, **_kwargs: object) -> int:
            return 0

        async def get_document(self, _bot: UUID, req_id: UUID) -> KnowledgeDocument | None:
            return doc1 if req_id == doc1.id else doc2

        async def replace_document_with_chunks(self, doc: KnowledgeDocument, **_kwargs: object):
            return doc

    class SelectiveFailProvider(FakeEmbeddingProvider):
        async def embed_texts(self, texts, *, task_type="document"):
            if changed:
                doc1.updated_at = datetime.now(UTC)
            if any("Fails" in t for t in texts):
                raise AIProviderError("Embedding provider request failed.")
            return await super().embed_texts(texts, task_type=task_type)

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", FakeRepo)
    summary = await KnowledgeService(_settings()).reindex_bot(
        bot_id,
        SelectiveFailProvider("new-model"),
        session_factory=lambda: FakeSessionCtx(),  # type: ignore[arg-type]
    )

    assert summary.total_documents == 2
    if changed:
        assert summary.skipped_count == 1
        assert summary.results[0].status == "skipped"
        sessions_created[1].commit.assert_not_awaited()
        return
    assert summary.reindexed_count == 1
    assert summary.failed_count == 1
    assert [r.status for r in summary.results] == ["reindexed", "failed"]
    assert sessions_created[1].commit.await_count == 1
    assert len(sessions_created) == 2


@pytest.mark.asyncio
async def test_retrieval_skips_empty_kb_fails_closed_for_indexed_kb_and_bounds_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    doc_id = uuid4()
    state: dict[str, object] = {"has_chunks": False, "rows": []}

    class FakeRepo:
        def __init__(self, _session: object) -> None:
            pass

        async def list_indexed_embedding_identities(self, *_args: object):
            return [("fake-embed-v1", None)] if state["has_chunks"] else []

        async def search_similar_chunks(self, *_args: object, **_kwargs: object):
            return state["rows"]

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", FakeRepo)
    provider = FakeEmbeddingProvider()
    session = _fake_session()

    # Zero-document bot skips query embedding completely.
    empty = await KnowledgeService(_settings()).retrieve_relevant_context(
        session, bot_id, "hello", provider
    )
    assert empty.chunks == []
    assert empty.formatted_context is None
    assert provider.calls == []

    # Indexed bot fails closed when query embedding fails.
    state["has_chunks"] = True
    provider.fail = True
    with pytest.raises(AIProviderError):
        await KnowledgeService(_settings()).retrieve_relevant_context(
            session, bot_id, "refund policy", provider
        )

    # Indexed bot formats source headers and caps context characters.
    provider.fail = False
    state["rows"] = [
        RetrievedChunkRow(
            chunk=KnowledgeChunk(
                id=uuid4(),
                document_id=doc_id,
                bot_id=bot_id,
                chunk_index=0,
                content="A" * 60,
                embedding=[0.1] * 1024,
                chunk_metadata={"heading_breadcrumb": "Returns", "page_number": 2},
            ),
            filename="handbook.md",
            source_format="md",
            similarity=0.88,
        ),
        RetrievedChunkRow(
            chunk=KnowledgeChunk(
                id=uuid4(),
                document_id=doc_id,
                bot_id=bot_id,
                chunk_index=1,
                content="B" * 200,
                embedding=[0.1] * 1024,
                chunk_metadata={},
            ),
            filename="handbook.md",
            source_format="md",
            similarity=0.72,
        ),
    ]
    bounded = await KnowledgeService(
        _settings(kb_retrieval_max_context_chars=140)
    ).retrieve_relevant_context(session, bot_id, "returns", provider)
    assert len(bounded.chunks) == 1
    assert bounded.formatted_context is not None
    assert "[Source: handbook.md | Section: Returns | Page: 2]" in bounded.formatted_context
    assert len(bounded.formatted_context) <= 140


@pytest.mark.asyncio
async def test_local_query_provider_initializes_off_the_event_loop(monkeypatch):
    from app.integrations.embedding_provider import (
        DEFAULT_QWEN3_EMBEDDING_MODEL,
        compute_embedding_fingerprint,
    )

    event_loop_thread = get_ident()
    local_fp = compute_embedding_fingerprint("qwen3_local", DEFAULT_QWEN3_EMBEDDING_MODEL, 1024)
    provider = FakeEmbeddingProvider(DEFAULT_QWEN3_EMBEDDING_MODEL)
    repo = SimpleNamespace(
        list_indexed_embedding_identities=AsyncMock(
            return_value=[(DEFAULT_QWEN3_EMBEDDING_MODEL, local_fp)]
        ),
        search_similar_chunks=AsyncMock(return_value=[]),
    )

    def create_provider(_settings):
        assert get_ident() != event_loop_thread
        return provider

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _session: repo)
    monkeypatch.setattr(kb_service_module, "create_embedding_provider", create_provider)
    service = KnowledgeService(_settings(embedding_provider="qwen3_local"))

    await service.retrieve_relevant_context(_fake_session(), uuid4(), "returns")

    assert provider.calls == [(["returns"], "query")]


@pytest.mark.asyncio
async def test_repository_search_sql_enforces_bot_id_cosine_threshold_and_iterative_scan() -> None:
    executed: list[object] = []

    class RecordingSession:
        async def execute(self, statement: object) -> SimpleNamespace:
            executed.append(statement)
            return SimpleNamespace(all=lambda: [])

    bot_id = uuid4()
    repo = KnowledgeRepository(RecordingSession())  # type: ignore[arg-type]
    rows = await repo.search_similar_chunks(
        bot_id,
        [0.1] * 1024,
        top_k=5,
        min_similarity=0.30,
        embedding_model="text-embedding-3-small",
        embedding_fingerprint="f" * 64,
    )

    assert rows == []
    assert len(executed) == 2
    assert "SET LOCAL hnsw.iterative_scan = relaxed_order" in str(executed[0])
    compiled_sql = str(executed[1])
    assert "knowledge_chunks.bot_id = :bot_id_1" in compiled_sql
    assert "knowledge_documents.bot_id = :bot_id_2" in compiled_sql
    assert "knowledge_documents.embedding_fingerprint =" in compiled_sql
    assert "knowledge_documents.embedding_fingerprint IS NULL" in compiled_sql
    assert "knowledge_chunks.embedding <=>" in compiled_sql
    assert "LIMIT :param_" in compiled_sql


def test_kb_cli_dispatches_commands_and_disposes_engine(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from app import kb as kb_cli

    bot_id = uuid4()
    doc_id = uuid4()
    now = datetime.now(UTC)
    sample_doc = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="notes.txt",
        source_format="txt",
        raw_content="CLI text",
        content_sha256="c" * 64,
        embedding_model="fake-embed-v1",
        document_metadata={},
        chunk_count=1,
        created_at=now,
        updated_at=now,
    )
    sample_file = tmp_path / "notes.txt"
    sample_file.write_text("CLI text", encoding="utf-8")

    class FakeSessionCtx:
        async def __aenter__(self) -> SimpleNamespace:
            return SimpleNamespace()

        async def __aexit__(self, *_args: object) -> None:
            return None

    fake_dispose = AsyncMock()
    monkeypatch.setattr(kb_cli, "get_settings", lambda: _settings(embedding_provider="openai"))
    monkeypatch.setattr(kb_cli, "get_session_factory", lambda: lambda: FakeSessionCtx())
    monkeypatch.setattr(kb_cli, "get_engine", lambda: SimpleNamespace(dispose=fake_dispose))
    monkeypatch.setattr(kb_cli, "create_embedding_provider", lambda _s: FakeEmbeddingProvider())

    class FakeCLIService:
        def __init__(self, *_args: object) -> None:
            pass

        async def list_documents(self, *_args: object, **_kwargs: object):
            return [sample_doc]

        async def create_document(self, *_args: object, **_kwargs: object):
            return sample_doc

        async def delete_document(self, *_args: object, **_kwargs: object) -> None:
            return None

        async def reindex_bot(self, *_args: object, **_kwargs: object):
            return SimpleNamespace(
                failed_count=0,
                model_dump=lambda **_kw: {"reindexed_count": 1, "failed_count": 0},
            )

        async def retrieve_relevant_context(self, *_args: object, **_kwargs: object):
            return SimpleNamespace(
                model_dump=lambda **_kw: {
                    "chunks": [],
                    "formatted_context": None,
                }
            )

    monkeypatch.setattr(kb_cli, "KnowledgeService", FakeCLIService)

    assert kb_cli.main(["ingest", "--bot-id", str(bot_id), str(sample_file)]) == 0
    assert "notes.txt" in capsys.readouterr().out
    assert kb_cli.main(["list", "--bot-id", str(bot_id)]) == 0
    assert kb_cli.main(["reindex", "--bot-id", str(bot_id)]) == 0
    assert kb_cli.main(["query", "--bot-id", str(bot_id), "hello"]) == 0
    assert kb_cli.main(["delete", "--bot-id", str(bot_id), "--document-id", str(doc_id)]) == 0
    assert fake_dispose.await_count == 5


@pytest.mark.asyncio
async def test_embed_chunks_before_write_enforces_deadline() -> None:
    from app.services.knowledge_chunking import ChunkDraft

    class SlowProvider(FakeEmbeddingProvider):
        async def embed_texts(self, texts, *, task_type="document"):
            await asyncio.sleep(0.2)
            return await super().embed_texts(texts, task_type=task_type)

    chunks = [ChunkDraft(chunk_index=0, content="Slow chunk.", metadata={})]
    with pytest.raises(AIProviderError, match="Embedding ingestion timed out.") as raised:
        await kb_service_module._embed_chunks_before_write(
            SlowProvider(),
            chunks,
            deadline_seconds=0.02,
        )
    assert raised.value.__cause__ is None


@pytest.mark.asyncio
async def test_retrieve_relevant_context_times_out_slow_query_embedding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = SimpleNamespace(
        list_indexed_embedding_identities=AsyncMock(return_value=[("fake-embed-v1", None)]),
        search_similar_chunks=AsyncMock(return_value=[]),
    )

    class SlowProvider(FakeEmbeddingProvider):
        async def embed_texts(self, texts, *, task_type="document"):
            await asyncio.sleep(0.2)
            return await super().embed_texts(texts, task_type=task_type)

    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _session: repo)
    monkeypatch.setattr(kb_service_module, "EMBEDDING_REQUEST_TIMEOUT_SECONDS", 0.02)

    with pytest.raises(AIProviderError, match="Query embedding request timed out.") as raised:
        await KnowledgeService(_settings()).retrieve_relevant_context(
            _fake_session(), uuid4(), "slow query", SlowProvider()
        )
    assert raised.value.__cause__ is None


@pytest.mark.asyncio
async def test_parse_and_rechunk_run_off_the_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event_loop_thread = get_ident()
    recorded_threads: dict[str, list[int]] = {"parse": [], "rechunk": []}
    real_parse = kb_service_module.parse_and_chunk_bytes
    real_rechunk = kb_service_module.chunk_normalized_content

    def spy_parse(*args, **kwargs):
        recorded_threads["parse"].append(get_ident())
        return real_parse(*args, **kwargs)

    def spy_rechunk(*args, **kwargs):
        recorded_threads["rechunk"].append(get_ident())
        return real_rechunk(*args, **kwargs)

    bot_id = uuid4()
    doc_id = uuid4()
    now = datetime.now(UTC)
    existing_doc = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="guide.txt",
        source_format="txt",
        raw_content="Original guide content.",
        content_sha256="a" * 64,
        embedding_model="old-model",
        document_metadata={},
        chunk_count=1,
        updated_at=now,
    )

    class FakeSessionCtx:
        async def __aenter__(self) -> SimpleNamespace:
            return _fake_session()

        async def __aexit__(self, *_args: object) -> None:
            return None

    repo = AsyncMock()
    repo.get_document_by_filename.return_value = None
    repo.count_documents_for_bot.return_value = 0
    repo.count_chunks_for_bot.return_value = 0
    repo.get_document.return_value = existing_doc
    repo.list_documents_for_bot.return_value = [existing_doc]
    repo.create_document_with_chunks.return_value = existing_doc
    repo.replace_document_with_chunks.return_value = existing_doc

    monkeypatch.setattr(kb_service_module, "parse_and_chunk_bytes", spy_parse)
    monkeypatch.setattr(kb_service_module, "chunk_normalized_content", spy_rechunk)
    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _session: repo)

    service = KnowledgeService(_settings())
    provider = FakeEmbeddingProvider("new-model")

    await service.create_document(_fake_session(), bot_id, "guide.txt", b"Guide text.", provider)
    await service.update_document(
        _fake_session(), bot_id, doc_id, "guide.txt", b"Updated guide text.", provider
    )
    summary = await service.reindex_bot(
        bot_id,
        provider,
        session_factory=lambda: FakeSessionCtx(),  # type: ignore[arg-type]
    )

    assert summary.reindexed_count == 1
    assert len(recorded_threads["parse"]) == 2
    assert all(thread_id != event_loop_thread for thread_id in recorded_threads["parse"])
    assert len(recorded_threads["rechunk"]) == 1
    assert recorded_threads["rechunk"][0] != event_loop_thread


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case",
    [
        "provider_switch",
        "same_model_different_provider",
        "partial_reindex_mixed",
        "legacy_null_match",
        "legacy_null_mismatch",
        "concurrent_switch_after_embed",
    ],
)
async def test_retrieval_enforces_embedding_compatibility_and_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    from app.integrations.embedding_provider import compute_embedding_fingerprint

    openai_fp = compute_embedding_fingerprint("openai", "text-embedding-3-small", 1024)
    gemini_fp = compute_embedding_fingerprint("gemini", "gemini-embedding-001", 1024)
    local_fp = compute_embedding_fingerprint("qwen3_local", "Qwen/Qwen3-Embedding-0.6B", 1024)
    compat_fp = compute_embedding_fingerprint(
        "openai_compatible", "Qwen/Qwen3-Embedding-0.6B", 1024
    )

    class FingerprintedProvider(FakeEmbeddingProvider):
        def __init__(self, model_name: str, fingerprint: str) -> None:
            super().__init__(model_name)
            self.embedding_fingerprint = fingerprint

    provider = FingerprintedProvider("text-embedding-3-small", openai_fp)
    if case == "provider_switch":
        first_identities = [("text-embedding-3-small", openai_fp)]
        second_identities = first_identities
        provider = FingerprintedProvider("gemini-embedding-001", gemini_fp)
    elif case == "same_model_different_provider":
        first_identities = [("Qwen/Qwen3-Embedding-0.6B", local_fp)]
        second_identities = first_identities
        provider = FingerprintedProvider("Qwen/Qwen3-Embedding-0.6B", compat_fp)
    elif case == "partial_reindex_mixed":
        first_identities = [
            ("gemini-embedding-001", gemini_fp),
            ("text-embedding-3-small", openai_fp),
        ]
        second_identities = first_identities
        provider = FingerprintedProvider("gemini-embedding-001", gemini_fp)
    elif case == "legacy_null_match":
        first_identities = [("text-embedding-3-small", None)]
        second_identities = first_identities
    elif case == "legacy_null_mismatch":
        first_identities = [("old-model", None)]
        second_identities = first_identities
    else:
        first_identities = [("text-embedding-3-small", openai_fp)]
        second_identities = [("gemini-embedding-001", gemini_fp)]

    repo = SimpleNamespace(
        list_indexed_embedding_identities=AsyncMock(
            side_effect=[first_identities, second_identities]
        ),
        search_similar_chunks=AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _session: repo)
    service = KnowledgeService(_settings())

    if case == "legacy_null_match":
        await service.retrieve_relevant_context(_fake_session(), uuid4(), "returns", provider)
        assert provider.calls == [(["returns"], "query")]
        assert repo.search_similar_chunks.await_args.kwargs["embedding_model"] == (
            "text-embedding-3-small"
        )
        assert repo.search_similar_chunks.await_args.kwargs["embedding_fingerprint"] == openai_fp
        return

    with pytest.raises(EmbeddingModelMismatchError) as raised:
        await service.retrieve_relevant_context(_fake_session(), uuid4(), "returns", provider)
    assert isinstance(raised.value, AIProviderError)
    repo.search_similar_chunks.assert_not_awaited()
    if case == "concurrent_switch_after_embed":
        assert provider.calls == [(["returns"], "query")]
    else:
        assert provider.calls == []


@pytest.mark.asyncio
async def test_update_reembeds_when_fingerprint_changes_with_same_model_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.integrations.embedding_provider import compute_embedding_fingerprint
    from app.services.knowledge_chunking import compute_content_sha256

    bot_id = uuid4()
    doc_id = uuid4()
    local_fp = compute_embedding_fingerprint("qwen3_local", "Qwen/Qwen3-Embedding-0.6B", 1024)
    compat_fp = compute_embedding_fingerprint(
        "openai_compatible", "Qwen/Qwen3-Embedding-0.6B", 1024
    )
    existing_doc = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="policy.txt",
        source_format="txt",
        raw_content="Same policy.",
        content_sha256=compute_content_sha256("Same policy."),
        embedding_model="Qwen/Qwen3-Embedding-0.6B",
        embedding_fingerprint=local_fp,
        document_metadata={"env": "prod"},
        chunk_count=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    class FingerprintedProvider(FakeEmbeddingProvider):
        def __init__(self) -> None:
            super().__init__("Qwen/Qwen3-Embedding-0.6B")
            self.embedding_fingerprint = compat_fp

    repo = AsyncMock()
    repo.get_document.return_value = existing_doc
    repo.count_chunks_for_bot.return_value = 0
    repo.replace_document_with_chunks.return_value = existing_doc
    monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _session: repo)

    provider = FingerprintedProvider()
    await KnowledgeService(_settings()).update_document(
        _fake_session(),
        bot_id,
        doc_id,
        "policy.txt",
        b"Same policy.",
        provider,
        metadata={"env": "prod"},
    )

    assert len(provider.calls) == 1
    assert repo.replace_document_with_chunks.await_args.kwargs["embedding_fingerprint"] == compat_fp
