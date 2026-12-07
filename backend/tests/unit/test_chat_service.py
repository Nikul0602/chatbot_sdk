"""Tests for ChatService authorization, retrieval, and message orchestration."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.models.bot import Bot
from app.schemas.auth import SessionClaims
from app.services import chat_service
from app.services.auth_service import SessionInactiveError
from app.services.chat_service import ChatService
from app.services.conversation_service import ConversationNotFoundError
from app.services.rate_limit_service import RateLimitExceeded


def _anonymous_claims() -> SessionClaims:
    return SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="anonymous",
    )


@pytest.mark.asyncio
async def test_persist_user_message_then_load_full_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = object()
    claims = _anonymous_claims()
    conversation_id = uuid4()
    content = "Where is my order?"
    user_message = SimpleNamespace(role="user", content=content)
    history = [SimpleNamespace(role="user", content="Earlier question"), user_message]
    calls: list[str] = []

    async def persist_message(*args: object) -> object:
        calls.append("persist")
        assert args == (session, claims, conversation_id, content)
        return user_message

    async def load_history(*args: object) -> list[object]:
        calls.append("history")
        assert args == (session, claims, conversation_id)
        return history

    monkeypatch.setattr(chat_service, "add_user_message", persist_message)
    monkeypatch.setattr(chat_service, "get_messages", load_history)

    saved, loaded = await ChatService().persist_user_message_and_load_history(
        session,
        claims,
        conversation_id,
        content,  # type: ignore[arg-type]
    )

    assert calls == ["persist", "history"]
    assert saved is user_message
    assert loaded == history


@pytest.mark.asyncio
async def test_history_is_not_loaded_when_user_message_persistence_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def fail_persist(*_args: object) -> object:
        calls.append("persist")
        raise RuntimeError("persistence failed")

    async def load_history(*_args: object) -> list[object]:
        calls.append("history")
        return []

    monkeypatch.setattr(chat_service, "add_user_message", fail_persist)
    monkeypatch.setattr(chat_service, "get_messages", load_history)

    with pytest.raises(RuntimeError, match="persistence failed"):
        await ChatService().persist_user_message_and_load_history(
            object(),
            _anonymous_claims(),
            uuid4(),
            "Hello",  # type: ignore[arg-type]
        )

    assert calls == ["persist"]


@pytest.mark.asyncio
async def test_send_message_runs_authorization_limits_retrieval_and_persistence_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _anonymous_claims()
    conversation_id = uuid4()
    content = "Where is my order?"
    events: list[str] = []
    bot = SimpleNamespace(system_prompt="Answer clearly.")
    user_message = SimpleNamespace(role="user", content=content)
    history = [
        SimpleNamespace(role="user", content="Earlier question"),
        user_message,
    ]
    assistant_message = SimpleNamespace(role="assistant", content="It is on the way.")
    knowledge = SimpleNamespace(formatted_context="Orders ship within two days.")

    class FakeSession:
        async def get(self, model: type[object], identity: object) -> object:
            events.append("bot")
            assert model is Bot
            assert identity == claims.bot_id
            return bot

    class FakeKnowledgeService:
        async def retrieve_relevant_context(
            self,
            session: object,
            bot_id: object,
            query: str,
            embedding_provider: object,
        ) -> object:
            events.append("retrieve")
            assert session is fake_session
            assert bot_id == claims.bot_id
            assert query == content
            assert embedding_provider is fake_embedding_provider
            return knowledge

    class FakeLLMService:
        async def generate_response(
            self,
            messages: list[object],
            *,
            system_prompt: str,
            retrieved_context: str | None,
        ) -> str:
            events.append("generate")
            assert messages == [
                {"role": "user", "content": "Earlier question"},
                {"role": "user", "content": content},
            ]
            assert system_prompt == bot.system_prompt
            assert retrieved_context == knowledge.formatted_context
            return assistant_message.content

    fake_session = FakeSession()
    fake_embedding_provider = object()

    async def active(received_claims: SessionClaims) -> bool:
        events.append("active")
        assert received_claims is claims
        return True

    async def authorize(
        session: object, received_claims: SessionClaims, requested_id: object
    ) -> object:
        events.append("authorize")
        assert session is fake_session
        assert received_claims is claims
        assert requested_id == conversation_id
        return SimpleNamespace(id=conversation_id)

    async def limit(bot_id: object, session_id: object) -> None:
        events.append("limit")
        assert bot_id == claims.bot_id
        assert session_id == claims.session_id

    async def persist(*args: object) -> object:
        events.append("persist-user")
        assert args == (fake_session, claims, conversation_id, content)
        return user_message

    async def load_history(*args: object) -> list[object]:
        events.append("history")
        assert args == (fake_session, claims, conversation_id)
        return history

    async def persist_assistant(*args: object) -> object:
        events.append("persist-assistant")
        assert args == (fake_session, claims, conversation_id, assistant_message.content)
        return assistant_message

    monkeypatch.setattr(chat_service, "is_session_active", active)
    monkeypatch.setattr(chat_service, "validate_conversation_access", authorize)
    monkeypatch.setattr(chat_service, "enforce_session_request_limits", limit)
    monkeypatch.setattr(chat_service, "add_user_message", persist)
    monkeypatch.setattr(chat_service, "get_messages", load_history)
    monkeypatch.setattr(chat_service, "add_assistant_message", persist_assistant)
    monkeypatch.setattr(chat_service, "KnowledgeService", FakeKnowledgeService)

    saved_user, saved_assistant = await ChatService().send_message(
        fake_session,  # type: ignore[arg-type]
        claims,
        conversation_id,
        content,
        FakeLLMService(),  # type: ignore[arg-type]
        fake_embedding_provider,  # type: ignore[arg-type]
    )

    assert saved_user is user_message
    assert saved_assistant is assistant_message
    assert events == [
        "active",
        "authorize",
        "limit",
        "bot",
        "persist-user",
        "history",
        "retrieve",
        "generate",
        "persist-assistant",
    ]


@pytest.mark.asyncio
async def test_send_message_rejects_inactive_session_before_other_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    async def inactive(_claims: SessionClaims) -> bool:
        events.append("active")
        return False

    async def unexpected(*_args: object, **_kwargs: object) -> object:
        events.append("unexpected")
        raise AssertionError("inactive session continued into chat processing")

    monkeypatch.setattr(chat_service, "is_session_active", inactive)
    monkeypatch.setattr(chat_service, "validate_conversation_access", unexpected)

    with pytest.raises(SessionInactiveError):
        await ChatService().send_message(
            object(),  # type: ignore[arg-type]
            _anonymous_claims(),
            uuid4(),
            "Hello",
            object(),  # type: ignore[arg-type]
        )

    assert events == ["active"]


@pytest.mark.asyncio
async def test_send_message_does_not_charge_or_persist_an_unowned_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    async def active(_claims: SessionClaims) -> bool:
        return True

    async def forbidden(*_args: object) -> object:
        events.append("authorize")
        raise ConversationNotFoundError

    async def unexpected(*_args: object, **_kwargs: object) -> object:
        events.append("unexpected")
        raise AssertionError("unowned conversation continued into chat processing")

    monkeypatch.setattr(chat_service, "is_session_active", active)
    monkeypatch.setattr(chat_service, "validate_conversation_access", forbidden)
    monkeypatch.setattr(chat_service, "enforce_session_request_limits", unexpected)
    monkeypatch.setattr(chat_service, "add_user_message", unexpected)

    with pytest.raises(ConversationNotFoundError):
        await ChatService().send_message(
            object(),  # type: ignore[arg-type]
            _anonymous_claims(),
            uuid4(),
            "Hello",
            object(),  # type: ignore[arg-type]
        )

    assert events == ["authorize"]


@pytest.mark.asyncio
async def test_send_message_does_not_write_or_call_providers_when_rate_limited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _anonymous_claims()
    events: list[str] = []

    async def active(_claims: SessionClaims) -> bool:
        return True

    async def authorize(*_args: object) -> object:
        events.append("authorize")
        return object()

    async def limit(*_args: object) -> None:
        events.append("limit")
        raise RateLimitExceeded("session", 5)

    async def unexpected(*_args: object, **_kwargs: object) -> object:
        events.append("unexpected")
        raise AssertionError("rate-limited request continued into chat processing")

    monkeypatch.setattr(chat_service, "is_session_active", active)
    monkeypatch.setattr(chat_service, "validate_conversation_access", authorize)
    monkeypatch.setattr(chat_service, "enforce_session_request_limits", limit)
    monkeypatch.setattr(chat_service, "add_user_message", unexpected)

    with pytest.raises(RateLimitExceeded):
        await ChatService().send_message(
            object(),  # type: ignore[arg-type]
            claims,
            uuid4(),
            "Hello",
            object(),  # type: ignore[arg-type]
        )

    assert events == ["authorize", "limit"]


@pytest.mark.asyncio
async def test_send_message_does_not_persist_assistant_when_generation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _anonymous_claims()
    events: list[str] = []

    class FakeSession:
        async def get(self, _model: type[object], _identity: object) -> object:
            return SimpleNamespace(system_prompt="Be useful.")

    class FakeKnowledgeService:
        async def retrieve_relevant_context(self, *_args: object) -> object:
            events.append("retrieve")
            return SimpleNamespace(formatted_context=None)

    class FailingLLMService:
        async def generate_response(self, *_args: object, **_kwargs: object) -> str:
            events.append("generate")
            raise RuntimeError("provider failure")

    async def active(_claims: SessionClaims) -> bool:
        return True

    async def authorize(*_args: object) -> object:
        return object()

    async def limit(*_args: object) -> None:
        return None

    async def persist_user(*_args: object) -> object:
        events.append("persist-user")
        return SimpleNamespace(role="user", content="Hello")

    async def load_history(*_args: object) -> list[object]:
        return [SimpleNamespace(role="user", content="Hello")]

    async def persist_assistant(*_args: object) -> object:
        events.append("persist-assistant")
        return object()

    monkeypatch.setattr(chat_service, "is_session_active", active)
    monkeypatch.setattr(chat_service, "validate_conversation_access", authorize)
    monkeypatch.setattr(chat_service, "enforce_session_request_limits", limit)
    monkeypatch.setattr(chat_service, "add_user_message", persist_user)
    monkeypatch.setattr(chat_service, "get_messages", load_history)
    monkeypatch.setattr(chat_service, "add_assistant_message", persist_assistant)
    monkeypatch.setattr(chat_service, "KnowledgeService", FakeKnowledgeService)

    with pytest.raises(RuntimeError, match="provider failure"):
        await ChatService().send_message(
            FakeSession(),  # type: ignore[arg-type]
            claims,
            uuid4(),
            "Hello",
            FailingLLMService(),  # type: ignore[arg-type]
        )

    assert events == ["persist-user", "retrieve", "generate"]
