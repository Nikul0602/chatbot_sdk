"""Focused checks for FastAPI application middleware and wiring."""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import APIRouter, HTTPException
from fastapi.testclient import TestClient

from app import __main__ as app_cli
from app.__main__ import build_uvicorn_args
from app.core import logging as logging_module
from app.core.config import Settings, get_settings


@pytest.fixture
def main_module(monkeypatch: pytest.MonkeyPatch):
    environment = {
        "DATABASE_URL": "postgresql+psycopg://postgres:postgres@localhost:5432/chatbot",
        "REDIS_URL": "redis://localhost:6379/0",
        "OPERATOR_EMAIL": "operator@example.com",
        "JWT_SECRET": "j" * 32,
        "SESSION_TOKEN_SECRET": "s" * 32,
        "ALLOWED_ORIGINS": '["http://localhost:5173"]',
    }
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    get_settings.cache_clear()
    module = importlib.import_module("app.main")
    get_settings.cache_clear()

    async def no_op_startup_service(_settings=None) -> None:
        return None

    monkeypatch.setattr(module, "startup_service", no_op_startup_service)
    return module


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://postgres:postgres@localhost:5432/chatbot",
        redis_url="redis://localhost:6379/0",
        operator_email="operator@example.com",
        jwt_secret="j" * 32,
        session_token_secret="s" * 32,
        allowed_origins=["http://localhost:5173"],
    )


def test_app_registers_startup_hook_and_versioned_router(
    main_module, monkeypatch: pytest.MonkeyPatch
) -> None:
    startup_calls = 0

    async def fake_startup_service(_settings=None) -> None:
        nonlocal startup_calls
        startup_calls += 1

    test_router = APIRouter(prefix="/api/v1")

    @test_router.get("/wiring-check")
    async def wiring_check() -> dict[str, bool]:
        return {"included": True}

    monkeypatch.setattr(main_module, "api_router", test_router)
    monkeypatch.setattr(main_module, "startup_service", fake_startup_service)
    application = main_module.create_app(_settings())

    assert any(
        getattr(handler, "func", handler) is main_module.startup_service
        for handler in application.router.on_startup
    )

    with TestClient(application) as client:
        response = client.get("/api/v1/wiring-check")

    assert response.status_code == 200
    assert response.json() == {"included": True}
    assert startup_calls == 1
    assert response.headers.get("x-request-id")


def test_request_id_accepts_safe_value_and_replaces_invalid_value(main_module) -> None:
    client = TestClient(main_module.create_app(_settings()))

    accepted = client.get("/docs", headers={"X-Request-ID": "caller-safe-id_123"})
    replaced = client.get("/docs", headers={"X-Request-ID": "bad id with spaces"})

    assert accepted.headers["x-request-id"] == "caller-safe-id_123"
    assert replaced.headers["x-request-id"] != "bad id with spaces"
    assert replaced.headers["x-request-id"].isalnum()


def test_cors_allows_configured_origin_and_rejects_unknown_origin(main_module) -> None:
    client = TestClient(main_module.create_app(_settings()))
    preflight_headers = {
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST",
    }

    allowed = client.options("/api/v1/anything", headers=preflight_headers)
    denied = client.options(
        "/api/v1/anything",
        headers={**preflight_headers, "Origin": "https://untrusted.example"},
    )

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert allowed.headers.get("x-request-id")
    assert "access-control-allow-origin" not in denied.headers


