"""Focused unit tests for the local knowledge-base operator CLI (`app.kb`)."""

from __future__ import annotations

import json
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app import kb as kb_cli
from app.core.config import Settings
from app.integrations.embedding_provider import compute_embedding_fingerprint
from app.models.knowledge import KnowledgeDocument
from app.schemas.knowledge import KnowledgeReindexItemResult, KnowledgeReindexResponse
from app.services import knowledge_service as kb_service_module
from app.services.knowledge_chunking import compute_content_sha256


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/chatbot",
        "redis_url": "redis://127.0.0.1:6379/0",
        "operator_email": "operator@example.com",
        "jwt_secret": "j" * 32,
        "session_token_secret": "s" * 32,
        "allowed_origins": ["https://example.test"],
        "embedding_provider": "openai",
        "openai_api_key": SecretStr("test-key"),
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def _make_doc(
    bot_id,
    doc_id,
    filename: str = "notes.txt",
    content: str = "Hello world.",
    *,
    embedding_fingerprint: str | None = None,
):
    now = datetime.now(UTC)
    return KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename=filename,
        source_format="txt",
        raw_content=content,
        content_sha256=compute_content_sha256(content),
        embedding_model="text-embedding-3-small",
        embedding_fingerprint=embedding_fingerprint,
        document_metadata={"env": "prod"},
        chunk_count=1,
        created_at=now,
        updated_at=now,
    )


def _fake_session() -> SimpleNamespace:
    return SimpleNamespace(
        scalar=AsyncMock(return_value=SimpleNamespace(id=uuid4())),
        rollback=AsyncMock(),
        commit=AsyncMock(),
        begin=nullcontext,
    )


class _FakeSessionCtx:
    def __init__(self, session: SimpleNamespace | None = None) -> None:
        self._session = session or _fake_session()

    async def __aenter__(self) -> SimpleNamespace:
        return self._session

    async def __aexit__(self, *_args: object) -> None:
        return None


class _RecordingProvider:
    def __init__(self, model_name: str = "text-embedding-3-small") -> None:
        self.model_name = model_name
        self.calls: list[tuple[list[str], str]] = []
        self.aclose = AsyncMock()

    async def embed_texts(self, texts, *, task_type: str = "document"):
        self.calls.append((list(texts), task_type))
        return [[0.25] * 1024 for _ in texts]


def _wire_cli(
    monkeypatch: pytest.MonkeyPatch,
    *,
    settings: Settings | None = None,
    service_cls: type[object] | None = None,
    repo: object | None = None,
) -> tuple[list[Settings], list[_RecordingProvider], AsyncMock]:
    factory_calls: list[Settings] = []
    providers: list[_RecordingProvider] = []
    dispose_mock = AsyncMock()

    def make_provider(cfg: Settings) -> _RecordingProvider:
        factory_calls.append(cfg)
        provider = _RecordingProvider()
        providers.append(provider)
        return provider

    monkeypatch.setattr(kb_cli, "get_settings", lambda: settings or _settings())
    monkeypatch.setattr(kb_cli, "get_session_factory", lambda: lambda: _FakeSessionCtx())
    monkeypatch.setattr(kb_cli, "get_engine", lambda: SimpleNamespace(dispose=dispose_mock))
    monkeypatch.setattr(kb_cli, "create_embedding_provider", make_provider)
    if service_cls is not None:
        monkeypatch.setattr(kb_cli, "KnowledgeService", service_cls)
    if repo is not None:
        monkeypatch.setattr(kb_service_module, "KnowledgeRepository", lambda _session: repo)
    return factory_calls, providers, dispose_mock


