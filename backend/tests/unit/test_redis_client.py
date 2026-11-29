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
        assert redis_client.create_redis_client() is fake_client
        assert redis_client.get_redis_client.cache_info().currsize == 0
        assert redis_client.get_redis_client() is fake_client
        assert redis_client.get_redis_client() is fake_client
        assert len(calls) == 2
        expected_call = (
            ("redis://test/0",),
            {
                "decode_responses": True,
                "socket_connect_timeout": redis_client.REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS,
                "socket_timeout": redis_client.REDIS_SOCKET_TIMEOUT_SECONDS,
                "health_check_interval": redis_client.REDIS_HEALTH_CHECK_INTERVAL_SECONDS,
                "connection_class": redis_client._HappyEyeballsConnection,
            },
        )
        assert calls[0] == expected_call
        assert calls[1] == expected_call

        await redis_client.close_redis_client()

        assert fake_client.closed is True
        assert redis_client.get_redis_client.cache_info().currsize == 0
    finally:
        redis_client.get_redis_client.cache_clear()


def test_happy_eyeballs_connection_enables_dual_stack_fallback() -> None:
    connection = redis_client._HappyEyeballsConnection(host="localhost", port=6379)

    assert connection._connection_arguments() == {
        "host": "localhost",
        "port": 6379,
        "happy_eyeballs_delay": redis_client.REDIS_HAPPY_EYEBALLS_DELAY_SECONDS,
    }


@pytest.mark.asyncio
async def test_shutdown_does_not_create_unused_redis_client() -> None:
    redis_client.get_redis_client.cache_clear()

    await redis_client.close_redis_client()

    assert redis_client.get_redis_client.cache_info().currsize == 0
