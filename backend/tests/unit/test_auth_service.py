"""Mocked tests for operator authentication and anonymous Redis sessions."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.auth import SessionClaims
from app.services import auth_service


class _FakeSession:
    def __init__(self, scalar_result: object = None) -> None:
        self.scalar_result = scalar_result
        self.added: object | None = None
        self.committed = 0
        self.rolled_back = 0
        self.refreshed: object | None = None

    def add(self, value: object) -> None:
        self.added = value
        if hasattr(value, "id"):
            setattr(value, "id", uuid4())

    async def commit(self) -> None:
        self.committed += 1

    async def rollback(self) -> None:
        self.rolled_back += 1

    async def refresh(self, value: object) -> None:
        self.refreshed = value

    async def scalar(self, _statement: object) -> object:
        return self.scalar_result


@pytest.mark.asyncio
async def test_login_rejects_missing_inactive_and_wrong_password_users(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_service,
        "get_settings",
        lambda: SimpleNamespace(operator_email="operator@example.com"),
    )

    def fake_verify_password(_plain: str, _hashed: str) -> bool:
        return False

    monkeypatch.setattr(auth_service, "verify_password", fake_verify_password)
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(
            cast(AsyncSession, _FakeSession()), "missing@example.com", "password"
        )

    inactive = SimpleNamespace(id=uuid4(), is_active=False, hashed_password="fake")
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(
            cast(AsyncSession, _FakeSession(inactive)),
            "operator@example.com",
            "password",
        )

    active = SimpleNamespace(id=uuid4(), is_active=True, hashed_password="fake")
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(
            cast(AsyncSession, _FakeSession(active)),
            "operator@example.com",
            "password",
        )


@pytest.mark.asyncio
async def test_login_returns_jwt_for_configured_operator(monkeypatch: pytest.MonkeyPatch) -> None:
    user = SimpleNamespace(id=uuid4(), is_active=True, hashed_password="hash")
    monkeypatch.setattr(
        auth_service,
        "get_settings",
        lambda: SimpleNamespace(operator_email="person@example.com"),
    )

    def fake_verify_password(_plain: str, _hashed: str) -> bool:
        return True

    def fake_create_platform_jwt(user_id: UUID | str) -> str:
        return f"jwt:{user_id}"

    monkeypatch.setattr(auth_service, "verify_password", fake_verify_password)
    monkeypatch.setattr(auth_service, "create_platform_jwt", fake_create_platform_jwt)

    token = await auth_service.login_user(
        cast(AsyncSession, _FakeSession(user)), " PERSON@example.com ", "password"
    )

    assert token == f"jwt:{user.id}"


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.set_calls: list[tuple[str, str, dict[str, object]]] = []
        self.closed = False

    async def set(self, key: str, value: str, **options: object) -> bool:
        self.set_calls.append((key, value, options))
        if options.get("nx") and key in self.values:
            return False
        self.values[key] = value
        return True

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def delete(self, key: str) -> int:
        return int(self.values.pop(key, None) is not None)

    async def aclose(self) -> None:
        self.closed = True


def _operator_settings() -> SimpleNamespace:
    return SimpleNamespace(redis_url="fake", operator_email="operator@example.com")


@pytest.mark.asyncio
async def test_token_creation_stores_ttl_limited_anonymous_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    bot = SimpleNamespace(id=bot_id, owner_id=uuid4())
    redis = _FakeRedis()
    encoded: list[tuple[UUID, str, str, str | None]] = []
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)

    def fake_from_url(*_args: object, **_kwargs: object) -> _FakeRedis:
        return redis

    monkeypatch.setattr(auth_service.Redis, "from_url", fake_from_url)

    def encode_session_token(
        requested_bot: UUID,
        session_id: str,
        kind: str,
        *,
        external_user_id: str | None = None,
    ) -> str:
        encoded.append((requested_bot, session_id, kind, external_user_id))
        return "sdk-token"

    monkeypatch.setattr(auth_service, "encode_session_token", encode_session_token)

    token = await auth_service.create_session_token(
        cast(AsyncSession, _FakeSession(bot)), bot_id
    )

    assert token == "sdk-token"
    assert encoded[0][0] == bot_id
    assert encoded[0][2:] == ("anonymous", None)
    key, value, options = redis.set_calls[0]
    session_id = UUID(encoded[0][1])
    assert key == auth_service.anonymous_session_key(bot_id, session_id)
    assert value == "active"
    assert options == {"ex": 900, "nx": True}
    assert redis.closed is True


@pytest.mark.asyncio
async def test_session_token_creation_rejects_non_owned_bot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis_factory_calls = 0
    statement_sql = ""

    def redis_factory(*_args: object, **_kwargs: object) -> _FakeRedis:
        nonlocal redis_factory_calls
        redis_factory_calls += 1
        return _FakeRedis()

    class _NoOwnedBotSession:
        async def scalar(self, statement: object) -> None:
            nonlocal statement_sql
            statement_sql = str(statement.compile(dialect=dialect()))  # type: ignore[attr-defined]
            return None

    monkeypatch.setattr(auth_service, "Redis", SimpleNamespace(from_url=redis_factory))
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)

    with pytest.raises(auth_service.BotAccessError):
        await auth_service.create_session_token(
            cast(AsyncSession, _NoOwnedBotSession()), uuid4()
        )

    assert redis_factory_calls == 0
    assert "JOIN users ON bots.owner_id = users.id" in statement_sql
    assert "users.email" in statement_sql
    assert "users.is_active IS true" in statement_sql


@pytest.mark.asyncio
async def test_authenticated_token_uses_host_identity_without_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    external_user_id = "customer-123"
    bot = SimpleNamespace(id=bot_id, owner_id=uuid4())
    encoded: list[tuple[UUID, str, str, str | None]] = []
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)

    def fail_from_url(*_args: object, **_kwargs: object) -> Any:
        pytest.fail("authenticated tokens do not need Redis")

    monkeypatch.setattr(
        auth_service.Redis,
        "from_url",
        fail_from_url,
    )

    def encode_session_token(
        requested_bot: UUID,
        session_id: str,
        kind: str,
        *,
        external_user_id: str | None = None,
    ) -> str:
        encoded.append((requested_bot, session_id, kind, external_user_id))
        return "authenticated-sdk-token"

    monkeypatch.setattr(auth_service, "encode_session_token", encode_session_token)
    token = await auth_service.create_session_token(
        cast(AsyncSession, _FakeSession(bot)), bot_id, external_user_id
    )

    assert token == "authenticated-sdk-token"
    assert encoded[0][0] == bot_id
    assert encoded[0][2:] == ("authenticated", external_user_id)


@pytest.mark.asyncio
async def test_anonymous_session_validation_and_revocation_are_bot_scoped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session_id = uuid4()
    redis = _FakeRedis()
    key = auth_service.anonymous_session_key(bot_id, session_id)
    redis.values[key] = "active"
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)

    def fake_from_url(*_args: object, **_kwargs: object) -> _FakeRedis:
        return redis

    monkeypatch.setattr(auth_service.Redis, "from_url", fake_from_url)

    assert await auth_service.is_anonymous_session_active(bot_id, session_id)
    await auth_service.end_anonymous_session(
        SessionClaims(bot_id=bot_id, session_id=session_id, session_kind="anonymous")
    )
    assert not await auth_service.is_anonymous_session_active(bot_id, session_id)
    assert redis.closed is True


@pytest.mark.asyncio
async def test_ending_authenticated_session_is_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail_revoke(*_args: object, **_kwargs: object) -> None:
        pytest.fail("authenticated session should not be revoked via Redis")

    monkeypatch.setattr(
        auth_service,
        "_revoke_anonymous_session",
        fail_revoke,
    )
    await auth_service.end_anonymous_session(
        SessionClaims(
            bot_id=uuid4(),
            session_id=uuid4(),
            session_kind="authenticated",
            external_user_id="verified-host-user",
        )
    )
