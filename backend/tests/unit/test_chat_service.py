"""Database-backed chat orchestration tests with Redis and providers mocked."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import JSON, MetaData, event, literal, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database.repositories.message_repository import MessageRepository
from app.integrations.ai_provider import AIProviderError
from app.models import Bot, ChatRequest, Conversation, Message, User
from app.schemas.auth import SessionClaims
from app.services import chat_service, knowledge_service
from app.services.auth_service import SessionInactiveError
from app.services.chat_service import ChatRequestConflict, ChatRequestInProgress, ChatService
from app.services.conversation_service import (
    ConversationNotFoundError,
    delete_anonymous_session_conversations,
)
from app.services.rate_limit_service import RateLimitExceeded


@pytest.fixture
async def chat_database() -> AsyncIterator[
    tuple[async_sessionmaker[AsyncSession], SessionClaims, UUID]
]:
    postgres = os.environ.get("CHAT_AUDIT_POSTGRES_URL")
    if postgres:
        url = make_url(postgres)
        if url.get_backend_name() != "postgresql" or not (url.database or "").startswith(
            "chatbot_live_test_"
        ):
            pytest.fail("Use a disposable, migrated chatbot_live_test_* PostgreSQL database.")
        engine = create_async_engine(url)
    else:
        engine = create_async_engine("sqlite+aiosqlite://")

        @event.listens_for(engine.sync_engine, "connect")
        def enable_foreign_keys(connection, _record) -> None:
            connection.execute("PRAGMA foreign_keys = ON")

    try:
        if not postgres:
            # Use SQLite equivalents for the PostgreSQL JSONB columns.
            metadata = MetaData()
            for model in (User, Bot, Conversation, Message, ChatRequest):
                model.__table__.to_metadata(metadata)
            for column in (
                metadata.tables["bots"].c.configuration,
                metadata.tables["conversations"].c.metadata,
            ):
                column.type = JSON()
                column.server_default = None
            async with engine.begin() as connection:
                await connection.run_sync(metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        owner = User(email=f"operator-{uuid4()}@example.test", hashed_password="fake-hash")
        bot = Bot(owner=owner, name="Test bot", model="test", system_prompt="Answer clearly.")
        session_id = uuid4()
        conversation = Conversation(bot=bot, external_session_id=session_id)
        async with sessions.begin() as session:
            session.add(conversation)
        claims = SessionClaims(bot_id=bot.id, session_id=session_id, session_kind="anonymous")
        yield sessions, claims, conversation.id
    finally:
        await engine.dispose()


@pytest.fixture
def provider_mocks(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    settings = SimpleNamespace(demo_replies=False, demo_bot_id=None)
    monkeypatch.setattr(chat_service, "get_settings", lambda: settings)
    active = AsyncMock(return_value=True)
    limit = AsyncMock()
    retrieve = AsyncMock(return_value=SimpleNamespace(formatted_context="Order information."))
    knowledge = SimpleNamespace(retrieve_relevant_context=retrieve)
    llm = SimpleNamespace(generate_response=AsyncMock(return_value="It is on the way."))
    monkeypatch.setattr(chat_service, "is_session_active", active)
    monkeypatch.setattr(chat_service, "enforce_session_request_limits", limit)
    monkeypatch.setattr(chat_service, "KnowledgeService", lambda: knowledge)
    return SimpleNamespace(
        active=active, limit=limit, retrieve=retrieve, llm=llm, settings=settings
    )


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Hey!", "Hey!"),
        ("  HELLO 👋 ", "Hello!"),
        ("Hii", "Hi there!"),
        ("how   are you?", "I'm doing well"),
        ("Thanks!", "You're welcome!"),
        ("bye", "Bye!"),
        ("Where is my order?", "I'm a demo bot."),
    ],
)
def test_demo_replies(content: str, expected: str) -> None:
    assert chat_service._demo_reply(content).startswith(expected)


@pytest.mark.asyncio
async def test_demo_reply_is_saved_once_without_retrieval_or_generation(
    chat_database, provider_mocks
):
    sessions, claims, conversation_id = chat_database
    provider_mocks.settings.demo_replies = True
    provider_mocks.settings.demo_bot_id = claims.bot_id
    request_id = uuid4()
    for _ in range(2):
        async with sessions() as session:
            await ChatService().send_message(
                session, claims, conversation_id, "hey", provider_mocks.llm, request_id=request_id
            )
    async with sessions() as session:
        history = await MessageRepository(session).list_for_conversation(conversation_id)
        assert [(m.role, m.content) for m in history] == [
            ("user", "hey"),
            ("assistant", "Hey! How's it going?"),
        ]
    provider_mocks.limit.assert_awaited_once_with(claims.bot_id, claims.session_id)
    provider_mocks.retrieve.assert_not_awaited()
    provider_mocks.llm.generate_response.assert_not_awaited()


@pytest.mark.asyncio
async def test_demo_mode_does_not_change_other_bots(chat_database, provider_mocks):
    sessions, claims, conversation_id = chat_database
    provider_mocks.settings.demo_replies = True
    provider_mocks.settings.demo_bot_id = uuid4()
    async with sessions() as session:
        _, reply = await ChatService().send_message(
            session, claims, conversation_id, "hello", provider_mocks.llm
        )
    assert reply.content == "It is on the way."
    provider_mocks.retrieve.assert_awaited_once()
    provider_mocks.llm.generate_response.assert_awaited_once()


@pytest.mark.asyncio
async def test_message_pages_are_stable_scoped_and_exclusive(chat_database):
    sessions, claims, conversation_id = chat_database
    when = datetime.now(UTC)
    async with sessions.begin() as session:
        repo = MessageRepository(session)
        other = Conversation(bot_id=claims.bot_id, external_session_id=uuid4())
        session.add(other)
        await session.flush()
        foreign = await repo.create(
            conversation_id=other.id, role="user", content="Other", created_at=when
        )
        rows = [
            await repo.create(
                conversation_id=conversation_id, role="user", content=str(i), created_at=when
            )
            for i in range(5)
        ]
        expected = sorted(rows, key=lambda row: row.id)
        latest = await repo.list_for_conversation(conversation_id, limit=2)
        assert latest == expected[-2:]
        prior = await repo.list_for_conversation(conversation_id, limit=2, before=latest[0].id)
        assert prior == expected[1:3]
        assert await repo.list_for_conversation(conversation_id, before=prior[0].id) == expected[:1]
        assert await repo.list_for_conversation(conversation_id, before=foreign.id) == []
        assert await repo.list_for_conversation(conversation_id, before=uuid4()) == []


@pytest.mark.asyncio
async def test_generation_fits_recent_pairs_around_prompt_knowledge_and_reply(
    chat_database, provider_mocks, monkeypatch
):
    sessions, claims, conversation_id = chat_database
    when = datetime.now(UTC)
    async with sessions.begin() as session:
        repo = MessageRepository(session)
        for i in range(48):
            await repo.create(
                conversation_id=conversation_id,
                role="assistant" if i % 2 else "user",
                content=str(i),
                created_at=when + timedelta(seconds=i),
            )
    async with sessions() as session:

        async def generate():
            await chat_service._generate_reply(
                session, claims.bot_id, conversation_id, "latest", provider_mocks.llm, None
            )
            return [
                item["content"] for item in provider_mocks.llm.generate_response.await_args.args[0]
            ]

        assert await generate() == [str(i) for i in range(8, 48)] + ["latest"]
        prompt = chat_service.LLMService.format_system_prompt(
            "Answer clearly.", "Order information."
        )
        monkeypatch.setattr(
            chat_service,
            "_CONTEXT_CHARACTERS",
            len(prompt) + chat_service._REPLY_RESERVE + len("latest") + 6,
        )
        assert await generate() == ["46", "47", "latest"]
        provider_mocks.retrieve.return_value.formatted_context = "longer context" * 200
        assert await generate() == ["latest"]


@pytest.mark.asyncio
async def test_send_uses_existing_history_and_replays_a_completed_pair(
    chat_database,
    provider_mocks,
) -> None:
    sessions, claims, conversation_id = chat_database
    request_id = uuid4()
    async with sessions.begin() as session:
        await MessageRepository(session).create(
            conversation_id=conversation_id, role="assistant", content="Earlier reply"
        )
    async with sessions() as session:
        user, assistant = await ChatService().send_message(
            session,
            claims,
            conversation_id,
            "Track order",
            provider_mocks.llm,
            request_id=request_id,
        )
    async with sessions() as session:
        # Model a new HTTP request after the original response was lost.
        replay = await ChatService().send_message(
            session,
            claims,
            conversation_id,
            "Track order",
            provider_mocks.llm,
            request_id=request_id,
        )
        assert [message.id for message in replay] == [user.id, assistant.id]
        history = await MessageRepository(session).list_for_conversation(conversation_id)
        assert [message.content for message in history] == [
            "Earlier reply",
            "Track order",
            "It is on the way.",
        ]
    provider_mocks.llm.generate_response.assert_awaited_once_with(
        [
            {"role": "assistant", "content": "Earlier reply"},
            {"role": "user", "content": "Track order"},
        ],
        system_prompt="Answer clearly.",
        retrieved_context="Order information.",
    )
    async with sessions() as session:
        with pytest.raises(ChatRequestConflict):
            await ChatService().send_message(
                session,
                claims,
                conversation_id,
                "Different message",
                provider_mocks.llm,
                request_id=request_id,
            )
    assert provider_mocks.limit.await_count == 1


@pytest.mark.parametrize("stage", ["retrieval", "generation", "assistant_write"])
@pytest.mark.asyncio
async def test_failure_leaves_empty_history_and_same_id_can_retry(
    chat_database,
    provider_mocks,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    sessions, claims, conversation_id = chat_database
    request_id = uuid4()
    original_create = MessageRepository.create

    async def fail_assistant_write(repo, **kwargs):
        if kwargs["role"] == "assistant":
            raise RuntimeError("send failed")
        return await original_create(repo, **kwargs)

    if stage == "retrieval":
        provider_mocks.retrieve.side_effect = RuntimeError("send failed")
    elif stage == "generation":
        provider_mocks.llm.generate_response.side_effect = RuntimeError("send failed")
    else:
        monkeypatch.setattr(MessageRepository, "create", fail_assistant_write)
    async with sessions() as session:
        with pytest.raises(RuntimeError, match="send failed"):
            await ChatService().send_message(
                session,
                claims,
                conversation_id,
                "Hello",
                provider_mocks.llm,
                request_id=request_id,
            )
        assert await MessageRepository(session).list_for_conversation(conversation_id) == []
        row = await session.get_one(ChatRequest, (conversation_id, request_id))
        assert row.user_message_id is row.assistant_message_id is row.lease_id is None

    monkeypatch.setattr(MessageRepository, "create", original_create)
    provider_mocks.retrieve.side_effect = None
    provider_mocks.llm.generate_response.side_effect = None
    async with sessions() as session:
        replies = await ChatService().send_message(
            session,
            claims,
            conversation_id,
            "Hello",
            provider_mocks.llm,
            request_id=request_id,
        )
        assert len(replies) == 2
        assert len(await MessageRepository(session).list_for_conversation(conversation_id)) == 2
    assert provider_mocks.limit.await_count == 2


@pytest.mark.asyncio
async def test_retrieval_ai_provider_error_aborts_before_llm_and_persistence(
    chat_database,
    provider_mocks,
) -> None:
    sessions, claims, conversation_id = chat_database
    request_id = uuid4()
    provider_mocks.retrieve.side_effect = AIProviderError("private embedding failure")

    async with sessions() as session:
        with pytest.raises(AIProviderError):
            await ChatService().send_message(
                session,
                claims,
                conversation_id,
                "What is the return policy?",
                provider_mocks.llm,
                request_id=request_id,
            )
        assert await MessageRepository(session).list_for_conversation(conversation_id) == []
        row = await session.get_one(ChatRequest, (conversation_id, request_id))
        assert row.user_message_id is None
        assert row.assistant_message_id is None
        assert row.lease_id is None
        assert row.lease_expires_at is None

    provider_mocks.llm.generate_response.assert_not_awaited()


@pytest.mark.parametrize("expire_lease", [False, True])
@pytest.mark.asyncio
async def test_overlapping_requests_and_recovery_from_an_expired_lease(
    chat_database,
    provider_mocks,
    expire_lease: bool,
) -> None:
    sessions, claims, conversation_id = chat_database
    request_id = uuid4()
    started = asyncio.Event()
    resume = asyncio.Event()

    async def paused_generation(*_args, **_kwargs):
        started.set()
        await resume.wait()
        return "First attempt"

    first = SimpleNamespace(generate_response=paused_generation)

    async def send(llm):
        async with sessions() as session:
            return await ChatService().send_message(
                session,
                claims,
                conversation_id,
                "Hello",
                llm,
                request_id=request_id,
            )

    async with asyncio.timeout(5):
        pending = asyncio.create_task(send(first))
        try:
            await started.wait()
            async with sessions() as session:
                assert await MessageRepository(session).list_for_conversation(conversation_id) == []
            if expire_lease:
                async with sessions.begin() as session:
                    await session.execute(
                        update(ChatRequest)
                        .where(ChatRequest.conversation_id == conversation_id)
                        .values(lease_expires_at=0)
                    )
                await send(provider_mocks.llm)
            else:
                with pytest.raises(ChatRequestInProgress):
                    await send(provider_mocks.llm)
                provider_mocks.llm.generate_response.assert_not_called()
        finally:
            resume.set()
            _, response = await pending

    async with sessions() as session:
        history = await MessageRepository(session).list_for_conversation(conversation_id)
        reply = "It is on the way." if expire_lease else "First attempt"
        assert [message.content for message in history] == ["Hello", reply]
        assert response.id == history[-1].id
    assert provider_mocks.limit.await_count == (2 if expire_lease else 1)


@pytest.mark.skipif(not os.environ.get("CHAT_AUDIT_POSTGRES_URL"), reason="requires PostgreSQL")
@pytest.mark.asyncio
async def test_simultaneous_first_attempts_choose_one_postgresql_lease(
    chat_database,
    provider_mocks,
):
    sessions, claims, conversation_id = chat_database
    request_id = uuid4()
    resume = asyncio.Event()

    async def paused_generation(*_args, **_kwargs):
        await resume.wait()
        return "One reply"

    provider_mocks.llm.generate_response.side_effect = paused_generation

    async def send():
        async with sessions() as session:
            return await ChatService().send_message(
                session,
                claims,
                conversation_id,
                "Hello",
                provider_mocks.llm,
                request_id=request_id,
            )

    async with asyncio.timeout(5):
        attempts = [asyncio.create_task(send()), asyncio.create_task(send())]
        try:
            done, waiting = await asyncio.wait(attempts, return_when=asyncio.FIRST_COMPLETED)
            assert len(done) == len(waiting) == 1
            assert isinstance(next(iter(done)).exception(), ChatRequestInProgress)
        finally:
            resume.set()
            await asyncio.gather(*attempts, return_exceptions=True)
    provider_mocks.llm.generate_response.assert_awaited_once()
    async with sessions() as session:
        history = await MessageRepository(session).list_for_conversation(conversation_id)
        assert [message.content for message in history] == ["Hello", "One reply"]


@pytest.mark.parametrize(
    "failure", [SessionInactiveError, ConversationNotFoundError, RateLimitExceeded]
)
@pytest.mark.asyncio
async def test_access_and_rate_checks_precede_reservation_and_provider_calls(
    chat_database,
    provider_mocks,
    failure,
) -> None:
    sessions, claims, conversation_id = chat_database
    records = select(ChatRequest).where(ChatRequest.conversation_id == conversation_id)
    if failure is SessionInactiveError:
        provider_mocks.active.return_value = False
    elif failure is ConversationNotFoundError:
        conversation_id = uuid4()
    else:
        provider_mocks.limit.side_effect = RateLimitExceeded("session", 5)
    async with sessions() as session:
        with pytest.raises(failure):
            await ChatService().send_message(
                session, claims, conversation_id, "Hello", provider_mocks.llm
            )
        assert list(await session.scalars(records)) == []
    provider_mocks.retrieve.assert_not_awaited()
    provider_mocks.llm.generate_response.assert_not_awaited()
    if failure is not RateLimitExceeded:
        provider_mocks.limit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["retrieval", "generation"])
async def test_provider_deadlines_release_request(
    chat_database,
    provider_mocks,
    monkeypatch,
    stage,
):
    sessions, claims, conversation_id = chat_database

    async def stalled_provider(*_args, **_kwargs):
        await asyncio.Event().wait()

    if stage == "retrieval":
        provider_mocks.retrieve.side_effect = stalled_provider
        monkeypatch.setattr(chat_service, "_RETRIEVAL_TIMEOUT_SECONDS", 0.1)
    else:
        provider_mocks.llm.generate_response.side_effect = stalled_provider
        monkeypatch.setattr(chat_service, "_GENERATION_TIMEOUT_SECONDS", 0.1)
    async with sessions() as session:
        with pytest.raises(AIProviderError, match="timed out"):
            await ChatService().send_message(
                session, claims, conversation_id, "Hello", provider_mocks.llm
            )
        records = select(ChatRequest).where(ChatRequest.conversation_id == conversation_id)
        request = (await session.scalars(records)).one()
        assert request.lease_id is request.user_message_id is request.assistant_message_id is None


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["embedding", "generation"])
async def test_other_chat_can_use_database_while_provider_is_paused(
    chat_database,
    provider_mocks,
    monkeypatch,
    stage,
):
    sessions, claims, conversation_id = chat_database
    started, resume = asyncio.Event(), asyncio.Event()
    checked_out = set()
    async with sessions() as session:
        engine = session.get_bind()

    @event.listens_for(engine, "checkout")
    def record_checkout(_connection, record, _proxy):
        checked_out.add(record)

    @event.listens_for(engine, "checkin")
    def record_checkin(_connection, record):
        checked_out.discard(record)

    class QueryRepository:
        def __init__(self, session: AsyncSession) -> None:
            self.session = session

        async def list_indexed_embedding_identities(self, bot_id):
            assert bot_id == claims.bot_id
            exists = await self.session.scalar(select(literal(True)))
            return [("fake-embed-v1", None)] if exists else []

        async def search_similar_chunks(self, bot_id, _vector, **_options):
            assert bot_id == claims.bot_id
            await self.session.execute(select(literal(1)))
            return []

    async def embed(texts, *, task_type):
        assert task_type == "query"
        if stage == "embedding" and texts == ["slow"]:
            started.set()
            await resume.wait()
        return [[0.25] * 1024]

    async def generate(messages, **_kwargs):
        if stage == "generation" and messages[-1]["content"] == "slow":
            started.set()
            await resume.wait()
        return "Reply"

    monkeypatch.setattr(knowledge_service, "KnowledgeRepository", QueryRepository)
    retrieval = knowledge_service.KnowledgeService(
        SimpleNamespace(
            kb_retrieval_top_k=5,
            kb_retrieval_min_similarity=0.30,
            kb_retrieval_max_context_chars=6000,
        )
    )
    monkeypatch.setattr(chat_service, "KnowledgeService", lambda: retrieval)
    provider_mocks.llm.generate_response.side_effect = generate
    embedding = SimpleNamespace(model_name="fake-embed-v1", embed_texts=embed)

    async def send(content):
        async with sessions() as session:
            return await ChatService().send_message(
                session, claims, conversation_id, content, provider_mocks.llm, embedding
            )

    async with asyncio.timeout(5):
        pending = asyncio.create_task(send("slow"))
        try:
            await started.wait()
            assert not checked_out
            other_user, other_reply = await send("fast")
            assert (other_user.content, other_reply.content) == ("fast", "Reply")
            assert not checked_out
        finally:
            resume.set()
            await pending
    assert not checked_out


@pytest.mark.asyncio
@pytest.mark.parametrize("interrupt", ["cancel", "revoke", "delete"])
async def test_interrupted_generation_cannot_write_messages(
    chat_database,
    provider_mocks,
    interrupt,
):
    sessions, claims, conversation_id = chat_database
    started, resume = asyncio.Event(), asyncio.Event()

    async def generate(*_args, **_kwargs):
        started.set()
        await resume.wait()
        return "Discard this reply"

    provider_mocks.llm.generate_response.side_effect = generate

    async def send():
        async with sessions() as session:
            return await ChatService().send_message(
                session, claims, conversation_id, "Hello", provider_mocks.llm
            )

    async with asyncio.timeout(5):
        pending = asyncio.create_task(send())
        try:
            await started.wait()
            if interrupt == "cancel":
                expected = asyncio.CancelledError
                pending.cancel()
            elif interrupt == "revoke":
                expected = SessionInactiveError
                provider_mocks.active.return_value = False
            else:
                expected = ConversationNotFoundError
                async with sessions() as session:
                    await delete_anonymous_session_conversations(
                        session, claims.bot_id, claims.session_id
                    )
            resume.set()
            with pytest.raises(expected):
                await pending
        finally:
            resume.set()
            await asyncio.gather(pending, return_exceptions=True)

    async with sessions() as session:
        assert await MessageRepository(session).list_for_conversation(conversation_id) == []
        records = select(ChatRequest).where(ChatRequest.conversation_id == conversation_id)
        request = (await session.scalars(records)).one_or_none()
        if interrupt == "delete":
            assert request is None
        else:
            assert request is not None
            assert request.lease_id is None
            assert request.user_message_id is request.assistant_message_id is None


@pytest.mark.asyncio
async def test_ending_anonymous_session_deletes_request_records(chat_database, provider_mocks):
    sessions, claims, conversation_id = chat_database
    async with sessions() as session:
        await ChatService().send_message(
            session, claims, conversation_id, "Hello", provider_mocks.llm
        )
        assert (
            await delete_anonymous_session_conversations(session, claims.bot_id, claims.session_id)
            == 1
        )
        records = select(ChatRequest).where(ChatRequest.conversation_id == conversation_id)
        assert list(await session.scalars(records)) == []