def test_error_responses_keep_request_id_and_generic_404_code(main_module) -> None:
    application = main_module.create_app(_settings())

    @application.get("/api/v1/conversations/{conversation_id}")
    async def missing_conversation(conversation_id: str) -> None:
        raise HTTPException(status_code=404)

    client = TestClient(application)

    response = client.get("/missing-route", headers={"X-Request-ID": "request-404"})
    missing_conversation_response = client.get("/api/v1/conversations/unknown")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert response.headers["x-request-id"] == "request-404"
    assert missing_conversation_response.status_code == 404
    assert missing_conversation_response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_chat_message_body_limit_rejects_oversized_content_length(main_module) -> None:
    client = TestClient(main_module.create_app(_settings()))
    response = client.post(
        f"/api/v1/conversations/{uuid4()}/messages",
        json={"content": "x" * 70_000},
        headers={"X-Request-ID": "oversized-chat-body", "Origin": "http://localhost:5173"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert response.headers["x-request-id"] == "oversized-chat-body"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/auth/login",
        "/api/v1/auth/session_token",
        "/api/v1/conversations",
        f"/api/v1/conversations/{uuid4()}/messages",
        f"/api/v1/bots/{uuid4()}/knowledge/reindex",
        "/api/v1/test-large-body",
    ],
)
def test_request_body_limit_covers_json_and_non_upload_routes_with_cors(
    main_module,
    path: str,
) -> None:
    application = main_module.create_app(_settings())

    @application.post("/api/v1/test-large-body")
    async def accept_large_body(payload: dict[str, str]) -> dict[str, int]:
        return {"length": len(payload["content"])}

    client = TestClient(application)
    base_json = json.dumps({"content": "x"}, separators=(",", ":")).encode()
    exact_limit_body = base_json + b" " * (65_536 - len(base_json))
    over_limit_body = exact_limit_body + b" "

    ok = client.post(
        path,
        content=exact_limit_body,
        headers={"Content-Type": "application/json", "Origin": "http://localhost:5173"},
    )
    if path == "/api/v1/test-large-body":
        assert ok.status_code == 200
        assert ok.json() == {"length": 1}

    declared_too_large = client.post(
        path,
        content=over_limit_body,
        headers={
            "Content-Type": "application/json",
            "Origin": "http://localhost:5173",
            "X-Request-ID": "req-413-declared",
        },
    )
    assert declared_too_large.status_code == 413
    assert declared_too_large.json()["error"]["code"] == "INVALID_REQUEST"
    assert declared_too_large.headers["x-request-id"] == "req-413-declared"
    assert declared_too_large.headers["access-control-allow-origin"] == "http://localhost:5173"

    if path != f"/api/v1/bots/{uuid4()}/knowledge/reindex" and "/knowledge/" not in path:
        streamed = client.post(
            path,
            content=iter([over_limit_body[:40_000], over_limit_body[40_000:]]),
            headers={"Content-Type": "application/json", "Origin": "http://localhost:5173"},
        )
        assert streamed.status_code == 413
        assert streamed.json()["error"]["code"] == "INVALID_REQUEST"
        assert streamed.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.parametrize("method", ["POST", "PUT"])
