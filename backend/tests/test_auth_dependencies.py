"""Mocked tests for bearer-token authorization dependencies."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import JWTError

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

    monkeypatch.setattr(dependencies, "decode_platform_jwt", lambda _token: {"sub": str(user_id)})

    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token")
    assert await dependencies.get_current_platform_user(credentials, FakeSession()) is user


@pytest.mark.asyncio
async def test_platform_dependency_rejects_missing_or_invalid_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MissingUserSession:
        async def scalar(self, _statement: object) -> None:
            return None

    with pytest.raises(HTTPException) as no_token:
        await dependencies.get_current_platform_user(None, MissingUserSession())
    assert no_token.value.status_code == 401

    monkeypatch.setattr(
        dependencies,
        "decode_platform_jwt",
        lambda _token: (_ for _ in ()).throw(JWTError("invalid")),
    )
    with pytest.raises(HTTPException) as bad_token:
        await dependencies.get_current_platform_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid"),
            MissingUserSession(),
        )
    assert bad_token.value.status_code == 401


@pytest.mark.asyncio
async def test_sdk_dependency_requires_active_anonymous_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = {
        "bot_id": str(uuid4()),
        "session_id": str(uuid4()),
        "session_kind": "anonymous",
    }
    monkeypatch.setattr(dependencies, "decode_session_token", lambda _token: claims)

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
    monkeypatch.setattr(
        dependencies,
        "decode_session_token",
        lambda _token: {
            "bot_id": bot_id,
            "session_id": str(uuid4()),
            "session_kind": "authenticated",
        },
    )
    monkeypatch.setattr(
        dependencies,
        "is_anonymous_session_active",
        lambda *_args: pytest.fail("authenticated claims must not check Redis"),
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="fake-token")

    claims = await dependencies.get_session_claims(credentials)
    assert claims.session_kind == "authenticated"
