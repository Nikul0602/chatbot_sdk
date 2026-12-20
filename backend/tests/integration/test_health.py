"""Focused tests for the health endpoint and its backing-service checks."""

import asyncio
from typing import Any, Self

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.router import router
from app.api.v1 import health as health_module
from app.core.errors import register_exception_handlers


def _health_app() -> FastAPI:
    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    return application


def test_health_returns_ok_when_database_and_redis_are_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def check_database() -> None:
        calls.append("database")

    async def check_redis() -> None:
        calls.append("redis")

    monkeypatch.setattr(health_module, "_check_database", check_database)
    monkeypatch.setattr(health_module, "_check_redis", check_redis)

    response = TestClient(_health_app()).get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert set(calls) == {"database", "redis"}


@pytest.mark.parametrize("failed_service", ["database", "redis"])
def test_health_returns_sanitized_503_if_either_service_fails(
    monkeypatch: pytest.MonkeyPatch, failed_service: str
) -> None:
    calls: list[str] = []

    async def check_database() -> None:
        calls.append("database")
        if failed_service == "database":
            raise OSError("private database connection details")

    async def check_redis() -> None:
        calls.append("redis")
        if failed_service == "redis":
            raise OSError("private redis connection details")

    monkeypatch.setattr(health_module, "_check_database", check_database)
    monkeypatch.setattr(health_module, "_check_redis", check_redis)

    response = TestClient(_health_app()).get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "SERVER_ERROR",
            "message": "An unexpected server error occurred.",
        }
    }
    assert "private" not in response.text
    assert set(calls) == {"database", "redis"}


@pytest.mark.asyncio
async def test_redis_check_closes_client_after_ping(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeRedis:
        pinged = False
        closed = False

        async def ping(self) -> bool:
            self.pinged = True
            return True

        async def aclose(self) -> None:
            self.closed = True

    fake_client = FakeRedis()
    monkeypatch.setattr(health_module, "create_redis_client", lambda: fake_client)

    await health_module._check_redis()

    assert fake_client.pinged is True
    assert fake_client.closed is True


@pytest.mark.asyncio
async def test_redis_check_closes_client_when_ping_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    class FailingRedis:
        closed = False

        async def ping(self) -> bool:
            raise TimeoutError("timed out")

        async def aclose(self) -> None:
            self.closed = True

    fake_client = FailingRedis()
    monkeypatch.setattr(health_module, "create_redis_client", lambda: fake_client)

    with pytest.raises(TimeoutError):
        await health_module._check_redis()

    assert fake_client.closed is True


@pytest.mark.asyncio
async def test_database_check_runs_ping_query_and_closes_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeConnection:
        query: str | None = None
        closed = False

        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *_args: object) -> None:
            self.closed = True

        async def execute(self, query: Any) -> None:
            self.query = str(query)

    class FakeEngine:
        connection = FakeConnection()

        def connect(self) -> FakeConnection:
            return self.connection

    engine = FakeEngine()
    monkeypatch.setattr(health_module, "get_engine", lambda: engine)

    await health_module._check_database()

    assert engine.connection.query == "SELECT 1"
    assert engine.connection.closed is True


@pytest.mark.parametrize("stalled_service", ["database", "redis"])
def test_health_times_out_stalled_service_with_sanitized_503(
    monkeypatch: pytest.MonkeyPatch,
    stalled_service: str,
) -> None:
    cancelled = False

    async def fast_ok() -> None:
        return None

    async def stalled() -> None:
        nonlocal cancelled
        try:
            await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            cancelled = True
            raise

    monkeypatch.setattr(health_module, "HEALTH_CHECK_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(
        health_module,
        "_check_database",
        stalled if stalled_service == "database" else fast_ok,
    )
    monkeypatch.setattr(
        health_module,
        "_check_redis",
        stalled if stalled_service == "redis" else fast_ok,
    )

    response = TestClient(_health_app()).get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "SERVER_ERROR",
            "message": "An unexpected server error occurred.",
        }
    }
    assert cancelled is True


def test_live_returns_ok_without_calling_dependency_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def must_not_run() -> None:
        raise AssertionError("liveness probe must not query backing services")

    monkeypatch.setattr(health_module, "_check_database", must_not_run)
    monkeypatch.setattr(health_module, "_check_redis", must_not_run)

    response = TestClient(_health_app()).get("/api/v1/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_returns_503_without_waiting_on_slow_cancel_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_calls = 0
    release_cleanup = asyncio.Event()

    async def slow_cleanup_db() -> None:
        nonlocal db_calls
        db_calls += 1
        if db_calls == 1:
            try:
                await asyncio.sleep(5.0)
            except asyncio.CancelledError:
                await release_cleanup.wait()
                raise

    async def fast_redis() -> None:
        return None

    monkeypatch.setattr(health_module, "HEALTH_CHECK_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(health_module, "_check_database", slow_cleanup_db)
    monkeypatch.setattr(health_module, "_check_redis", fast_redis)

    with pytest.raises(Exception) as first_exc:
        await asyncio.wait_for(health_module.health_check(), timeout=0.5)
    assert getattr(first_exc.value, "status_code", None) == 503
    assert db_calls == 1

    # Immediate retry fast-fails without spawning a duplicate stalled DB probe.
    with pytest.raises(Exception) as second_exc:
        await asyncio.wait_for(health_module.health_check(), timeout=0.1)
    assert getattr(second_exc.value, "status_code", None) == 503
    assert db_calls == 1

    release_cleanup.set()
    await asyncio.sleep(0.02)

    result = await health_module.health_check()
    assert result.status == "ok"
    assert db_calls == 2
