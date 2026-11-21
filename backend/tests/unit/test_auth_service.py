"""Mocked tests for authentication persistence and anonymous Redis sessions."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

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
            value.id = uuid4()

    async def commit(self) -> None:
        self.committed += 1

    async def rollback(self) -> None:
        self.rolled_back += 1

    async def refresh(self, value: object) -> None:
        self.refreshed = value

    async def scalar(self, _statement: object) -> object:
        return self.scalar_result


@pytest.mark.asyncio
async def test_register_normalizes_email_and_never_returns_hash_as_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_service, "hash_password", lambda password: f"hash:{password}")
    session = _FakeSession()

    user = await auth_service.register_user(session, " Person@Example.com ", "test-password")

    assert user.email == "person@example.com"
    assert user.hashed_password == "hash:test-password"
    assert session.committed == 1
    assert session.refreshed is user


@pytest.mark.asyncio
async def test_duplicate_registration_rolls_back_and_raises_domain_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_service, "hash_password", lambda _password: "fake-hash")
    session = _FakeSession()

    async def fail_commit() -> None:
        raise IntegrityError("insert", {}, Exception("duplicate"))

    session.commit = fail_commit  # type: ignore[method-assign]

    with pytest.raises(auth_service.AccountAlreadyExistsError):
        await auth_service.register_user(session, "person@example.com", "test-password")

    assert session.rolled_back == 1


@pytest.mark.asyncio
async def test_login_rejects_missing_inactive_and_wrong_password_users(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_service, "verify_password", lambda _plain, _hashed: False)
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(_FakeSession(), "missing@example.com", "password")

    inactive = SimpleNamespace(id=uuid4(), is_active=False, hashed_password="fake")
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(_FakeSession(inactive), "inactive@example.com", "password")

    active = SimpleNamespace(id=uuid4(), is_active=True, hashed_password="fake")
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(_FakeSession(active), "active@example.com", "password")


@pytest.mark.asyncio
async def test_login_returns_jwt_for_active_user(monkeypatch: pytest.MonkeyPatch) -> None:
    user = SimpleNamespace(id=uuid4(), is_active=True, hashed_password="hash")
    monkeypatch.setattr(auth_service, "verify_password", lambda _plain, _hashed: True)
    monkeypatch.setattr(auth_service, "create_platform_jwt", lambda user_id: f"jwt:{user_id}")

    token = await auth_service.login_user(_FakeSession(user), " PERSON@example.com ", "password")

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


@pytest.mark.asyncio
async def test_token_creation_is_owner_scoped_and_stores_ttl_limited_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    owner = SimpleNamespace(id=uuid4())
    redis = _FakeRedis()
    encoded: list[tuple[UUID, str, str]] = []
    monkeypatch.setattr(auth_service, "get_settings", lambda: SimpleNamespace(redis_url="fake"))
    monkeypatch.setattr(auth_service.Redis, "from_url", lambda *_args, **_kwargs: redis)

    def encode_session_token(bot: UUID, session_id: str, kind: str) -> str:
        encoded.append((bot, session_id, kind))
        return "sdk-token"

    monkeypatch.setattr(auth_service, "encode_session_token", encode_session_token)

    token = await auth_service.create_session_token(
        _FakeSession(SimpleNamespace(id=bot_id, owner_id=owner.id)), bot_id, owner
    )

    assert token == "sdk-token"
    assert encoded[0][0] == bot_id
    assert encoded[0][2] == "anonymous"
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

    def redis_factory(*_args: object, **_kwargs: object) -> _FakeRedis:
        nonlocal redis_factory_calls
        redis_factory_calls += 1
        return _FakeRedis()

    monkeypatch.setattr(auth_service.Redis, "from_url", redis_factory)

    with pytest.raises(auth_service.BotAccessError):
        await auth_service.create_session_token(
            _FakeSession(), uuid4(), SimpleNamespace(id=uuid4())
        )

    assert redis_factory_calls == 0


@pytest.mark.asyncio
async def test_anonymous_session_validation_and_revocation_are_bot_scoped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session_id = uuid4()
    redis = _FakeRedis()
    key = auth_service.anonymous_session_key(bot_id, session_id)
    redis.values[key] = "active"
    monkeypatch.setattr(auth_service, "get_settings", lambda: SimpleNamespace(redis_url="fake"))
    monkeypatch.setattr(auth_service.Redis, "from_url", lambda *_args, **_kwargs: redis)

    assert await auth_service.is_anonymous_session_active(bot_id, session_id)
    await auth_service.end_anonymous_session(
        SessionClaims(bot_id=bot_id, session_id=session_id, session_kind="anonymous")
    )
    assert not await auth_service.is_anonymous_session_active(bot_id, session_id)
    assert redis.closed is True


@pytest.mark.asyncio
async def test_ending_authenticated_session_is_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        auth_service,
        "_revoke_anonymous_session",
        lambda *_args: pytest.fail("authenticated session should not be revoked via Redis"),
    )
    await auth_service.end_anonymous_session(
        SessionClaims(bot_id=uuid4(), session_id=uuid4(), session_kind="authenticated")
    )
