"""API tests for operator login, token issuance/renewal, and session end."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import JWTError  # type: ignore[import-untyped]
from jose.exceptions import ExpiredSignatureError  # type: ignore[import-untyped]

from app.api import dependencies as dependencies_module
from app.api.dependencies import (
    SessionTokenCaller,
    get_session_claims,
    get_session_claims_for_end,
    get_session_token_caller,
)
from app.api.router import router
from app.api.v1 import auth as auth_module
from app.core.errors import register_exception_handlers
from app.database.session import get_session
from app.schemas.auth import SessionClaims
from app.services import auth_service


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, SimpleNamespace]:
    monkeypatch.setattr(auth_module, "enforce_login_limits", AsyncMock())
    monkeypatch.setattr(dependencies_module, "enforce_session_request_limits", AsyncMock())
    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    session_claims = SessionClaims(bot_id=uuid4(), session_id=uuid4(), session_kind="anonymous")
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_session_token_caller] = lambda: SessionTokenCaller()
    application.dependency_overrides[get_session_claims] = lambda: session_claims
    application.dependency_overrides[get_session_claims_for_end] = lambda: session_claims
    return TestClient(application), SimpleNamespace(app=application, claims=session_claims)


@pytest.mark.parametrize("login", [True, False])
@pytest.mark.parametrize("unavailable", [False, True])
def test_limits_precede_login_and_refresh(auth_client, monkeypatch, login, unavailable):
    client, _ = auth_client
    error = (
        auth_module.RateLimitStoreUnavailable()
        if unavailable
        else auth_module.RateLimitExceeded("login" if login else "session", 12)
    )
    limiter = AsyncMock(side_effect=error)
    operation = AsyncMock()
    if login:
        monkeypatch.setattr(auth_module, "enforce_login_limits", limiter)
        monkeypatch.setattr(auth_module, "login_user", operation)
        response = client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "192.0.2.1"},
            json={"email": "op@example.com", "password": "long-password"},
        )
        limiter.assert_awaited_once_with("testclient", "op@example.com")
    else:
        monkeypatch.setattr(dependencies_module, "enforce_session_request_limits", limiter)
        monkeypatch.setattr(auth_module, "refresh_session_token", operation)
        response = client.post("/api/v1/auth/session_token/refresh")
    operation.assert_not_awaited()
    assert response.status_code == (503 if unavailable else 429)
    if not unavailable:
        assert response.headers["Retry-After"] == "12"
        assert response.json()["error"]["code"] == "RATE_LIMITED"


def test_public_registration_route_is_removed(
    auth_client: tuple[TestClient, SimpleNamespace],
) -> None:
    client, _ = auth_client

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )

    assert response.status_code == 404


def test_login_returns_bearer_token_and_lifetime(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client

    async def login_user(*_args: object) -> str:
        return "fake-platform-jwt"

    monkeypatch.setattr(auth_module, "login_user", login_user)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "person@example.com", "password": "long-password"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "access_token": "fake-platform-jwt",
        "token_type": "bearer",
        "expires_in": 3600,
    }


def test_invalid_login_uses_generic_unauthorized_response(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client

    async def invalid(*_args: object) -> str:
        raise auth_service.InvalidCredentialsError

    monkeypatch.setattr(auth_module, "login_user", invalid)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "person@example.com", "password": "long-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Authentication is required."
    assert "WWW-Authenticate" in response.headers


def test_session_token_accepts_host_identity_with_conversation_resumption(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client
    bot_id = uuid4()
    expected_conversation_id = uuid4()
    external_user_id = "customer-123"

    async def create_token(
        _session: object,
        requested_bot: object,
        requested_external_user_id: str | None = None,
        *,
        user_id: object = None,
        conversation_id: object = None,
    ) -> str:
        assert requested_bot == bot_id
        assert requested_external_user_id == external_user_id
        assert user_id is None
        assert conversation_id == expected_conversation_id
        return "fake-sdk-token"

    monkeypatch.setattr(auth_module, "create_session_token", create_token)

    response = client.post(
        "/api/v1/auth/session_token",
        json={
            "bot_id": str(bot_id),
            "external_user_id": external_user_id,
            "conversation_id": str(expected_conversation_id),
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "session_token": "fake-sdk-token",
        "token_type": "bearer",
        "expires_in": 900,
        "bot_id": str(bot_id),
    }


def test_session_token_accepts_platform_user_caller_and_rejects_external_user_override(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state = auth_client
    user_id = uuid4()
    bot_id = uuid4()
    conversation_id = uuid4()
    state.app.dependency_overrides[get_session_token_caller] = lambda: SessionTokenCaller(
        platform_user=SimpleNamespace(id=user_id, is_active=True)  # type: ignore[arg-type]
    )

    async def create_token(
        _session: object,
        requested_bot: object,
        requested_external_user_id: str | None = None,
        *,
        user_id: object = None,
        conversation_id: object = None,
    ) -> str:
        assert requested_bot == bot_id
        assert requested_external_user_id is None
        assert user_id == expected_user_id
        assert conversation_id == expected_conversation_id
        return "platform-sdk-token"

    expected_user_id = user_id
    expected_conversation_id = conversation_id
    monkeypatch.setattr(auth_module, "create_session_token", create_token)

    bad = client.post(
        "/api/v1/auth/session_token",
        json={"bot_id": str(bot_id), "external_user_id": "spoofed"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_REQUEST"

    ok = client.post(
        "/api/v1/auth/session_token",
        json={"bot_id": str(bot_id), "conversation_id": str(conversation_id)},
    )
    assert ok.status_code == 200
    assert ok.json()["session_token"] == "platform-sdk-token"


def test_session_token_maps_bot_conversation_and_invalid_request_errors(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client

    async def forbidden(*_args: object, **_kwargs: object) -> str:
        raise auth_service.BotAccessError

    monkeypatch.setattr(auth_module, "create_session_token", forbidden)
    response = client.post("/api/v1/auth/session_token", json={"bot_id": str(uuid4())})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVALID_REQUEST"

    async def missing_conversation(*_args: object, **_kwargs: object) -> str:
        raise auth_service.ConversationAccessError

    monkeypatch.setattr(auth_module, "create_session_token", missing_conversation)
    missing = client.post(
        "/api/v1/auth/session_token",
        json={"bot_id": str(uuid4()), "conversation_id": str(uuid4())},
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "INVALID_REQUEST"

    async def invalid_request(*_args: object, **_kwargs: object) -> str:
        raise auth_service.InvalidSessionRequestError("invalid")

    monkeypatch.setattr(auth_module, "create_session_token", invalid_request)
    invalid = client.post(
        "/api/v1/auth/session_token",
        json={"bot_id": str(uuid4()), "conversation_id": str(uuid4())},
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "INVALID_REQUEST"


def test_refresh_session_token_renews_active_session_and_rejects_inactive(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state = auth_client

    async def refresh_ok(_session: object, claims: SessionClaims) -> tuple[str, int]:
        assert claims == state.claims
        return "refreshed-sdk-token", 900

    monkeypatch.setattr(auth_module, "refresh_session_token", refresh_ok)
    ok = client.post("/api/v1/auth/session_token/refresh")
    assert ok.status_code == 200
    assert ok.json() == {
        "session_token": "refreshed-sdk-token",
        "token_type": "bearer",
        "expires_in": 900,
        "bot_id": str(state.claims.bot_id),
    }

    async def refresh_inactive(*_args: object) -> str:
        raise auth_service.SessionInactiveError

    monkeypatch.setattr(auth_module, "refresh_session_token", refresh_inactive)
    inactive = client.post("/api/v1/auth/session_token/refresh")
    assert inactive.status_code == 401
    assert inactive.json()["error"]["code"] == "SESSION_INACTIVE"

    async def refresh_unavailable(*_args: object) -> str:
        raise auth_service.SessionStoreUnavailable

    monkeypatch.setattr(auth_module, "refresh_session_token", refresh_unavailable)
    unavailable = client.post("/api/v1/auth/session_token/refresh")
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "SERVER_ERROR"


def test_sdk_auth_distinguishes_expired_inactive_and_invalid_tokens(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state = auth_client
    state.app.dependency_overrides.pop(get_session_claims)
    headers = {"Authorization": "Bearer fake-sdk-token"}

    def expired(_token: str) -> dict[str, object]:
        raise ExpiredSignatureError("private expiry detail")

    monkeypatch.setattr(dependencies_module, "decode_session_token", expired)
    expired_response = client.post("/api/v1/auth/session_token/refresh", headers=headers)
    assert expired_response.status_code == 401
    assert expired_response.json()["error"] == {
        "code": "TOKEN_EXPIRED",
        "message": "Authentication is required.",
    }
    expired_post = client.post("/api/v1/conversations", json={}, headers=headers)
    assert expired_post.status_code == 401
    assert expired_post.json()["error"]["code"] == "TOKEN_EXPIRED"

    def invalid(_token: str) -> dict[str, object]:
        raise JWTError("private invalid detail")

    monkeypatch.setattr(dependencies_module, "decode_session_token", invalid)
    invalid_response = client.post("/api/v1/auth/session_token/refresh", headers=headers)
    assert invalid_response.status_code == 401
    assert invalid_response.json()["error"]["code"] == "UNAUTHORIZED"

    monkeypatch.setattr(
        dependencies_module,
        "decode_session_token",
        lambda _token: state.claims.model_dump(mode="json"),
    )

    async def inactive(_claims: SessionClaims) -> bool:
        return False

    monkeypatch.setattr(dependencies_module, "is_session_active", inactive)
    inactive_response = client.post("/api/v1/auth/session_token/refresh", headers=headers)
    assert inactive_response.status_code == 401
    assert inactive_response.json()["error"]["code"] == "SESSION_INACTIVE"


def test_end_session_returns_no_content_and_revokes_anonymous_or_authenticated_claims(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, state = auth_client
    revoked: list[SessionClaims] = []
    deleted: list[SessionClaims] = []

    async def end_session(claims: SessionClaims) -> None:
        revoked.append(claims)

    async def delete_conversations(_session: object, claims: SessionClaims) -> int:
        deleted.append(claims)
        return 1 if claims.session_kind == "anonymous" else 0

    monkeypatch.setattr(auth_module, "end_session", end_session)
    monkeypatch.setattr(auth_module, "delete_anonymous_conversations", delete_conversations)
    response = client.delete("/api/v1/auth/session")
    repeated_response = client.delete("/api/v1/auth/session")

    assert response.status_code == 204
    assert repeated_response.status_code == 204
    assert response.content == b""
    assert len(revoked) == 2
    assert deleted == revoked
    assert revoked[0].session_kind == "anonymous"

    auth_claims = SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="authenticated",
        external_user_id="host-user-1",
    )
    state.app.dependency_overrides[get_session_claims_for_end] = lambda: auth_claims
    auth_end = client.delete("/api/v1/auth/session")
    assert auth_end.status_code == 204
    assert revoked[-1] == auth_claims
    assert deleted[-1] == auth_claims
