"""Mocked tests for bearer-token authorization dependencies."""

from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import JWTError
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import dependencies


@pytest.mark.asyncio
async def test_platform_dependency_loads_active_user_from_valid_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    user = SimpleNamespace(id=user_id, is_active=True)

    class FakeSession:
        async def scalar(self, _statement: object) -> SimpleNamespace:
            return user

    def fake_decode_platform_jwt(_token: str) -> dict[str, str]:
        return {"sub": str(user_id)}

    monkeypatch.setattr(dependencies, "decode_platform_jwt", fake_decode_platform_jwt)

    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token")
    assert (
        await dependencies.get_current_platform_user(
            credentials, cast(AsyncSession, FakeSession())
        )
        is user
    )


@pytest.mark.asyncio
async def test_platform_dependency_rejects_missing_or_invalid_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MissingUserSession:
        async def scalar(self, _statement: object) -> None:
            return None

    with pytest.raises(HTTPException) as no_token:
        await dependencies.get_current_platform_user(
            None, cast(AsyncSession, MissingUserSession())
        )
    assert no_token.value.status_code == 401

    def fake_decode_platform_jwt(_token: str) -> dict[str, Any]:
        raise JWTError("invalid")

    monkeypatch.setattr(
        dependencies,
        "decode_platform_jwt",
        fake_decode_platform_jwt,
    )
    with pytest.raises(HTTPException) as bad_token:
        await dependencies.get_current_platform_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid"),
            cast(AsyncSession, MissingUserSession()),
        )
    assert bad_token.value.status_code == 401


@pytest.mark.asyncio
async def test_installation_dependency_accepts_current_and_previous_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current = "current-installation-key-" + "c" * 32
    previous = "previous-installation-key-" + "p" * 32
    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: SimpleNamespace(
            installation_api_key=SecretStr(current),
            installation_api_key_previous=SecretStr(previous),
        ),
    )

    for value in (current, previous):
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=value)
        assert await dependencies.get_installation_credential(credentials) is None

    for invalid_key in ("wrong-key", "wrong-é-key"):
        with pytest.raises(HTTPException) as rejected:
            await dependencies.get_installation_credential(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=invalid_key)
            )
        assert rejected.value.status_code == 401


@pytest.mark.asyncio
async def test_installation_dependency_rejects_missing_key_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: SimpleNamespace(
            installation_api_key=None,
            installation_api_key_previous=None,
        ),
    )

    with pytest.raises(HTTPException) as unavailable:
        await dependencies.get_installation_credential(None)
    assert unavailable.value.status_code == 503


@pytest.mark.asyncio
async def test_sdk_dependency_requires_active_anonymous_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = {
        "bot_id": str(uuid4()),
        "session_id": str(uuid4()),
        "session_kind": "anonymous",
    }

    def fake_decode_session_token(_token: str) -> dict[str, str]:
        return claims

    monkeypatch.setattr(dependencies, "decode_session_token", fake_decode_session_token)

    async def inactive(*_args: object) -> bool:
        return False

    monkeypatch.setattr(dependencies, "is_anonymous_session_active", inactive)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="fake-token")

    with pytest.raises(HTTPException) as inactive:
        await dependencies.get_session_claims(credentials)
    assert inactive.value.status_code == 401

    async def active(*_args: object) -> bool:
        return True

    monkeypatch.setattr(dependencies, "is_anonymous_session_active", active)
    decoded = await dependencies.get_session_claims(credentials)
    assert str(decoded.bot_id) == claims["bot_id"]
    assert str(decoded.session_id) == claims["session_id"]


@pytest.mark.asyncio
async def test_sdk_dependency_does_not_require_redis_for_authenticated_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = str(uuid4())

    def fake_decode_session_token(_token: str) -> dict[str, str]:
        return {
            "bot_id": bot_id,
            "session_id": str(uuid4()),
            "session_kind": "authenticated",
            "external_user_id": "host-user-1",
        }

    async def fail_if_checked(*_args: object, **_kwargs: object) -> bool:
        pytest.fail("authenticated claims must not check Redis")

    monkeypatch.setattr(
        dependencies,
        "decode_session_token",
        fake_decode_session_token,
    )
    monkeypatch.setattr(
        dependencies,
        "is_anonymous_session_active",
        fail_if_checked,
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="fake-token")

    claims = await dependencies.get_session_claims(credentials)
    assert claims.session_kind == "authenticated"


@pytest.mark.asyncio
async def test_end_dependency_accepts_valid_revoked_anonymous_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = {
        "bot_id": str(uuid4()),
        "session_id": str(uuid4()),
        "session_kind": "anonymous",
    }

    def fake_decode_session_token(_token: str) -> dict[str, str]:
        return claims

    async def fail_if_checked(*_args: object, **_kwargs: object) -> bool:
        pytest.fail("session end must support an already-revoked token")

    monkeypatch.setattr(dependencies, "decode_session_token", fake_decode_session_token)
    monkeypatch.setattr(
        dependencies,
        "is_anonymous_session_active",
        fail_if_checked,
    )

    decoded = await dependencies.get_session_claims_for_end(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="signed-token")
    )

    assert decoded.session_kind == "anonymous"
    assert str(decoded.bot_id) == claims["bot_id"]
