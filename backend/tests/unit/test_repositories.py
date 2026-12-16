"""Focused tests for the conversation and message repositories."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.database.repositories.conversation_repository import ConversationRepository
from app.database.repositories.message_repository import MessageRepository
from app.models.conversation import Conversation
from app.models.message import Message


class _ScalarRows:
    def __init__(self, rows: Sequence[Message]) -> None:
        self._rows = rows

    def all(self) -> Sequence[Message]:
        return self._rows


class _FakeSession:
    def __init__(
        self,
        *,
        scalar_result: object = None,
        scalar_rows: Sequence[Message] = (),
    ) -> None:
        self.scalar_result = scalar_result
        self.scalar_rows = scalar_rows
        self.added: list[object] = []
        self.statements: list[object] = []
        self.flush_count = 0
        self.commit_count = 0

    def add(self, instance: object) -> None:
        self.added.append(instance)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1

    async def scalar(self, statement: object) -> object:
        self.statements.append(statement)
        return self.scalar_result

    async def scalars(self, statement: object) -> _ScalarRows:
        self.statements.append(statement)
        return _ScalarRows(self.scalar_rows)

    async def execute(self, statement: object) -> _ScalarRows:
        self.statements.append(statement)
        return _ScalarRows(self.scalar_rows)


@pytest.mark.asyncio
async def test_create_conversation_flushes_with_metadata_and_session_binding() -> None:
    session = _FakeSession()
    bot_id = uuid4()
    session_id = uuid4()
    metadata: dict[str, Any] = {"source": "widget"}

    conversation = await ConversationRepository(session).create(
        bot_id=bot_id,
        external_session_id=session_id,
        metadata=metadata,
    )

    assert session.added == [conversation]
    assert session.flush_count == 1
    assert session.commit_count == 0
    assert isinstance(conversation, Conversation)
    assert conversation.bot_id == bot_id
    assert conversation.user_id is None
    assert conversation.external_session_id == session_id
    assert conversation.conversation_metadata == metadata


@pytest.mark.parametrize(
    ("identity_kwargs", "identity_column"),
    [
        ({"user_id": uuid4()}, "conversations.user_id ="),
        ({"external_user_id": "host-user-1"}, "conversations.external_user_id ="),
        ({"external_session_id": uuid4()}, "conversations.external_session_id ="),
    ],
)
@pytest.mark.asyncio
async def test_get_conversation_requires_bot_and_participant_identity(
    identity_kwargs: dict[str, object], identity_column: str
) -> None:
    expected = Conversation(bot_id=uuid4())
    session = _FakeSession(scalar_result=expected)
    conversation_id = uuid4()
    bot_id = uuid4()

    result = await ConversationRepository(session).get_for_identity(
        conversation_id,
        bot_id,
        **identity_kwargs,  # type: ignore[arg-type]
    )

    statement = session.statements[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert result is expected
    assert "conversations.id =" in sql
    assert "conversations.bot_id =" in sql
    assert identity_column in sql
    assert conversation_id in compiled.params.values()
    assert bot_id in compiled.params.values()


@pytest.mark.asyncio
async def test_get_conversation_requires_identity_and_does_not_query_unscoped() -> None:
    session = _FakeSession()

    with pytest.raises(ValueError, match="participant identity"):
        await ConversationRepository(session).get_for_identity(uuid4(), uuid4())

    assert session.statements == []


@pytest.mark.asyncio
async def test_create_message_flushes_without_committing() -> None:
    session = _FakeSession()
    conversation_id = uuid4()

    message = await MessageRepository(session).create(
        conversation_id=conversation_id,
        role="assistant",
        content="Hello",
        provider_message_id="provider-123",
        token_count=3,
    )

    assert session.added == [message]
    assert session.flush_count == 1
    assert session.commit_count == 0
    assert isinstance(message, Message)
    assert message.conversation_id == conversation_id
    assert message.role == "assistant"
    assert message.content == "Hello"
    assert message.provider_message_id == "provider-123"
    assert message.token_count == 3


@pytest.mark.asyncio
async def test_list_messages_filters_by_conversation_in_stable_time_order() -> None:
    messages = [Message(role="user", content="Hi"), Message(role="assistant", content="Hello")]
    session = _FakeSession(scalar_rows=list(reversed(messages)))
    conversation_id = uuid4()

    result = await MessageRepository(session).list_for_conversation(conversation_id)

    statement = session.statements[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert result == messages
    assert "messages.conversation_id =" in sql
    assert "ORDER BY messages.created_at DESC, messages.id DESC" in sql
    assert conversation_id in compiled.params.values()


@pytest.mark.asyncio
async def test_anonymous_session_cleanup_queries_and_deletes_only_scoped_rows() -> None:
    conversation_id = uuid4()
    bot_id = uuid4()
    session_id = uuid4()
    session = _FakeSession(scalar_rows=[conversation_id])  # type: ignore[list-item]

    ids = await ConversationRepository(session).list_ids_for_anonymous_session(
        bot_id,
        session_id,
    )
    await MessageRepository(session).delete_for_conversations(ids)
    await ConversationRepository(session).delete_by_ids(ids)

    select_sql = str(session.statements[0].compile(dialect=postgresql.dialect()))
    message_delete = session.statements[1].compile(dialect=postgresql.dialect())
    conversation_delete = session.statements[2].compile(dialect=postgresql.dialect())
    assert "conversations.bot_id =" in select_sql
    assert "conversations.external_session_id =" in select_sql
    assert bot_id in session.statements[0].compile(dialect=postgresql.dialect()).params.values()
    assert session_id in session.statements[0].compile(dialect=postgresql.dialect()).params.values()
    assert "messages.conversation_id IN" in str(message_delete)
    assert "conversations.id IN" in str(conversation_delete)
    assert conversation_id in next(iter(message_delete.params.values()))
    assert conversation_id in next(iter(conversation_delete.params.values()))
    assert session.commit_count == 0


@pytest.mark.asyncio
async def test_list_stale_anonymous_sessions_filters_only_inactive_anonymous_chats() -> None:
    bot_id = uuid4()
    session_id = uuid4()
    cutoff = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)
    session = _FakeSession(scalar_rows=[(bot_id, session_id), (bot_id, None)])  # type: ignore[list-item]

    result = await ConversationRepository(session).list_stale_anonymous_sessions(cutoff, limit=25)

    compiled = session.statements[0].compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert result == [(bot_id, session_id)]
    assert "conversations.external_session_id IS NOT NULL" in sql
    assert "conversations.user_id IS NULL" in sql
    assert "conversations.external_user_id IS NULL" in sql
    assert "conversations.updated_at <=" in sql
    assert "max(messages.created_at)" in sql
    assert "SELECT DISTINCT" in sql
    assert cutoff in compiled.params.values()
    assert 25 in compiled.params.values()


@pytest.mark.asyncio
async def test_list_stale_anonymous_sessions_skips_query_for_non_positive_limit() -> None:
    session = _FakeSession()

    result = await ConversationRepository(session).list_stale_anonymous_sessions(
        datetime.now(UTC), limit=0
    )

    assert result == []
    assert session.statements == []
