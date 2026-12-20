"""Focused tests for the database models, async session dependency, and migration."""

from collections.abc import AsyncGenerator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects.postgresql import JSONB

from app.database import session as session_module
from app.database.base import Base
from app.models import (
    Bot,
    ChatRequest,
    Conversation,
    KnowledgeChunk,
    KnowledgeDocument,
    Message,
    User,
)


def test_models_register_required_tables_indexes_and_relationships() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "bots",
        "conversations",
        "messages",
        "chat_requests",
        "knowledge_documents",
        "knowledge_chunks",
    }
    assert User.__table__.c.email.unique is True
    assert Conversation.__table__.c.user_id.nullable is True
    assert isinstance(Conversation.__table__.c.metadata.type, JSONB)
    assert isinstance(Bot.__table__.c.configuration.type, JSONB)
    assert isinstance(KnowledgeDocument.__table__.c.metadata.type, JSONB)
    assert isinstance(KnowledgeChunk.__table__.c.metadata.type, JSONB)
    assert KnowledgeDocument.__table__.c.embedding_fingerprint.nullable is True
    assert {"bots", "conversations"} <= set(User.__mapper__.relationships.keys())
    assert {"owner", "conversations", "knowledge_documents"} <= set(
        Bot.__mapper__.relationships.keys()
    )
    assert {"bot", "user", "messages"} <= set(Conversation.__mapper__.relationships.keys())
    assert "conversation" in Message.__mapper__.relationships
    assert {"bot", "chunks"} <= set(KnowledgeDocument.__mapper__.relationships.keys())
    assert "document" in KnowledgeChunk.__mapper__.relationships
    assert list(ChatRequest.__table__.primary_key.columns.keys()) == [
        "conversation_id",
        "request_id",
    ]

    indexes = {
        table: {index.name for index in Base.metadata.tables[table].indexes}
        for table in ("conversations", "messages", "knowledge_documents", "knowledge_chunks")
    }
    assert indexes["conversations"] == {
        "ix_conversations_bot_id",
        "ix_conversations_user_id",
        "ix_conversations_external_session_id",
    }
    assert indexes["messages"] == {"ix_messages_conversation_id", "ix_messages_created_at"}
    assert indexes["knowledge_documents"] == {
        "ix_knowledge_documents_bot_id",
        "ix_knowledge_documents_bot_sha256",
    }
    assert indexes["knowledge_chunks"] == {
        "ix_knowledge_chunks_bot_id",
        "ix_knowledge_chunks_document_id",
        "ix_knowledge_chunks_embedding_hnsw",
    }


@pytest.mark.asyncio
async def test_session_dependency_yields_and_closes_mock_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeSession:
        closed = False

    fake_session = FakeSession()

    class FakeSessionContext:
        async def __aenter__(self) -> FakeSession:
            return fake_session

        async def __aexit__(self, *_: object) -> None:
            fake_session.closed = True

    def fake_factory() -> FakeSessionContext:
        return FakeSessionContext()

    monkeypatch.setattr(session_module, "get_session_factory", lambda: fake_factory)
    dependency: AsyncGenerator[Any, None] = session_module.get_session()

    assert await anext(dependency) is fake_session
    await dependency.aclose()
    assert fake_session.closed is True


@pytest.mark.asyncio
async def test_engine_uses_configured_async_postgresql_url_without_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        session_module,
        "get_settings",
        lambda: SimpleNamespace(database_url="postgresql+psycopg://user:pass@localhost/test"),
    )
    session_module.get_session_factory.cache_clear()
    session_module.get_engine.cache_clear()

    engine = session_module.get_engine()
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert session_module.get_session_factory().kw["expire_on_commit"] is False
    finally:
        await engine.dispose()
        session_module.get_session_factory.cache_clear()
        session_module.get_engine.cache_clear()


def test_initial_migration_renders_expected_postgresql_schema_offline(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_env = {
        "DATABASE_URL": "postgresql+psycopg://fake:fake@localhost/chatbot",
        "REDIS_URL": "redis://localhost:6379/0",
        "OPERATOR_EMAIL": "operator@example.com",
        "JWT_SECRET": "x" * 32,
        "SESSION_TOKEN_SECRET": "y" * 32,
        "ALLOWED_ORIGINS": '["http://localhost"]',
    }
    for name, value in fake_env.items():
        monkeypatch.setenv(name, value)

    backend_dir = Path(__file__).resolve().parents[2]
    config = Config(str(backend_dir / "alembic.ini"))
    command.upgrade(config, "head", sql=True)
    sql = capsys.readouterr().out

    for table in (
        "users",
        "bots",
        "conversations",
        "messages",
        "knowledge_documents",
        "knowledge_chunks",
    ):
        assert f"CREATE TABLE {table}" in sql
    for index in (
        "ix_conversations_bot_id",
        "ix_conversations_user_id",
        "ix_conversations_external_session_id",
        "ix_messages_conversation_id",
        "ix_messages_created_at",
        "ix_knowledge_documents_bot_id",
        "ix_knowledge_documents_bot_sha256",
        "ix_knowledge_chunks_bot_id",
        "ix_knowledge_chunks_document_id",
        "ix_knowledge_chunks_embedding_hnsw",
    ):
        assert index in sql
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql
    assert "VECTOR(1024)" in sql
    assert "vector_cosine_ops" in sql
    assert "JSONB" in sql
    assert "external_session_id" in sql
    assert "ck_messages_role" in sql
    assert "ck_knowledge_documents_source_format" in sql
    assert "embedding_fingerprint" in sql
