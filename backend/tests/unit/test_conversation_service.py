"""Focused authorization tests for conversation and message operations."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.schemas.auth import SessionClaims
from app.services import conversation_service


class _FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0
        self.refreshed: object | None = None

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def refresh(self, value: object) -> None:
        self.refreshed = value


class _ConversationRepo:
    created: dict[str, object] = {}
    get_kwargs: dict[str, object] = {}
    result: object | None = None
    anonymous_ids: list[object] = []
    delete_ids: list[object] = []

    def __init__(self, _session: object) -> None:
        pass

    async def create(self, **kwargs: object) -> SimpleNamespace:
        type(self).created = kwargs
        return SimpleNamespace(
            id=uuid4(),
            bot_id=kwargs["bot_id"],
            created_at=datetime.now(UTC),
        )

    async def get_for_identity(
        self,
        conversation_id: object,
        bot_id: object,
        **kwargs: object,
    ) -> object | None:
        type(self).get_kwargs = {
            "conversation_id": conversation_id,
            "bot_id": bot_id,
            **kwargs,
        }
        return type(self).result

    async def list_ids_for_anonymous_session(
        self,
        bot_id: object,
        external_session_id: object,
    ) -> list[object]:
        type(self).get_kwargs = {
            "bot_id": bot_id,
            "external_session_id": external_session_id,
        }
        return type(self).anonymous_ids

    async def delete_by_ids(self, conversation_ids: list[object]) -> None:
        type(self).delete_ids = conversation_ids


class _MessageRepo:
    listed: list[object] = []
    created: dict[str, object] = {}
    deleted_ids: list[object] = []

    def __init__(self, _session: object) -> None:
        pass

    async def list_for_conversation(
        self, _conversation_id: object, **_kwargs: object
    ) -> list[object]:
        return type(self).listed

    async def create(self, **kwargs: object) -> SimpleNamespace:
        type(self).created = kwargs
        return SimpleNamespace(**kwargs)

    async def delete_for_conversations(self, conversation_ids: list[object]) -> None:
        type(self).deleted_ids = conversation_ids


def _claims(kind: str = "anonymous") -> SessionClaims:
    return SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind=kind,
        external_user_id="host-user-42" if kind == "authenticated" else None,
    )


@pytest.mark.asyncio
async def test_create_anonymous_conversation_binds_token_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims()
    session = _FakeSession()
    _ConversationRepo.created = {}
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)

    conversation = await conversation_service.create_conversation(
        session, claims, {"source": "widget"}
    )

    assert conversation.bot_id == claims.bot_id
    assert _ConversationRepo.created == {
        "bot_id": claims.bot_id,
        "external_session_id": claims.session_id,
        "metadata": {"source": "widget"},
    }
    assert session.commits == 1
    assert session.refreshed is conversation


@pytest.mark.asyncio
async def test_create_authenticated_conversation_uses_signed_host_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims("authenticated")
    _ConversationRepo.created = {}
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)

    await conversation_service.create_conversation(_FakeSession(), claims)

    assert _ConversationRepo.created == {
        "bot_id": claims.bot_id,
        "external_user_id": "host-user-42",
        "metadata": None,
    }


@pytest.mark.asyncio
async def test_get_messages_scopes_anonymous_identity_to_bot_and_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims()
    conversation_id = uuid4()
    _ConversationRepo.result = object()
    _ConversationRepo.get_kwargs = {}
    _MessageRepo.listed = [SimpleNamespace(content="hello")]
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)

    result = await conversation_service.get_messages(_FakeSession(), claims, conversation_id)

    assert result == _MessageRepo.listed
    assert _ConversationRepo.get_kwargs == {
        "conversation_id": conversation_id,
        "bot_id": claims.bot_id,
        "external_session_id": claims.session_id,
        "for_update": False,
    }


@pytest.mark.asyncio
async def test_authenticated_history_is_scoped_to_host_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims("authenticated")
    _ConversationRepo.result = object()
    _ConversationRepo.get_kwargs = {}
    _MessageRepo.listed = []
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)

    await conversation_service.get_messages(_FakeSession(), claims, uuid4())

    assert _ConversationRepo.get_kwargs["bot_id"] == claims.bot_id
    assert _ConversationRepo.get_kwargs["external_user_id"] == "host-user-42"


@pytest.mark.asyncio
async def test_unknown_or_other_actor_conversation_is_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims()
    _ConversationRepo.result = None
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(
        conversation_service,
        "MessageRepository",
        lambda *_args: pytest.fail("messages must not be queried before authorization"),
    )

    with pytest.raises(conversation_service.ConversationNotFoundError):
        await conversation_service.get_messages(_FakeSession(), claims, uuid4())


@pytest.mark.asyncio
async def test_user_and_assistant_messages_require_access_and_preserve_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims("authenticated")
    conversation_id = uuid4()
    _ConversationRepo.result = object()
    _MessageRepo.created = {}
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)
    session = _FakeSession()

    await conversation_service.add_user_message(session, claims, conversation_id, "question")
    assert _MessageRepo.created == {
        "conversation_id": conversation_id,
        "role": "user",
        "content": "question",
    }
    await conversation_service.add_assistant_message(
        session,
        claims,
        conversation_id,
        "answer",
        provider_message_id="provider-1",
        token_count=5,
    )
    assert _MessageRepo.created == {
        "conversation_id": conversation_id,
        "role": "assistant",
        "content": "answer",
        "provider_message_id": "provider-1",
        "token_count": 5,
    }
    assert session.commits == 2


@pytest.mark.asyncio
async def test_end_anonymous_session_deletes_its_messages_and_conversations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = _claims()
    conversation_ids = [uuid4(), uuid4()]
    _ConversationRepo.anonymous_ids = conversation_ids
    _ConversationRepo.delete_ids = []
    _ConversationRepo.get_kwargs = {}
    _MessageRepo.deleted_ids = []
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)
    session = _FakeSession()

    deleted_count = await conversation_service.delete_anonymous_conversations(session, claims)

    assert deleted_count == 2
    assert _ConversationRepo.get_kwargs == {
        "bot_id": claims.bot_id,
        "external_session_id": claims.session_id,
    }
    assert _MessageRepo.deleted_ids == conversation_ids
    assert _ConversationRepo.delete_ids == conversation_ids
    assert session.commits == 1


@pytest.mark.asyncio
async def test_delete_anonymous_session_conversations_respects_commit_and_empty_rollback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session_id = uuid4()
    _ConversationRepo.anonymous_ids = []
    _ConversationRepo.delete_ids = []
    _MessageRepo.deleted_ids = []
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)

    empty_commit = _FakeSession()
    assert (
        await conversation_service.delete_anonymous_session_conversations(
            empty_commit, bot_id, session_id
        )
        == 0
    )
    assert empty_commit.rollbacks == 1
    assert empty_commit.commits == 0

    empty_managed = _FakeSession()
    assert (
        await conversation_service.delete_anonymous_session_conversations(
            empty_managed, bot_id, session_id, commit=False
        )
        == 0
    )
    assert empty_managed.rollbacks == 0
    assert empty_managed.commits == 0

    _ConversationRepo.anonymous_ids = [uuid4()]
    managed = _FakeSession()
    assert (
        await conversation_service.delete_anonymous_session_conversations(
            managed, bot_id, session_id, commit=False
        )
        == 1
    )
    assert managed.commits == 0
    assert managed.rollbacks == 0


@pytest.mark.asyncio
async def test_end_authenticated_session_preserves_saved_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        conversation_service,
        "ConversationRepository",
        lambda *_args: pytest.fail("authenticated conversations are retained"),
    )

    assert (
        await conversation_service.delete_anonymous_conversations(
            _FakeSession(), _claims("authenticated")
        )
        == 0
    )


@pytest.mark.asyncio
async def test_platform_user_claims_scope_create_and_history_by_user_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    bot_id = uuid4()
    claims = SessionClaims(
        bot_id=bot_id,
        session_id=uuid4(),
        session_kind="authenticated",
        user_id=user_id,
    )
    conversation_id = uuid4()
    _ConversationRepo.created = {}
    _ConversationRepo.get_kwargs = {}
    _ConversationRepo.result = object()
    _MessageRepo.listed = [SimpleNamespace(content="resumed")]
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)

    await conversation_service.create_conversation(_FakeSession(), claims)
    assert _ConversationRepo.created == {
        "bot_id": bot_id,
        "user_id": user_id,
        "metadata": None,
    }

    messages = await conversation_service.get_messages(_FakeSession(), claims, conversation_id)
    assert messages == _MessageRepo.listed
    assert _ConversationRepo.get_kwargs == {
        "conversation_id": conversation_id,
        "bot_id": bot_id,
        "user_id": user_id,
        "external_user_id": None,
        "for_update": False,
    }


@pytest.mark.asyncio
async def test_conversation_scoped_claims_restrict_access_and_block_new_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scoped_conversation_id = uuid4()
    claims = SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="authenticated",
        external_user_id="host-user-42",
        conversation_id=scoped_conversation_id,
    )
    _ConversationRepo.result = object()
    _MessageRepo.listed = [SimpleNamespace(content="scoped-message")]
    monkeypatch.setattr(conversation_service, "ConversationRepository", _ConversationRepo)
    monkeypatch.setattr(conversation_service, "MessageRepository", _MessageRepo)

    messages = await conversation_service.get_messages(
        _FakeSession(), claims, scoped_conversation_id
    )
    assert messages == _MessageRepo.listed

    with pytest.raises(conversation_service.ConversationNotFoundError):
        await conversation_service.get_messages(_FakeSession(), claims, uuid4())

    with pytest.raises(conversation_service.ConversationScopeError):
        await conversation_service.create_conversation(_FakeSession(), claims)
