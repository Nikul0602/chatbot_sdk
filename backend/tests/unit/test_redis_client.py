"""Tests for the shared Redis client lifecycle."""

from types import SimpleNamespace

import pytest

from app.integrations import redis_client


@pytest.mark.asyncio
async def test_shared_redis_client_is_cached_and_closed_on_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    class FakeRedis:
        closed = False

        async def aclose(self) -> None:
            self.closed = True

    fake_client = FakeRedis()
    monkeypatch.setattr(
        redis_client,
        "get_settings",
        lambda: SimpleNamespace(redis_url="redis://test/0"),
    )
    monkeypatch.setattr(
        redis_client.Redis,
        "from_url",
        lambda *args, **kwargs: calls.append((args, kwargs)) or fake_client,
    )
    redis_client.get_redis_client.cache_clear()

    try:
        assert redis_client.get_redis_client() is fake_client
        assert redis_client.get_redis_client() is fake_client
        assert len(calls) == 1
        assert calls[0] == (
            ("redis://test/0",),
            {
                "decode_responses": True,
                "socket_connect_timeout": 2.0,
                "socket_timeout": 2.0,
                "health_check_interval": 30,
            },
        )

        await redis_client.close_redis_client()

        assert fake_client.closed is True
        assert redis_client.get_redis_client.cache_info().currsize == 0
    finally:
        redis_client.get_redis_client.cache_clear()


@pytest.mark.asyncio
async def test_shutdown_does_not_create_unused_redis_client() -> None:
    redis_client.get_redis_client.cache_clear()

    await redis_client.close_redis_client()

    assert redis_client.get_redis_client.cache_info().currsize == 0
