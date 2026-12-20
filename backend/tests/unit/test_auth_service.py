"""Mocked tests for operator auth, session renewal, resumption, and expiry cleanup."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from threading import get_ident
from types import SimpleNamespace
from unittest.mock import ANY
from uuid import UUID, uuid4

import pytest
from redis.exceptions import RedisError
from sqlalchemy.dialects.postgresql import dialect

from app.schemas.auth import SessionClaims
from app.services import auth_service


class _FakeSession:
    def __init__(
        self,
        scalar_result: object = None,
        *,
        scalar_results: list[object] | None = None,
    ) -> None:
        self.scalar_result = scalar_result
        self.scalar_results = list(scalar_results) if scalar_results is not None else None
        self.added: object | None = None
        self.committed = 0
        self.rolled_back = 0
        self.refreshed: object | None = None
        self.statements: list[object] = []
        self.in_transaction = False
        self.begin_count = 0

    def begin(self):
        session = self

        class _Txn:
            async def __aenter__(self) -> _FakeSession:
                assert not session.in_transaction
                session.in_transaction = True
                session.begin_count += 1
                return session

            async def __aexit__(self, *_args: object) -> None:
                session.in_transaction = False

        return _Txn()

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

    async def scalar(self, statement: object) -> object:
        self.statements.append(statement)
        if self.scalar_results is not None:
            return self.scalar_results.pop(0) if self.scalar_results else None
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
    monkeypatch.setattr(auth_service, "verify_password", lambda _plain, _hashed: False)
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(_FakeSession(), "missing@example.com", "password")

    inactive = SimpleNamespace(id=uuid4(), is_active=False, hashed_password="fake")
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(_FakeSession(inactive), "operator@example.com", "password")

    active = SimpleNamespace(id=uuid4(), is_active=True, hashed_password="fake")
    with pytest.raises(auth_service.InvalidCredentialsError):
        await auth_service.login_user(_FakeSession(active), "operator@example.com", "password")


@pytest.mark.asyncio
async def test_login_returns_jwt_for_configured_operator(monkeypatch: pytest.MonkeyPatch) -> None:
    user = SimpleNamespace(id=uuid4(), is_active=True, hashed_password="hash")
    monkeypatch.setattr(
        auth_service,
        "get_settings",
        lambda: SimpleNamespace(operator_email="person@example.com"),
    )
    event_thread = get_ident()

    def verify(_plain: str, _hashed: str) -> bool:
        assert get_ident() != event_thread
        return True

    monkeypatch.setattr(auth_service, "verify_password", verify)
    monkeypatch.setattr(auth_service, "create_platform_jwt", lambda user_id: f"jwt:{user_id}")

    token = await auth_service.login_user(_FakeSession(user), " PERSON@example.com ", "password")

    assert token == f"jwt:{user.id}"


class _FakeRedis:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.values: dict[str, str] = {}
        self.zsets: dict[str, dict[str, float]] = {}
        self.set_calls: list[tuple[str, str, dict[str, object]]] = []
        self.closed = False
        self.error = error

    async def set(self, key: str, value: str, **options: object) -> bool:
        if self.error is not None:
            raise self.error
        self.set_calls.append((key, value, options))
        if options.get("nx") and key in self.values:
            return False
        self.values[key] = value
        return True

    async def get(self, key: str) -> str | None:
        if self.error is not None:
            raise self.error
        return self.values.get(key)

    async def delete(self, key: str) -> int:
        if self.error is not None:
            raise self.error
        return int(self.values.pop(key, None) is not None)

    async def zadd(self, key: str, mapping: dict[str, float]) -> int:
        if self.error is not None:
            raise self.error
        bucket = self.zsets.setdefault(key, {})
        added = sum(1 for member in mapping if member not in bucket)
        bucket.update(mapping)
        return added

    async def zrem(self, key: str, *members: str) -> int:
        if self.error is not None:
            raise self.error
        bucket = self.zsets.get(key, {})
        removed = 0
        for member in members:
            if member in bucket:
                bucket.pop(member)
                removed += 1
        return removed

    async def zrangebyscore(
        self,
        key: str,
        min_score: object,
        max_score: float,
        *,
        start: int = 0,
        num: int | None = None,
    ) -> list[str]:
        if self.error is not None:
            raise self.error
        low = float("-inf") if min_score == "-inf" else float(str(min_score))
        matches = [
            member
            for member, score in sorted(self.zsets.get(key, {}).items(), key=lambda item: item[1])
            if low <= score <= float(max_score)
        ]
        if num is not None:
            return matches[start : start + num]
        return matches[start:]

    async def eval(
        self,
        _script: str,
        _numkeys: int,
        session_key: str,
        expiry_key: str,
        active_value: str,
        ttl_str: str,
        member: str,
    ) -> int:
        if self.error is not None:
            raise self.error
        state = self.values.get(session_key)
        now = int(datetime.now(UTC).timestamp())
        expiry = now + int(ttl_str)
        if member:
            if not state or not state.isdecimal() or int(state) <= now:
                return 0
            expiry = min(expiry, int(state))
            self.zsets.setdefault(expiry_key, {})[member] = expiry
        elif state != active_value:
            return 0
        return expiry

    async def aclose(self) -> None:
        self.closed = True


def _operator_settings() -> SimpleNamespace:
    return SimpleNamespace(
        anonymous_max_lifetime_seconds=86400,
        redis_url="fake",
        operator_email="operator@example.com",
    )


@pytest.mark.asyncio
async def test_token_creation_stores_ttl_limited_anonymous_session_and_expiry_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    bot = SimpleNamespace(id=bot_id, owner_id=uuid4())
    redis = _FakeRedis()
    encoded: list[tuple[UUID, str, str, UUID | None, str | None, UUID | None]] = []
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(auth_service, "get_redis_client", lambda: redis)

    def encode_session_token(
        requested_bot: UUID,
        session_id: str,
        kind: str,
        *,
        max_expires_at: int | None = None,
        user_id: UUID | None = None,
        external_user_id: str | None = None,
        conversation_id: UUID | None = None,
    ) -> str:
        encoded.append(
            (requested_bot, session_id, kind, user_id, external_user_id, conversation_id)
        )
        return "sdk-token"

    monkeypatch.setattr(auth_service, "encode_session_token", encode_session_token)

    token = await auth_service.create_session_token(_FakeSession(bot), bot_id)

    assert token == "sdk-token"
    assert encoded[0][0] == bot_id
    assert encoded[0][2:] == ("anonymous", None, None, None)
    key, value, options = redis.set_calls[0]
    session_id = UUID(encoded[0][1])
    assert key == auth_service.anonymous_session_key(bot_id, session_id)
    assert options == {"exat": int(value) - 86400 + 900, "nx": True}
    assert 86395 <= int(value) - datetime.now(UTC).timestamp() <= 86400
    assert f"{bot_id}:{session_id}" in redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY]
    assert redis.closed is False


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

    monkeypatch.setattr(auth_service, "get_redis_client", redis_factory)
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)

    with pytest.raises(auth_service.BotAccessError):
        await auth_service.create_session_token(_NoOwnedBotSession(), uuid4())  # type: ignore[arg-type]

    assert redis_factory_calls == 0
    assert "JOIN users ON bots.owner_id = users.id" in statement_sql
    assert "users.email" in statement_sql
    assert "users.is_active IS true" in statement_sql


@pytest.mark.asyncio
async def test_authenticated_host_and_platform_tokens_track_redis_and_verify_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    user_id = uuid4()
    conversation_id = uuid4()
    bot = SimpleNamespace(id=bot_id, owner_id=user_id)
    conversation = SimpleNamespace(id=conversation_id, bot_id=bot_id)
    redis = _FakeRedis()
    encoded: list[tuple[UUID, str, str, UUID | None, str | None, UUID | None]] = []
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(auth_service, "get_redis_client", lambda: redis)

    def encode_session_token(
        requested_bot: UUID,
        session_id: str,
        kind: str,
        *,
        max_expires_at: int | None = None,
        user_id: UUID | None = None,
        external_user_id: str | None = None,
        conversation_id: UUID | None = None,
    ) -> str:
        encoded.append(
            (requested_bot, session_id, kind, user_id, external_user_id, conversation_id)
        )
        return "authenticated-sdk-token"

    monkeypatch.setattr(auth_service, "encode_session_token", encode_session_token)

    host_session = _FakeSession(scalar_results=[bot, conversation])
    token = await auth_service.create_session_token(
        host_session,
        bot_id,
        "customer-123",
        conversation_id=conversation_id,
    )
    assert token == "authenticated-sdk-token"
    assert encoded[-1][2:] == ("authenticated", None, "customer-123", conversation_id)
    assert auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY not in redis.zsets
    assert redis.set_calls[-1][0] == auth_service.authenticated_session_key(
        bot_id, UUID(encoded[-1][1])
    )

    platform_session = _FakeSession(scalar_results=[bot, conversation])
    platform_token = await auth_service.create_session_token(
        platform_session,
        bot_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    assert platform_token == "authenticated-sdk-token"
    assert encoded[-1][2:] == ("authenticated", user_id, None, conversation_id)
    bot_sql = str(platform_session.statements[0].compile(dialect=dialect()))  # type: ignore[attr-defined]
    assert "bots.owner_id =" in bot_sql


@pytest.mark.asyncio
async def test_resumption_rejects_unowned_conversation_and_anonymous_resumption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    bot = SimpleNamespace(id=bot_id, owner_id=uuid4())
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(
        auth_service,
        "get_redis_client",
        lambda: pytest.fail("rejected resumption must not touch Redis"),
    )

    with pytest.raises(auth_service.InvalidSessionRequestError):
        await auth_service.create_session_token(_FakeSession(bot), bot_id, conversation_id=uuid4())

    with pytest.raises(auth_service.InvalidSessionRequestError):
        await auth_service.create_session_token(
            _FakeSession(bot), bot_id, "customer-123", user_id=uuid4()
        )

    with pytest.raises(auth_service.ConversationAccessError):
        await auth_service.create_session_token(
            _FakeSession(scalar_results=[bot, None]),
            bot_id,
            "customer-123",
            conversation_id=uuid4(),
        )


@pytest.mark.asyncio
async def test_session_validation_and_revocation_cover_anonymous_and_authenticated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    anon_session_id = uuid4()
    auth_session_id = uuid4()
    redis = _FakeRedis()
    redis.values[auth_service.anonymous_session_key(bot_id, anon_session_id)] = "active"
    redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY] = {
        f"{bot_id}:{anon_session_id}": 999999.0
    }
    redis.values[auth_service.authenticated_session_key(bot_id, auth_session_id)] = "active"
    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(auth_service, "get_redis_client", lambda: redis)

    anon_claims = SessionClaims(bot_id=bot_id, session_id=anon_session_id, session_kind="anonymous")
    auth_claims = SessionClaims(
        bot_id=bot_id,
        session_id=auth_session_id,
        session_kind="authenticated",
        external_user_id="verified-host-user",
    )

    assert await auth_service.is_session_active(anon_claims)
    assert await auth_service.is_session_active(auth_claims)

    await auth_service.end_session(anon_claims)
    await auth_service.end_session(auth_claims)
    await auth_service.end_session(auth_claims)  # idempotent

    assert not await auth_service.is_session_active(anon_claims)
    assert not await auth_service.is_session_active(auth_claims)
    assert redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY] == {}
    assert redis.closed is False


@pytest.mark.asyncio
async def test_refresh_session_token_renews_active_session_and_rejects_revoked_or_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session_id = uuid4()
    conversation_id = uuid4()
    user_id = uuid4()
    bot = SimpleNamespace(id=bot_id, owner_id=user_id)
    conversation = SimpleNamespace(id=conversation_id, bot_id=bot_id)
    redis = _FakeRedis()
    anon_key = auth_service.anonymous_session_key(bot_id, session_id)
    deadline = int(datetime.now(UTC).timestamp()) + 30
    redis.values[anon_key] = str(deadline)
    redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY] = {f"{bot_id}:{session_id}": 10.0}

    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(auth_service, "get_redis_client", lambda: redis)
    encoded: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        auth_service,
        "encode_session_token",
        lambda *args, **kwargs: encoded.append((args, kwargs)) or "renewed-token",
    )

    anon_claims = SessionClaims(bot_id=bot_id, session_id=session_id, session_kind="anonymous")
    renewed = await auth_service.refresh_session_token(_FakeSession(bot), anon_claims)
    assert renewed[0] == "renewed-token"
    assert 0 < renewed[1] <= 30
    assert redis.values[anon_key] == str(deadline)
    assert await auth_service.is_session_active(anon_claims)
    assert (
        redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY][f"{bot_id}:{session_id}"]
        == deadline
    )
    assert encoded[-1] == (
        (bot_id, str(session_id), "anonymous"),
        {
            "user_id": None,
            "external_user_id": None,
            "conversation_id": None,
            "max_expires_at": deadline,
        },
    )

    redis.values[anon_key] = str(deadline - 31)
    assert not await auth_service.is_session_active(anon_claims)
    with pytest.raises(auth_service.SessionInactiveError):
        await auth_service.refresh_session_token(_FakeSession(bot), anon_claims)

    # Revoking prevents refresh and never revives the Redis key.
    await auth_service.end_session(anon_claims)
    with pytest.raises(auth_service.SessionInactiveError):
        await auth_service.refresh_session_token(_FakeSession(bot), anon_claims)
    assert anon_key not in redis.values

    # Authenticated platform-user scoped session preserves user_id and conversation_id.
    auth_session_id = uuid4()
    redis.values[auth_service.authenticated_session_key(bot_id, auth_session_id)] = "active"
    auth_claims = SessionClaims(
        bot_id=bot_id,
        session_id=auth_session_id,
        session_kind="authenticated",
        user_id=user_id,
        conversation_id=conversation_id,
    )
    renewed_auth = await auth_service.refresh_session_token(
        _FakeSession(scalar_results=[bot, conversation]),
        auth_claims,
    )
    assert renewed_auth[0] == "renewed-token"
    assert 895 <= renewed_auth[1] <= 900
    assert encoded[-1] == (
        (bot_id, str(auth_session_id), "authenticated"),
        {
            "user_id": user_id,
            "external_user_id": None,
            "conversation_id": conversation_id,
            "max_expires_at": ANY,
        },
    )

    # Deleted conversation rejects refresh.
    with pytest.raises(auth_service.SessionInactiveError):
        await auth_service.refresh_session_token(
            _FakeSession(scalar_results=[bot, None]),
            auth_claims,
        )


@pytest.mark.asyncio
async def test_cleanup_expired_anonymous_sessions_deletes_expired_and_skips_active(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    expired_session = uuid4()
    deadline_expired_session = uuid4()
    refreshed_session = uuid4()
    unindexed_stale_session = uuid4()
    unindexed_active_session = uuid4()
    now = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)

    redis = _FakeRedis()
    redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY] = {
        f"{bot_id}:{expired_session}": (now - timedelta(seconds=1)).timestamp(),
        f"{bot_id}:{deadline_expired_session}": (now - timedelta(seconds=1)).timestamp(),
        f"{bot_id}:{refreshed_session}": (now - timedelta(seconds=1)).timestamp(),
        "malformed-entry": (now - timedelta(seconds=10)).timestamp(),
    }
    redis.values[auth_service.anonymous_session_key(bot_id, deadline_expired_session)] = str(
        int((now - timedelta(seconds=1)).timestamp())
    )
    redis.values[auth_service.anonymous_session_key(bot_id, refreshed_session)] = "active"
    redis.values[auth_service.anonymous_session_key(bot_id, unindexed_active_session)] = "active"

    session = _FakeSession()
    redis_tx_states: list[tuple[str, bool]] = []
    real_zrangebyscore = redis.zrangebyscore
    real_get = redis.get
    real_zrem = redis.zrem

    async def tracked_zrangebyscore(*args, **kwargs):
        redis_tx_states.append(("zrangebyscore", session.in_transaction))
        return await real_zrangebyscore(*args, **kwargs)

    async def tracked_get(*args, **kwargs):
        redis_tx_states.append(("get", session.in_transaction))
        return await real_get(*args, **kwargs)

    async def tracked_zrem(*args, **kwargs):
        redis_tx_states.append(("zrem", session.in_transaction))
        return await real_zrem(*args, **kwargs)

    redis.zrangebyscore = tracked_zrangebyscore  # type: ignore[method-assign]
    redis.get = tracked_get  # type: ignore[method-assign]
    redis.zrem = tracked_zrem  # type: ignore[method-assign]

    class _FakeConversationRepo:
        stale_calls: list[tuple[datetime, int]] = []

        def __init__(self, repo_session: _FakeSession) -> None:
            self._session = repo_session

        async def list_stale_anonymous_sessions(
            self,
            inactive_before: datetime,
            *,
            limit: int = 100,
        ) -> list[tuple[UUID, UUID]]:
            assert self._session.in_transaction is True
            type(self).stale_calls.append((inactive_before, limit))
            return [
                (bot_id, expired_session),  # already handled in primary pass
                (bot_id, unindexed_stale_session),
                (bot_id, unindexed_active_session),
            ]

    deleted_calls: list[tuple[UUID, UUID]] = []

    async def fake_delete(
        target_session_obj: _FakeSession,
        target_bot: UUID,
        target_session: UUID,
        *,
        commit: bool = True,
    ) -> int:
        assert commit is False
        assert target_session_obj.in_transaction is True
        deleted_calls.append((target_bot, target_session))
        return 0 if target_session == deadline_expired_session else 1

    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(auth_service, "get_redis_client", lambda: redis)
    monkeypatch.setattr(auth_service, "ConversationRepository", _FakeConversationRepo)
    monkeypatch.setattr(auth_service, "delete_anonymous_session_conversations", fake_delete)

    deleted = await auth_service.cleanup_expired_anonymous_sessions(session, now=now, batch_size=10)

    assert deleted == 2
    assert session.in_transaction is False
    assert session.begin_count == 4
    assert redis_tx_states
    assert all(in_tx is False for _op, in_tx in redis_tx_states)
    assert deleted_calls == [
        (bot_id, expired_session),
        (bot_id, deadline_expired_session),
        (bot_id, unindexed_stale_session),
    ]
    assert _FakeConversationRepo.stale_calls == [(now - timedelta(minutes=15), 6)]
    expiries = redis.zsets[auth_service.ANONYMOUS_SESSION_EXPIRIES_KEY]
    assert f"{bot_id}:{expired_session}" not in expiries
    assert f"{bot_id}:{deadline_expired_session}" not in expiries
    assert "malformed-entry" not in expiries
    assert f"{bot_id}:{refreshed_session}" in expiries
    assert redis.closed is False


@pytest.mark.asyncio
async def test_session_operations_fail_closed_when_redis_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session_id = uuid4()
    bot = SimpleNamespace(id=bot_id, owner_id=uuid4())
    claims = SessionClaims(bot_id=bot_id, session_id=session_id, session_kind="anonymous")

    monkeypatch.setattr(auth_service, "get_settings", _operator_settings)
    monkeypatch.setattr(
        auth_service,
        "get_redis_client",
        lambda: _FakeRedis(error=RedisError("private redis host")),
    )

    with pytest.raises(auth_service.SessionStoreUnavailable):
        await auth_service.create_session_token(_FakeSession(bot), bot_id)
    with pytest.raises(auth_service.SessionStoreUnavailable):
        await auth_service.is_session_active(claims)
    with pytest.raises(auth_service.SessionStoreUnavailable):
        await auth_service.refresh_session_token(_FakeSession(bot), claims)
    with pytest.raises(auth_service.SessionStoreUnavailable):
        await auth_service.end_session(claims)
    with pytest.raises(auth_service.SessionStoreUnavailable):
        await auth_service.cleanup_expired_anonymous_sessions(_FakeSession())


@pytest.mark.asyncio
async def test_cleanup_runner_executes_periodically_and_stops_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    class _FakeSessionCtx:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *_args: object) -> None:
            return None

    async def fake_cleanup(_session: object) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient error")
        return 1

    monkeypatch.setattr(auth_service, "get_session_factory", lambda: _FakeSessionCtx)
    monkeypatch.setattr(auth_service, "cleanup_expired_anonymous_sessions", fake_cleanup)

    runner = auth_service.AnonymousSessionCleanupRunner(interval_seconds=0.01)
    await runner.start()
    try:
        for _ in range(20):
            if calls >= 2:
                break
            await asyncio.sleep(0.01)
    finally:
        await runner.stop()

    assert calls >= 2
    assert runner._task is None
