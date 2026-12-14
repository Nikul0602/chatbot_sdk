"""Unit tests for atomic Redis-backed rate-limit behavior."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from redis.exceptions import RedisError

from app.services import rate_limit_service


@pytest.mark.asyncio
async def test_login_limits_use_three_private_keys_and_normalize_email(monkeypatch):
    redis = _FakeRedis(0)
    monkeypatch.setattr(rate_limit_service, "get_redis_client", lambda: redis)
    monkeypatch.setattr(
        rate_limit_service,
        "get_settings",
        lambda: SimpleNamespace(
            login_attempts_per_ip=10, login_attempts_per_email=5, login_attempts_per_installation=60
        ),
    )
    await rate_limit_service.enforce_login_limits("192.0.2.1", " OP@example.com ")
    first = redis.eval_args
    assert first[1] == 3 and first[-3:] == ("10", "5", "60")
    assert "192.0.2.1" not in str(first) and "example.com" not in str(first)
    redis.result = 18
    with pytest.raises(rate_limit_service.RateLimitExceeded) as exc:
        await rate_limit_service.enforce_login_limits("192.0.2.1", "op@example.com")
    assert exc.value.retry_after == 18
    assert first == redis.eval_args
    redis.error = RedisError()
    with pytest.raises(rate_limit_service.RateLimitStoreUnavailable):
        await rate_limit_service.enforce_login_limits("192.0.2.1", "op@example.com")


class _FakeRedis:
    def __init__(self, result: object = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.eval_args: tuple[object, ...] | None = None

    async def eval(self, *args: object) -> object:
        self.eval_args = args
        if self.error is not None:
            raise self.error
        return self.result


@pytest.mark.asyncio
async def test_request_limits_use_atomic_script_and_session_installation_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_id = uuid4()
    session_id = uuid4()
    redis = _FakeRedis([0, 0])
    monkeypatch.setattr(rate_limit_service, "get_redis_client", lambda: redis)

    await rate_limit_service.enforce_request_limits(
        bot_id,
        session_id,
        per_session_limit=25,
        per_session_window_seconds=60,
        installation_daily_limit=15_000,
    )

    assert redis.eval_args is not None
    script, key_count, session_key, installation_key, *arguments = redis.eval_args
    assert "ZREMRANGEBYSCORE" in str(script)
    assert key_count == 2
    assert session_key == f"chatbot:rate-limit:session:{bot_id}:{session_id}"
    assert str(installation_key).startswith("chatbot:rate-limit:installation:")
    assert arguments[0:2] == ["60000", "25"]
    assert len(str(arguments[2])) == 32
    assert arguments[3] == "15000"
    assert int(arguments[4]) > 0


@pytest.mark.parametrize(
    ("result", "scope", "retry_after"),
    [([1, 7], "session", 7), ([2, 1800], "installation", 1800)],
)
@pytest.mark.asyncio
async def test_request_limits_raise_for_each_limit_scope(
    monkeypatch: pytest.MonkeyPatch,
    result: list[int],
    scope: str,
    retry_after: int,
) -> None:
    monkeypatch.setattr(rate_limit_service, "get_redis_client", lambda: _FakeRedis(result))

    with pytest.raises(rate_limit_service.RateLimitExceeded) as raised:
        await rate_limit_service.enforce_request_limits(
            uuid4(),
            uuid4(),
            per_session_limit=25,
            per_session_window_seconds=60,
            installation_daily_limit=15_000,
        )

    assert raised.value.scope == scope
    assert raised.value.retry_after == retry_after


@pytest.mark.asyncio
async def test_redis_errors_fail_closed_as_store_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        rate_limit_service,
        "get_redis_client",
        lambda: _FakeRedis(error=RedisError("private connection detail")),
    )

    with pytest.raises(rate_limit_service.RateLimitStoreUnavailable):
        await rate_limit_service.enforce_request_limits(
            uuid4(),
            uuid4(),
            per_session_limit=25,
            per_session_window_seconds=60,
            installation_daily_limit=15_000,
        )


def test_installation_window_uses_utc_day_and_midnight_expiry() -> None:
    now = datetime(2026, 11, 27, 23, 59, 30, tzinfo=UTC)

    day_key, ttl = rate_limit_service._installation_window(now)

    assert day_key == "20261127"
    assert ttl == 30
