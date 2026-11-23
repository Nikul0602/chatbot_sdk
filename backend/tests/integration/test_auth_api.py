"""API tests for operator login, installation credentials, and session end."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_installation_credential, get_session_claims_for_end
from app.api.router import router
from app.api.v1 import auth as auth_module
from app.core.errors import register_exception_handlers
from app.database.session import get_session
from app.schemas.auth import SessionClaims
from app.services import auth_service


@pytest.fixture
def auth_client() -> tuple[TestClient, SimpleNamespace]:
    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_installation_credential] = lambda: None
    application.dependency_overrides[get_session_claims_for_end] = lambda: SessionClaims(
        bot_id=uuid4(), session_id=uuid4(), session_kind="anonymous"
    )
    return TestClient(application), SimpleNamespace()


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


def test_session_token_requires_installation_credential_and_returns_lifetime(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client
    bot_id = uuid4()
    external_user_id = "customer-123"

    async def create_token(
        _session: object,
        requested_bot: object,
        requested_external_user_id: str | None,
    ) -> str:
        assert requested_bot == bot_id
        assert requested_external_user_id == external_user_id
        return "fake-sdk-token"

    monkeypatch.setattr(auth_module, "create_session_token", create_token)

    response = client.post(
        "/api/v1/auth/session_token",
        json={"bot_id": str(bot_id), "external_user_id": external_user_id},
    )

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
    response = client.post(
        "/api/v1/auth/session_token", json={"bot_id": str(uuid4())}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_end_session_returns_no_content_and_revokes_current_claims(
    auth_client: tuple[TestClient, SimpleNamespace], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = auth_client
    revoked: list[SessionClaims] = []
    deleted: list[SessionClaims] = []

    async def end_session(claims: SessionClaims) -> None:
        revoked.append(claims)

    async def delete_conversations(_session: object, claims: SessionClaims) -> int:
        deleted.append(claims)
        return 1

    monkeypatch.setattr(auth_module, "end_anonymous_session", end_session)
    monkeypatch.setattr(auth_module, "delete_anonymous_conversations", delete_conversations)
    response = client.delete("/api/v1/auth/session")
    repeated_response = client.delete("/api/v1/auth/session")

    assert response.status_code == 204
    assert repeated_response.status_code == 204
    assert response.content == b""
    assert len(revoked) == 2
    assert deleted == revoked
    assert revoked[0].session_kind == "anonymous"
