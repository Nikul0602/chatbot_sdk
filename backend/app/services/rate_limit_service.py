"""Atomic Redis-backed per-session and installation request limits."""

from __future__ import annotations

from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal, cast
from uuid import UUID, uuid4

from redis.exceptions import RedisError

from app.core.config import get_settings
from app.integrations.redis_client import get_redis_client

_LIMIT_REQUEST_SCRIPT = """
local now = redis.call('TIME')
local now_ms = tonumber(now[1]) * 1000 + math.floor(tonumber(now[2]) / 1000)
local window_ms = tonumber(ARGV[1])
local session_limit = tonumber(ARGV[2])
local request_member = ARGV[3]
local installation_limit = tonumber(ARGV[4])
local installation_ttl = tonumber(ARGV[5])

redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now_ms - window_ms)

local installation_count = tonumber(redis.call('GET', KEYS[2]) or '0')
if installation_count >= installation_limit then
    return {2, installation_ttl}
end

local session_count = redis.call('ZCARD', KEYS[1])
if session_count >= session_limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    local retry_after = math.ceil((tonumber(oldest[2]) + window_ms - now_ms) / 1000)
    return {1, math.max(retry_after, 1)}
end

redis.call('ZADD', KEYS[1], now_ms, request_member)
redis.call('PEXPIRE', KEYS[1], window_ms)
local updated_count = redis.call('INCR', KEYS[2])
if updated_count == 1 then
    redis.call('EXPIRE', KEYS[2], installation_ttl)
end

return {0, 0}
"""


_LOGIN_SCRIPT = """
local retry = 0
for i, key in ipairs(KEYS) do
    if tonumber(redis.call('GET', key) or '0') >= tonumber(ARGV[i]) then
        retry = math.max(retry, redis.call('TTL', key), 1)
    end
end
if retry > 0 then return retry end
for _, key in ipairs(KEYS) do
    if redis.call('INCR', key) == 1 then redis.call('EXPIRE', key, 60) end
end
return 0
"""


async def enforce_login_limits(client_ip: str, email: str) -> None:
    """Charge all three login windows atomically, without storing email or IP in keys."""
    settings = get_settings()
    prefix = "chatbot:rate-limit:login"
    try:
        retry = await cast(
            Awaitable[object],
            get_redis_client().eval(
                _LOGIN_SCRIPT,
                3,
                f"{prefix}:ip:{sha256(client_ip.encode()).hexdigest()}",
                f"{prefix}:email:{sha256(email.strip().casefold().encode()).hexdigest()}",
                f"{prefix}:installation",
                str(settings.login_attempts_per_ip),
                str(settings.login_attempts_per_email),
                str(settings.login_attempts_per_installation),
            ),
        )
    except RedisError as exc:
        raise RateLimitStoreUnavailable from exc
    if not isinstance(retry, int) or retry < 0:
        raise RateLimitStoreUnavailable
    if retry:
        raise RateLimitExceeded("login", retry)


class RateLimitExceeded(Exception):
    """Raised when either the session or installation request cap is reached."""

    def __init__(
        self, scope: Literal["session", "installation", "login"], retry_after: int
    ) -> None:
        self.scope = scope
        self.retry_after = max(retry_after, 1)
        super().__init__(f"The {scope} request limit has been reached.")


class RateLimitStoreUnavailable(Exception):
    """Raised when Redis cannot enforce the configured request limits."""


def _installation_window(now: datetime) -> tuple[str, int]:
    """Return the UTC-day key and seconds remaining in that day."""

    day_end = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    ttl = max(1, int((day_end - now).total_seconds()))
    return now.strftime("%Y%m%d"), ttl


async def enforce_request_limits(
    bot_id: UUID,
    session_id: UUID,
    *,
    per_session_limit: int,
    per_session_window_seconds: int,
    installation_daily_limit: int,
) -> None:
    """Atomically charge one request against both configured limits.

    Redis server time drives the sliding window. A UTC-day counter is shared by
    every session in this self-hosted installation, so new sessions cannot reset
    the installation-wide allowance.
    """

    now = datetime.now(UTC)
    day_key, installation_ttl = _installation_window(now)
    session_key = f"chatbot:rate-limit:session:{bot_id}:{session_id}"
    installation_key = f"chatbot:rate-limit:installation:{day_key}"

    try:
        result = await cast(
            Awaitable[object],
            get_redis_client().eval(
                _LIMIT_REQUEST_SCRIPT,
                2,
                session_key,
                installation_key,
                str(per_session_window_seconds * 1000),
                str(per_session_limit),
                uuid4().hex,
                str(installation_daily_limit),
                str(installation_ttl),
            ),
        )
    except RedisError as exc:
        raise RateLimitStoreUnavailable from exc

    if not isinstance(result, (list, tuple)) or len(result) != 2:
        raise RateLimitStoreUnavailable

    try:
        result_code, retry_after = int(result[0]), int(result[1])
    except (TypeError, ValueError) as exc:
        raise RateLimitStoreUnavailable from exc
    if result_code == 1:
        raise RateLimitExceeded("session", retry_after)
    if result_code == 2:
        raise RateLimitExceeded("installation", retry_after)
    if result_code != 0:
        raise RateLimitStoreUnavailable


async def enforce_session_request_limits(bot_id: UUID, session_id: UUID) -> None:
    """Enforce the configured per-session and per-installation request caps."""

    settings = get_settings()
    await enforce_request_limits(
        bot_id,
        session_id,
        per_session_limit=settings.rate_limit_session_requests,
        per_session_window_seconds=settings.rate_limit_session_window_seconds,
        installation_daily_limit=settings.installation_daily_request_limit,
    )
