"""Shared Redis client for rate limits, sessions, and health probes."""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from typing import Any, cast

from redis.asyncio import Redis
from redis.asyncio.connection import Connection

from app.core.config import get_settings

REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS = 5.0
REDIS_SOCKET_TIMEOUT_SECONDS = 2.0
REDIS_HEALTH_CHECK_INTERVAL_SECONDS = 30
REDIS_HAPPY_EYEBALLS_DELAY_SECONDS = 0.25


class _HappyEyeballsConnection(Connection):
    """Overlap IPv6/IPv4 attempts so dual-stack hostnames fail over quickly."""

    def _connection_arguments(self) -> Mapping[str, Any]:
        kwargs = dict(super()._connection_arguments())
        kwargs["happy_eyeballs_delay"] = REDIS_HAPPY_EYEBALLS_DELAY_SECONDS
        return kwargs


def create_redis_client() -> Redis:
    """Create a Redis client configured with shared timeouts and dual-stack fallback."""

    return cast(
        Redis,
        Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS,
            socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
            health_check_interval=REDIS_HEALTH_CHECK_INTERVAL_SECONDS,
            connection_class=_HappyEyeballsConnection,
        ),
    )


@lru_cache(maxsize=1)
def get_redis_client() -> Redis:
    """Return the process-wide Redis connection pool."""

    return create_redis_client()


async def close_redis_client() -> None:
    """Close the shared Redis pool during application shutdown if it was used."""

    if get_redis_client.cache_info().currsize == 0:
        return

    client = get_redis_client()
    await client.aclose()
    get_redis_client.cache_clear()
