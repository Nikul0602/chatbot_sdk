"""Tests for the implemented ChatService persistence/history increment."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.schemas.auth import SessionClaims
from app.services import chat_service
from app.services.chat_service import ChatService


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
        session, claims, conversation_id, content  # type: ignore[arg-type]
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
            object(), _anonymous_claims(), uuid4(), "Hello"  # type: ignore[arg-type]
        )

    assert calls == ["persist"]
