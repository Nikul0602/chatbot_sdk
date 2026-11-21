"""API tests for registration, login, SDK-token issuance, and session end."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_platform_user, get_session_claims
from app.api.router import router
from app.api.v1 import auth as auth_module
from app.core.errors import register_exception_handlers
from app.database.session import get_session
from app.schemas.auth import SessionClaims
from app.services import auth_service


@pytest.fixture
def auth_client() -> tuple[TestClient, SimpleNamespace]:
    user = SimpleNamespace(id=uuid4(), email="owner@example.com", is_active=True)
    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_current_platform_user] = lambda: user
    application.dependency_overrides[get_session_claims] = lambda: SessionClaims(
        bot_id=uuid4(), session_id=uuid4(), session_kind="anonymous"
    )
    return TestClient(application), user


def test_register_returns_safe_user_record(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, user = auth_client

    async def register_user(_session: object, email: str, password: str) -> SimpleNamespace:
        assert email == "person@example.com"
        assert password == "long-password"
        return SimpleNamespace(
            id=user.id,
            email=email,
            is_active=True,
            hashed_password="must-not-leak",
        )

    monkeypatch.setattr(auth_module, "register_user", register_user)

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": str(user.id),
        "email": "person@example.com",
        "is_active": True,
    }
    assert "must-not-leak" not in response.text


def test_register_rejects_password_over_bcrypt_byte_limit(
    auth_client: tuple[TestClient, SimpleNamespace],
) -> None:
    client, _ = auth_client
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "person@example.com", "password": "🔒" * 19},
    )
    assert response.status_code == 422


def test_duplicate_registration_returns_conflict(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client

    async def duplicate(*_args: object) -> None:
        raise auth_service.AccountAlreadyExistsError

    monkeypatch.setattr(auth_module, "register_user", duplicate)

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )
    assert response.status_code == 409
    assert "person@example.com" not in response.text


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


def test_session_token_requires_owned_bot_and_returns_short_lifetime(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client
    bot_id = uuid4()

    async def create_token(_session: object, requested_bot: object, _user: object) -> str:
        assert requested_bot == bot_id
        return "fake-sdk-token"

    monkeypatch.setattr(auth_module, "create_session_token", create_token)

    response = client.post("/api/v1/auth/session_token", json={"bot_id": str(bot_id)})

    assert response.status_code == 200
    assert response.json() == {
        "session_token": "fake-sdk-token",
        "token_type": "bearer",
        "expires_in": 900,
        "bot_id": str(bot_id),
    }


def test_session_token_hides_bot_ownership_failure(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client

    async def forbidden(*_args: object) -> str:
        raise auth_service.BotAccessError

    monkeypatch.setattr(auth_module, "create_session_token", forbidden)
    response = client.post("/api/v1/auth/session_token", json={"bot_id": str(uuid4())})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_end_session_returns_no_content_and_revokes_current_claims(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client
    revoked: list[SessionClaims] = []

    async def end_session(claims: SessionClaims) -> None:
        revoked.append(claims)

    monkeypatch.setattr(auth_module, "end_anonymous_session", end_session)
    response = client.delete("/api/v1/auth/session")

    assert response.status_code == 204
    assert response.content == b""
    assert len(revoked) == 1
    assert revoked[0].session_kind == "anonymous"