def test_knowledge_uploads_keep_pre_auth_check_and_multipart_ceiling(
    main_module,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    from unittest.mock import AsyncMock

    from app.api.dependencies import get_operator_user
    from app.api.v1 import knowledge as knowledge_module
    from app.database.session import get_session
    from app.models.user import User

    application = main_module.create_app(_settings())
    url = f"/api/v1/bots/{uuid4()}/knowledge/documents"
    if method == "PUT":
        url += f"/{uuid4()}"

    # Without auth, > 64 KiB upload reaches get_operator_user and fails with 401 before parsing.
    unauth_client = TestClient(application)
    unauth_response = unauth_client.request(
        method,
        url,
        files={"file": ("large.txt", b"x" * 70_000, "text/plain")},
    )
    assert unauth_response.status_code == 401

    now_iso = "2026-12-18T12:00:00Z"
    sample_doc = {
        "id": uuid4(),
        "bot_id": uuid4(),
        "filename": "large.txt",
        "source_format": "txt",
        "content_sha256": "a" * 64,
        "embedding_model": "fake-embed",
        "chunk_count": 1,
        "document_metadata": {},
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    class FakeKBService:
        def __init__(self, *_args: object) -> None:
            pass

        async def create_document(self, *_args: object, **_kwargs: object):
            return type("Doc", (), sample_doc)()

        async def update_document(self, *_args: object, **_kwargs: object):
            return type("Doc", (), sample_doc)()

    monkeypatch.setattr(knowledge_module, "KnowledgeService", FakeKBService)
    application.dependency_overrides[get_operator_user] = lambda: User(id=uuid4())
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[knowledge_module.get_embedding_provider] = lambda: type(
        "FakeProvider", (), {"embed_texts": AsyncMock(), "aclose": AsyncMock()}
    )()

    auth_client = TestClient(application)
    accepted = auth_client.request(
        method,
        url,
        files={"file": ("large.txt", b"x" * 70_000, "text/plain")},
    )
    assert accepted.status_code == (201 if method == "POST" else 200)


def test_chat_message_body_limit_counts_streamed_chunks(main_module) -> None:
    client = TestClient(main_module.create_app(_settings()))

    def oversized_json_chunks():
        yield b'{"content":"' + b"x" * 40_000
        yield b"x" * 30_000 + b'"}'

    response = client.post(
        f"/api/v1/conversations/{uuid4()}/messages",
        content=oversized_json_chunks(),
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


@pytest.mark.parametrize("origin", ["http://localhost:5173", "https://untrusted.example", None])
def test_unhandled_error_response_has_expected_cors_and_safe_body(main_module, origin) -> None:
    application = main_module.create_app(_settings())

    @application.get("/unexpected-error")
    async def unexpected_error() -> None:
        raise RuntimeError("secret-internal-message")

    client = TestClient(application, raise_server_exceptions=False)
    headers = {"X-Request-ID": "request-500"}
    if origin is not None:
        headers["Origin"] = origin
    response = client.get("/unexpected-error", headers=headers)

    assert response.status_code == 500
    assert response.headers["x-request-id"] == "request-500"
    assert response.json()["error"]["code"] == "SERVER_ERROR"
    if origin == "http://localhost:5173":
        assert response.headers["access-control-allow-origin"] == origin
        assert "X-Request-ID" in response.headers["access-control-expose-headers"]
    else:
        assert "access-control-allow-origin" not in response.headers
    assert "secret-internal-message" not in response.text
    assert "Traceback" not in response.text


def test_app_registers_anonymous_cleanup_handlers(main_module) -> None:
    application = main_module.create_app(_settings())

    assert len(application.router.on_startup) >= 2
    assert len(application.router.on_shutdown) >= 2


def test_create_event_loop_uses_selector_loop_on_windows(
    main_module, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main_module.sys, "platform", "win32")
    loop = main_module.create_event_loop()
    try:
        assert isinstance(loop, asyncio.SelectorEventLoop)
    finally:
        loop.close()


def test_build_uvicorn_args_configures_windows_loop_and_app_dir(tmp_path: Path) -> None:
    backend_dir = str(tmp_path / "backend")
    win_args = build_uvicorn_args(
        ["--host", "127.0.0.1"],
        platform="win32",
        backend_dir=backend_dir,
        cwd=tmp_path,
    )
    assert win_args == [
        "--host",
        "127.0.0.1",
        "--loop",
        "app.main:create_event_loop",
        "--app-dir",
        backend_dir,
    ]

    explicit_loop = build_uvicorn_args(
        ["--loop=asyncio:SelectorEventLoop"],
        platform="win32",
        backend_dir=backend_dir,
        cwd=Path(backend_dir),
    )
    assert explicit_loop == ["--loop=asyncio:SelectorEventLoop"]

    linux_args = build_uvicorn_args(["--host", "0.0.0.0"], platform="linux")
    assert linux_args == ["--host", "0.0.0.0"]

    help_args = build_uvicorn_args(["--help"], platform="win32", backend_dir=backend_dir)
    assert help_args == ["--help"]


def test_create_app_registers_runtime_logging_and_preserves_caplog(
    main_module, caplog: pytest.LogCaptureFixture
) -> None:
    root_logger = logging.getLogger()
    handlers_before = root_logger.handlers.copy()

    application = main_module.create_app(_settings())
    assert any(
        getattr(handler, "func", handler) is main_module.configure_runtime_logging
        for handler in application.router.on_startup
    )

    with caplog.at_level(logging.INFO, logger="chatbot.test.isolation"):
        with TestClient(application):
            logging.getLogger("chatbot.test.isolation").info("isolated test record")

    assert root_logger.handlers == handlers_before
    assert "isolated test record" in caplog.text


def test_create_app_configures_json_redaction_outside_pytest(
    main_module, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers.copy()
    original_level = root_logger.level
    uvicorn_state = {
        name: (logging.getLogger(name).handlers.copy(), logging.getLogger(name).propagate)
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access")
    }

    monkeypatch.setattr(logging_module, "_is_test_logging_active", lambda _logger: False)
    try:
        application = main_module.create_app(_settings())

        @application.get("/api/v1/log-check")
        async def log_check() -> dict[str, bool]:
            logging.getLogger("chatbot.route").info("Authorization: Bearer secret-route-token")
            return {"ok": True}

        with TestClient(application) as client:
            response = client.get("/api/v1/log-check", headers={"X-Request-ID": "req-log-1"})

        assert response.status_code == 200
        records = [
            json.loads(line)
            for line in capsys.readouterr().out.strip().splitlines()
            if line.strip()
        ]
        matching = [item for item in records if item["logger"] == "chatbot.route"]
        assert len(matching) == 1
        assert matching[0]["request_id"] == "req-log-1"
        assert "secret-route-token" not in matching[0]["message"]
        assert "[REDACTED]" in matching[0]["message"]
    finally:
        root_logger.handlers.clear()
        root_logger.handlers.extend(original_handlers)
        root_logger.setLevel(original_level)
        for name, (handlers, propagate) in uvicorn_state.items():
            target = logging.getLogger(name)
            target.handlers.clear()
            target.handlers.extend(handlers)
            target.propagate = propagate


def test_run_server_configures_runtime_logging_before_uvicorn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeUvicornCLI:
        @staticmethod
        def main(*, args, prog_name: str, standalone_mode: bool) -> int:
            events.append(("uvicorn", (args, prog_name, standalone_mode)))
            return 0

    monkeypatch.setattr(
        app_cli,
        "configure_runtime_logging",
        lambda: events.append(("logging", True)) or True,
    )
    monkeypatch.setattr(app_cli, "uvicorn_cli", FakeUvicornCLI)

    assert app_cli.run_server(["--help"]) == 0
    assert events[0][0] == "uvicorn"

    events.clear()
    assert app_cli.run_server(["--host", "127.0.0.1"]) == 0
    assert events[0] == ("logging", True)
    assert events[1][0] == "uvicorn"
