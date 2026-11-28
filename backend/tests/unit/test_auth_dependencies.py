"""Mocked tests for bearer-token authorization dependencies."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import JWTError
from pydantic import SecretStr

from app.api import dependencies
from app.schemas.auth import SessionClaims
from app.services.auth_service import SessionStoreUnavailable
from app.services.rate_limit_service import RateLimitExceeded, RateLimitStoreUnavailable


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
@pytest.mark.parametrize(
    "claims",
    [
        {"bot_id": str(uuid4()), "session_id": str(uuid4()), "session_kind": "anonymous"},
        {
            "bot_id": str(uuid4()),
            "session_id": str(uuid4()),
            "session_kind": "authenticated",
            "external_user_id": "host-user-1",
        },
        {
            "bot_id": str(uuid4()),
            "session_id": str(uuid4()),
            "session_kind": "authenticated",
            "user_id": str(uuid4()),
            "conversation_id": str(uuid4()),
        },
    ],
)
async def test_sdk_dependency_requires_active_session_for_all_session_kinds(
    monkeypatch: pytest.MonkeyPatch,
    claims: dict[str, str],
) -> None:
    monkeypatch.setattr(dependencies, "decode_session_token", lambda _token: claims)

    async def inactive(*_args: object) -> bool:
        return False

    monkeypatch.setattr(dependencies, "is_session_active", inactive)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="fake-token")

    with pytest.raises(HTTPException) as inactive_error:
        await dependencies.get_session_claims(credentials)
    assert inactive_error.value.status_code == 401

    async def active(*_args: object) -> bool:
        return True

    monkeypatch.setattr(dependencies, "is_session_active", active)
    decoded = await dependencies.get_session_claims(credentials)
    assert str(decoded.bot_id) == claims["bot_id"]
    assert str(decoded.session_id) == claims["session_id"]
    assert decoded.session_kind == claims["session_kind"]


@pytest.mark.asyncio
async def test_sdk_dependency_fails_closed_when_session_store_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        dependencies,
        "decode_session_token",
        lambda _token: {
            "bot_id": str(uuid4()),
            "session_id": str(uuid4()),
            "session_kind": "authenticated",
            "external_user_id": "host-user-1",
        },
    )

    async def unavailable(*_args: object) -> bool:
        raise SessionStoreUnavailable

    monkeypatch.setattr(dependencies, "is_session_active", unavailable)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="fake-token")

    with pytest.raises(HTTPException) as raised:
        await dependencies.get_session_claims(credentials)
    assert raised.value.status_code == 503


@pytest.mark.asyncio
async def test_session_token_caller_accepts_installation_key_or_platform_jwt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installation_key = "installation-key-" + "k" * 32
    user_id = uuid4()
    active_user = SimpleNamespace(id=user_id, is_active=True)

    class FakeSession:
        def __init__(self, result: object) -> None:
            self._result = result

        async def scalar(self, _statement: object) -> object:
            return self._result

    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: SimpleNamespace(
            installation_api_key=SecretStr(installation_key),
            installation_api_key_previous=None,
        ),
    )

    host_caller = await dependencies.get_session_token_caller(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=installation_key),
        FakeSession(None),
    )
    assert host_caller.platform_user is None

    monkeypatch.setattr(dependencies, "decode_platform_jwt", lambda _token: {"sub": str(user_id)})
    platform_caller = await dependencies.get_session_token_caller(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="platform-jwt"),
        FakeSession(active_user),
    )
    assert platform_caller.platform_user is active_user

    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: SimpleNamespace(installation_api_key=None, installation_api_key_previous=None),
    )
    platform_caller_without_install_key = await dependencies.get_session_token_caller(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="platform-jwt"),
        FakeSession(active_user),
    )
    assert platform_caller_without_install_key.platform_user is active_user

    with pytest.raises(HTTPException) as missing:
        await dependencies.get_session_token_caller(None, FakeSession(active_user))
    assert missing.value.status_code == 401

    with pytest.raises(HTTPException) as inactive_user:
        await dependencies.get_session_token_caller(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="platform-jwt"),
            FakeSession(SimpleNamespace(id=user_id, is_active=False)),
        )
    assert inactive_user.value.status_code == 401


@pytest.mark.asyncio
async def test_end_dependency_accepts_valid_revoked_anonymous_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = {
        "bot_id": str(uuid4()),
        "session_id": str(uuid4()),
        "session_kind": "anonymous",
    }
    monkeypatch.setattr(dependencies, "decode_session_token", lambda _token: claims)
    monkeypatch.setattr(
        dependencies,
        "is_session_active",
        lambda *_args: pytest.fail("session end must support an already-revoked token"),
    )

    decoded = await dependencies.get_session_claims_for_end(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="signed-token")
    )

    assert decoded.session_kind == "anonymous"
    assert str(decoded.bot_id) == claims["bot_id"]


@pytest.mark.asyncio
async def test_rate_limited_session_dependency_returns_claims_when_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    claims = SessionClaims(bot_id=uuid4(), session_id=uuid4(), session_kind="anonymous")
    calls: list[tuple[object, object]] = []

    async def allowed(bot_id: object, session_id: object) -> None:
        calls.append((bot_id, session_id))

    monkeypatch.setattr(dependencies, "enforce_session_request_limits", allowed)

    assert await dependencies.get_rate_limited_session_claims(claims) is claims
    assert calls == [(claims.bot_id, claims.session_id)]


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_retry_after"),
    [
        (RateLimitExceeded("session", 9), 429, "9"),
        (RateLimitStoreUnavailable(), 503, None),
    ],
)
@pytest.mark.asyncio
async def test_rate_limited_session_dependency_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_status: int,
    expected_retry_after: str | None,
) -> None:
    claims = SessionClaims(bot_id=uuid4(), session_id=uuid4(), session_kind="anonymous")

    async def denied(*_args: object) -> None:
        raise error

    monkeypatch.setattr(dependencies, "enforce_session_request_limits", denied)

    with pytest.raises(HTTPException) as raised:
        await dependencies.get_rate_limited_session_claims(claims)

    assert raised.value.status_code == expected_status
    assert (raised.value.headers or {}).get("Retry-After") == expected_retry_after


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {"bot_id": uuid4(), "session_id": uuid4(), "session_kind": "anonymous", "user_id": uuid4()},
        {
            "bot_id": uuid4(),
            "session_id": uuid4(),
            "session_kind": "anonymous",
            "conversation_id": uuid4(),
        },
        {"bot_id": uuid4(), "session_id": uuid4(), "session_kind": "authenticated"},
        {
            "bot_id": uuid4(),
            "session_id": uuid4(),
            "session_kind": "authenticated",
            "user_id": uuid4(),
            "external_user_id": "host-user-1",
        },
    ],
)
def test_session_claims_schema_rejects_ambiguous_or_anonymous_scoped_identities(
    invalid_payload: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        SessionClaims.model_validate(invalid_payload)
