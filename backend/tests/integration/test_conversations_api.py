"""API tests for verified-claim conversation creation and history access."""

import math
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import dependencies as dependency_module
from app.api.dependencies import get_rate_limited_session_claims, get_session_claims
from app.api.router import router
from app.api.v1 import conversations as conversations_module
from app.core.errors import register_exception_handlers
from app.database.session import get_session
from app.schemas.auth import SessionClaims
from app.schemas.conversation import (
    MAX_CONVERSATION_METADATA_BYTES,
    MAX_CONVERSATION_METADATA_DEPTH,
    CreateConversationRequest,
)
from app.services import conversation_service
from app.services.rate_limit_service import RateLimitExceeded, RateLimitStoreUnavailable


@pytest.fixture
def conversation_client() -> tuple[TestClient, SessionClaims]:
    claims = SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="anonymous",
    )
    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_session_claims] = lambda: claims
    application.dependency_overrides[get_rate_limited_session_claims] = lambda: claims
    return TestClient(application), claims


def test_create_conversation_uses_token_claims_not_client_identity(
    conversation_client: tuple[TestClient, SessionClaims],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, claims = conversation_client
    calls: list[tuple[object, object, object]] = []
    conversation = SimpleNamespace(
        id=uuid4(),
        bot_id=claims.bot_id,
        created_at=datetime.now(UTC),
    )

    async def create(_session: object, received_claims: object, metadata: object) -> object:
        calls.append((_session, received_claims, metadata))
        return conversation

    monkeypatch.setattr(conversations_module, "create_conversation", create)
    response = client.post(
        "/api/v1/conversations",
        json={
            "metadata": {"page": "pricing"},
            "bot_id": str(uuid4()),
            "external_user_id": "attacker-selected-user",
        },
    )

    assert response.status_code == 422
    assert calls == []

    response = client.post(
        "/api/v1/conversations",
        json={"metadata": {"page": "pricing"}},
    )

    assert response.status_code == 201
    response_json = response.json()
    assert response_json == {
        "conversation_id": str(conversation.id),
        "bot_id": str(claims.bot_id),
        "created_at": conversation.created_at.isoformat().replace("+00:00", "Z"),
    }
    assert len(calls) == 1
    assert calls[0][1:] == (claims, {"page": "pricing"})


def test_get_messages_returns_history_for_authorized_conversation(
    conversation_client: tuple[TestClient, SessionClaims],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, claims = conversation_client
    conversation_id = uuid4()
    message = SimpleNamespace(
        id=uuid4(),
        role="assistant",
        content="Hello!",
        created_at=datetime.now(UTC),
    )
    calls: list[tuple[object, object]] = []

    async def get_messages(
        _session: object, claims: object, requested_id: object, **kwargs: object
    ) -> list[object]:
        assert kwargs == {"limit": 100, "before": None}
        calls.append((claims, requested_id))
        return [message]

    monkeypatch.setattr(conversations_module, "get_messages", get_messages)
    response = client.get(f"/api/v1/conversations/{conversation_id}/messages")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(message.id),
            "role": "assistant",
            "content": "Hello!",
            "created_at": message.created_at.isoformat().replace("+00:00", "Z"),
        }
    ]
    assert calls == [(claims, conversation_id)]
    for query in ("limit=0", "limit=201", "before=invalid"):
        assert (
            client.get(f"/api/v1/conversations/{conversation_id}/messages?{query}").status_code
            == 422
        )


def test_get_messages_hides_cross_session_conversation(
    conversation_client: tuple[TestClient, SessionClaims],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = conversation_client

    async def forbidden(*_args: object, **_kwargs: object) -> list[object]:
        raise conversation_service.ConversationNotFoundError

    monkeypatch.setattr(conversations_module, "get_messages", forbidden)
    response = client.get(f"/api/v1/conversations/{uuid4()}/messages")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "The requested conversation was not found."


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code", "expected_retry_after"),
    [
        (RateLimitExceeded("session", 4), 429, "RATE_LIMITED", "4"),
        (RateLimitStoreUnavailable(), 503, "SERVER_ERROR", None),
    ],
)
def test_conversation_creation_enforces_rate_limits(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_status: int,
    expected_code: str,
    expected_retry_after: str | None,
) -> None:
    claims = SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="anonymous",
    )

    async def denied(*_args: object) -> None:
        raise error

    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_session_claims] = lambda: claims
    monkeypatch.setattr(dependency_module, "enforce_session_request_limits", denied)

    response = TestClient(application).post("/api/v1/conversations", json={})

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    assert response.headers.get("retry-after") == expected_retry_after


def test_create_conversation_rejects_conversation_scoped_resumption_token(
    conversation_client: tuple[TestClient, SessionClaims],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = conversation_client

    async def forbidden(*_args: object) -> object:
        raise conversation_service.ConversationScopeError

    monkeypatch.setattr(conversations_module, "create_conversation", forbidden)
    response = client.post("/api/v1/conversations", json={})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_create_conversation_enforces_metadata_size_depth_and_json_values(
    conversation_client: tuple[TestClient, SessionClaims],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, claims = conversation_client
    conversation = SimpleNamespace(
        id=uuid4(),
        bot_id=claims.bot_id,
        created_at=datetime.now(UTC),
    )

    async def create(_session: object, _claims: object, metadata: object) -> object:
        assert metadata
        return conversation

    monkeypatch.setattr(conversations_module, "create_conversation", create)

    max_depth_meta: dict[str, object] = {"leaf": "ok"}
    for _ in range(MAX_CONVERSATION_METADATA_DEPTH - 1):
        max_depth_meta = {"nested": max_depth_meta}
    assert (
        client.post("/api/v1/conversations", json={"metadata": max_depth_meta}).status_code == 201
    )

    too_deep_dict = {"extra": max_depth_meta}
    too_deep_list = {"a": [{"b": [{"c": ["leaf"]}]}]}
    for invalid_meta in (too_deep_dict, too_deep_list):
        resp = client.post("/api/v1/conversations", json={"metadata": invalid_meta})
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "INVALID_REQUEST"

    # Compact serialization {"k":"<padding>"} adds 8 bytes around the value.
    exact_limit_value = "a" * (MAX_CONVERSATION_METADATA_BYTES - 8)
    assert (
        client.post(
            "/api/v1/conversations",
            json={"metadata": {"k": exact_limit_value}},
        ).status_code
        == 201
    )

    too_large_resp = client.post(
        "/api/v1/conversations",
        json={"metadata": {"k": exact_limit_value + "b"}},
    )
    assert too_large_resp.status_code == 422
    assert too_large_resp.json()["error"]["code"] == "INVALID_REQUEST"

    with pytest.raises(ValidationError):
        CreateConversationRequest(metadata={"bad": math.nan})
