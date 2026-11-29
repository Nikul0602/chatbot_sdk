"""Focused tests for the health endpoint and its backing-service checks."""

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