def test_list_and_delete_skip_embedding_provider_creation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bot_id = uuid4()
    doc_id = uuid4()
    sample_doc = _make_doc(bot_id, doc_id)
    repo = AsyncMock()
    repo.list_documents_for_bot.return_value = [sample_doc]
    repo.delete_document.return_value = True

    factory_calls, _providers, dispose_mock = _wire_cli(monkeypatch, repo=repo)

    assert kb_cli.main(["list", "--bot-id", str(bot_id)]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [item["id"] for item in listed] == [str(doc_id)]

    assert kb_cli.main(["delete", "--bot-id", str(bot_id), "--document-id", str(doc_id)]) == 0
    deleted = json.loads(capsys.readouterr().out)
    assert deleted == {"deleted": str(doc_id)}

    assert factory_calls == []
    assert dispose_mock.await_count == 2


def test_ingest_forwards_metadata_and_replace_and_closes_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bot_id = uuid4()
    doc_id = uuid4()
    sample_file = tmp_path / "policy.txt"
    sample_file.write_text("Updated policy.", encoding="utf-8")
    recorded: dict[str, object] = {}

    class SpyService:
        def __init__(self, _settings: Settings) -> None:
            pass

        async def create_document(
            self,
            _session: object,
            req_bot_id,
            filename: str,
            raw_bytes: bytes,
            provider,
            *,
            metadata=None,
            replace_existing: bool = False,
        ):
            recorded["bot_id"] = req_bot_id
            recorded["filename"] = filename
            recorded["raw_bytes"] = raw_bytes
            recorded["metadata"] = metadata
            recorded["replace_existing"] = replace_existing
            await provider.embed_texts(["Updated policy."], task_type="document")
            return _make_doc(req_bot_id, doc_id, filename=filename)

    factory_calls, providers, dispose_mock = _wire_cli(monkeypatch, service_cls=SpyService)

    exit_code = kb_cli.main(
        [
            "ingest",
            "--bot-id",
            str(bot_id),
            "--metadata",
            '{"env": "prod", "tier": 2}',
            "--replace",
            str(sample_file),
        ]
    )

    assert exit_code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["filename"] == "policy.txt"
    assert recorded == {
        "bot_id": bot_id,
        "filename": "policy.txt",
        "raw_bytes": b"Updated policy.",
        "metadata": {"env": "prod", "tier": 2},
        "replace_existing": True,
    }
    assert len(factory_calls) == 1
    providers[0].aclose.assert_awaited_once()
    dispose_mock.assert_awaited_once()


@pytest.mark.parametrize(
    "case",
    ["missing", "directory", "oversized", "bad_json", "non_object_json"],
)
def test_ingest_validates_inputs_and_bounds_reads_before_provider_init(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: str,
) -> None:
    bot_id = uuid4()
    max_bytes = 16
    target = tmp_path / "doc.txt"
    metadata_args: list[str] = []
    read_sizes: list[int] = []

    if case == "missing":
        target = tmp_path / "does-not-exist.txt"
    elif case == "directory":
        target.mkdir()
    elif case == "oversized":
        target.write_bytes(b"x" * (max_bytes + 10))
        real_open = Path.open

        def spy_open(self: Path, *args: object, **kwargs: object):
            handle = real_open(self, *args, **kwargs)  # type: ignore[arg-type]
            if self == target and args and args[0] == "rb":
                real_read = handle.read

                def bounded_read(size: int = -1) -> bytes:
                    read_sizes.append(size)
                    return real_read(size)

                handle.read = bounded_read  # type: ignore[method-assign]
            return handle

        monkeypatch.setattr(Path, "open", spy_open)
    elif case == "bad_json":
        target.write_text("Small text.", encoding="utf-8")
        metadata_args = ["--metadata", "{not-json"]
    elif case == "non_object_json":
        target.write_text("Small text.", encoding="utf-8")
        metadata_args = ["--metadata", '["list"]']

    create_doc = AsyncMock()

    class GuardService:
        def __init__(self, _settings: Settings) -> None:
            pass

        create_document = create_doc

    factory_calls, _providers, dispose_mock = _wire_cli(
        monkeypatch,
        settings=_settings(kb_max_document_bytes=max_bytes),
        service_cls=GuardService,
    )

    exit_code = kb_cli.main(["ingest", "--bot-id", str(bot_id), *metadata_args, str(target)])

    assert exit_code == 1
    assert "Error:" in capsys.readouterr().err
    assert factory_calls == []
    create_doc.assert_not_awaited()
    dispose_mock.assert_awaited_once()
    if case == "oversized":
        assert read_sizes == [max_bytes + 1]


def test_ingest_idempotent_noop_skips_provider_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bot_id = uuid4()
    doc_id = uuid4()
    openai_fp = compute_embedding_fingerprint("openai", "text-embedding-3-small", 1024)
    existing_doc = _make_doc(
        bot_id,
        doc_id,
        filename="policy.txt",
        content="Same policy.",
        embedding_fingerprint=openai_fp,
    )
    sample_file = tmp_path / "policy.txt"
    sample_file.write_text("Same policy.", encoding="utf-8")

    repo = AsyncMock()
    repo.get_document_by_filename.return_value = existing_doc
    factory_calls, _providers, dispose_mock = _wire_cli(monkeypatch, repo=repo)

    exit_code = kb_cli.main(
        [
            "ingest",
            "--bot-id",
            str(bot_id),
            "--metadata",
            '{"env": "prod"}',
            "--replace",
            str(sample_file),
        ]
    )

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["id"] == str(doc_id)
    assert factory_calls == []
    dispose_mock.assert_awaited_once()


def test_reindex_skips_provider_when_empty_and_returns_nonzero_on_failures(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bot_id = uuid4()
    repo = AsyncMock()
    repo.list_documents_for_bot.return_value = []
    factory_calls, _providers, dispose_mock = _wire_cli(monkeypatch, repo=repo)

    assert kb_cli.main(["reindex", "--bot-id", str(bot_id)]) == 0
    empty_summary = json.loads(capsys.readouterr().out)
    assert empty_summary["total_documents"] == 0
    assert factory_calls == []
    dispose_mock.assert_awaited_once()

    doc_id = uuid4()

    class FailingReindexService:
        def __init__(self, _settings: Settings) -> None:
            pass

        async def reindex_bot(self, req_bot_id, _provider, *, session_factory):
            del session_factory
            return KnowledgeReindexResponse(
                bot_id=req_bot_id,
                total_documents=1,
                reindexed_count=0,
                skipped_count=0,
                failed_count=1,
                results=[
                    KnowledgeReindexItemResult(
                        document_id=doc_id,
                        filename="bad.txt",
                        status="failed",
                        chunk_count=1,
                        error="Embedding provider error.",
                    )
                ],
            )

    factory_calls, _providers, dispose_mock = _wire_cli(
        monkeypatch, service_cls=FailingReindexService
    )
    assert kb_cli.main(["reindex", "--bot-id", str(bot_id)]) == 1
    failed_summary = json.loads(capsys.readouterr().out)
    assert failed_summary["failed_count"] == 1
    assert factory_calls == []
    dispose_mock.assert_awaited_once()


def test_query_skips_provider_for_empty_kb_and_closes_when_indexed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bot_id = uuid4()
    openai_fp = compute_embedding_fingerprint("openai", "text-embedding-3-small", 1024)
    repo = AsyncMock()
    repo.list_indexed_embedding_identities.return_value = []
    factory_calls, _providers, dispose_mock = _wire_cli(monkeypatch, repo=repo)

    assert kb_cli.main(["query", "--bot-id", str(bot_id), "refund window"]) == 0
    empty_result = json.loads(capsys.readouterr().out)
    assert empty_result == {"chunks": [], "formatted_context": None}
    assert factory_calls == []
    dispose_mock.assert_awaited_once()

    repo.list_indexed_embedding_identities.return_value = [("text-embedding-3-small", openai_fp)]
    repo.search_similar_chunks.return_value = []
    factory_calls, providers, dispose_mock = _wire_cli(monkeypatch, repo=repo)

    assert kb_cli.main(["query", "--bot-id", str(bot_id), "refund window"]) == 0
    indexed_result = json.loads(capsys.readouterr().out)
    assert indexed_result == {"chunks": [], "formatted_context": None}
    assert len(factory_calls) == 1
    assert providers[0].calls == [(["refund window"], "query")]
    providers[0].aclose.assert_awaited_once()
    dispose_mock.assert_awaited_once()

    other_fp = compute_embedding_fingerprint("gemini", "gemini-embedding-001", 1024)
    repo.list_indexed_embedding_identities.return_value = [("gemini-embedding-001", other_fp)]
    factory_calls, _providers, dispose_mock = _wire_cli(monkeypatch, repo=repo)

    assert kb_cli.main(["query", "--bot-id", str(bot_id), "refund window"]) == 1
    assert "Reindex this bot's knowledge base." in capsys.readouterr().err
    assert factory_calls == []
    dispose_mock.assert_awaited_once()


def test_main_redacts_secrets_from_stderr_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bot_id = uuid4()

    async def boom(_args):
        raise RuntimeError("Upstream failed with api_key=super-secret-value")

    monkeypatch.setattr(kb_cli, "_run_command", boom)

    exit_code = kb_cli.main(["list", "--bot-id", str(bot_id)])

    stderr = capsys.readouterr().err
    assert exit_code == 1
    assert "super-secret-value" not in stderr
    assert "[REDACTED]" in stderr
