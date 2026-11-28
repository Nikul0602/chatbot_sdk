"""Shared Redis client for rate limits and temporary session state."""

from __future__ import annotations

from functools import lru_cache
from typing import cast

from redis.asyncio import Redis

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_redis_client() -> Redis:
    """Return the process-wide Redis connection pool."""

    return cast(
        Redis,
        Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
            health_check_interval=30,
        ),
    )


async def close_redis_client() -> None:
    """Close the shared Redis pool during application shutdown if it was used."""

    if get_redis_client.cache_info().currsize == 0:
        return

    client = get_redis_client()
    await client.aclose()
    get_redis_client.cache_clear()
