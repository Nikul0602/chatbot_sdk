"""Focused tests for normalized and sanitized API error responses."""

import re
from pathlib import Path
from typing import get_args
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from pytest import LogCaptureFixture as LC

from app.api.dependencies import get_session_claims
from app.api.router import router as api_router
from app.core.config import Settings
from app.core.errors import (
    ChatRequestHTTPException,
    SDKAuthHTTPException,
    register_exception_handlers,
)
from app.core.middleware import RequestIDMiddleware
from app.database.session import get_session
from app.integrations.ai_provider import AIProviderError
from app.main import create_app
from app.schemas.auth import SessionClaims
from app.schemas.common import ChatbotErrorCode, ErrorResponse


class _Payload(BaseModel):
    value: int


def _create_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/http-error")
    async def raise_http_error() -> None:
        raise HTTPException(status_code=401, detail="secret-token-value")

    @app.post("/validation-error")
    async def raise_validation_error(payload: _Payload) -> dict[str, int]:
        return {"value": payload.value}

    @app.get("/unhandled-error")
    async def raise_unhandled_error() -> None:
        raise RuntimeError("password=private-error-value")

    return app


def test_http_errors_use_error_response_and_hide_exception_detail() -> None:
    response = TestClient(_create_app()).get("/http-error")

    assert response.status_code == 401
    assert response.json() == {
        "error": {"code": "UNAUTHORIZED", "message": "Authentication is required."}
    }
    assert "secret-token-value" not in response.text


def test_validation_errors_use_error_response_without_input_values() -> None:
    response = TestClient(_create_app()).post(
        "/validation-error", json={"value": "private-input-value"}
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "INVALID_REQUEST", "message": "The request is invalid."}
    }
    assert "private-input-value" not in response.text


def test_unhandled_errors_hide_traceback_and_exception_message(caplog: LC) -> None:
    client = TestClient(_create_app(), raise_server_exceptions=False)

    response = client.get("/unhandled-error")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "SERVER_ERROR",
            "message": "An unexpected server error occurred.",
        }
    }
    assert "private-error-value" not in response.text
    assert "Traceback" not in response.text
    assert "private-error-value" not in caplog.text


def test_http_not_found_and_rate_limit_have_matching_codes() -> None:
    app = _create_app()

    @app.get("/rate-limit")
    async def rate_limit() -> None:
        raise HTTPException(status_code=429)

    client = TestClient(app)

    not_found = client.get("/missing")
    rate_limited = client.get("/rate-limit")

    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "INVALID_REQUEST"
    assert rate_limited.status_code == 429
    assert rate_limited.json()["error"]["code"] == "RATE_LIMITED"


def _openapi_test_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://postgres:postgres@localhost:5432/chatbot",
        redis_url="redis://localhost:6379/0",
        operator_email="operator@example.com",
        jwt_secret="j" * 32,
        session_token_secret="s" * 32,
        allowed_origins=["http://localhost:5173"],
    )


def test_openapi_advertises_error_response_for_all_422_routes() -> None:
    application = create_app(_openapi_test_settings())
    spec = application.openapi()
    schemas = spec["components"]["schemas"]

    assert "ErrorResponse" in schemas
    assert "ErrorDetail" in schemas
    assert "HTTPValidationError" not in schemas
    assert "ValidationError" not in schemas
    assert "HTTPValidationError" not in str(spec)

    expected_422_paths = {
        "/api/v1/auth/login",
        "/api/v1/auth/session_token",
        "/api/v1/conversations",
        "/api/v1/conversations/{conversation_id}/messages",
        "/api/v1/bots/{bot_id}/knowledge/documents",
        "/api/v1/bots/{bot_id}/knowledge/documents/{document_id}",
        "/api/v1/bots/{bot_id}/knowledge/reindex",
    }
    observed_422_paths: set[str] = set()
    for path, path_item in spec["paths"].items():
        for operation in path_item.values():
            if not isinstance(operation, dict):
                continue
            response_422 = operation.get("responses", {}).get("422")
            if response_422 is not None:
                observed_422_paths.add(path)
                assert response_422["content"]["application/json"]["schema"] == {
                    "$ref": "#/components/schemas/ErrorResponse"
                }

    assert expected_422_paths <= observed_422_paths
    assert application.openapi() is spec

    client = TestClient(application)
    openapi_response = client.get("/openapi.json")
    assert openapi_response.status_code == 200
    assert "HTTPValidationError" not in openapi_response.text


def test_runtime_validation_auth_conflict_and_provider_errors_match_openapi_contract() -> None:
    application = FastAPI()
    application.add_middleware(RequestIDMiddleware)
    application.include_router(api_router)
    application.dependency_overrides[get_session] = lambda: object()
    register_exception_handlers(application)

    @application.get("/test-token-expired")
    async def token_expired() -> None:
        raise SDKAuthHTTPException("TOKEN_EXPIRED")

    @application.get("/test-session-inactive")
    async def session_inactive() -> None:
        raise SDKAuthHTTPException("SESSION_INACTIVE")

    @application.get("/test-conflict")
    async def conflict() -> None:
        raise ChatRequestHTTPException("MESSAGE_IN_PROGRESS")

    @application.get("/test-provider-error")
    async def provider_error() -> None:
        raise AIProviderError("upstream secret failure")

    client = TestClient(application)

    login_invalid = client.post(
        "/api/v1/auth/login",
        headers={"X-Request-ID": "req-login-422"},
        json={"email": "not-an-email", "password": ""},
    )
    assert login_invalid.status_code == 422
    assert login_invalid.headers["x-request-id"] == "req-login-422"
    login_error = ErrorResponse.model_validate(login_invalid.json())
    assert login_error.error.code == "INVALID_REQUEST"
    assert "not-an-email" not in login_invalid.text

    unauth_chat = client.post(
        f"/api/v1/conversations/{uuid4()}/messages",
        json={"content": "hello"},
    )
    assert unauth_chat.status_code == 401
    assert unauth_chat.headers.get("www-authenticate") == "Bearer"
    assert unauth_chat.headers.get("x-request-id")
    assert ErrorResponse.model_validate(unauth_chat.json()).error.code == "UNAUTHORIZED"

    application.dependency_overrides[get_session_claims] = lambda: SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="anonymous",
    )
    chat_invalid = client.post(
        f"/api/v1/conversations/{uuid4()}/messages",
        json={"content": "   "},
    )
    assert chat_invalid.status_code == 422
    assert chat_invalid.headers.get("x-request-id")
    assert ErrorResponse.model_validate(chat_invalid.json()).error.code == "INVALID_REQUEST"

    expired = client.get("/test-token-expired")
    assert expired.status_code == 401
    assert expired.headers.get("www-authenticate") == "Bearer"
    assert ErrorResponse.model_validate(expired.json()).error.code == "TOKEN_EXPIRED"

    inactive = client.get("/test-session-inactive")
    assert inactive.status_code == 401
    assert ErrorResponse.model_validate(inactive.json()).error.code == "SESSION_INACTIVE"

    in_progress = client.get("/test-conflict")
    assert in_progress.status_code == 409
    assert in_progress.headers.get("retry-after") == "1"
    assert ErrorResponse.model_validate(in_progress.json()).error.code == "MESSAGE_IN_PROGRESS"

    upstream = client.get("/test-provider-error")
    assert upstream.status_code == 502
    assert ErrorResponse.model_validate(upstream.json()).error.code == "AI_PROVIDER_ERROR"
    assert "upstream secret failure" not in upstream.text


def test_backend_and_sdk_error_codes_stay_aligned() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    types_source = (repo_root / "sdk" / "src" / "types.ts").read_text(encoding="utf-8")
    transport_source = (repo_root / "sdk" / "src" / "transport.ts").read_text(encoding="utf-8")

    types_match = re.search(
        r"export type ChatbotErrorCode =\s*(.*?);",
        types_source,
        re.DOTALL,
    )
    assert types_match is not None
    sdk_type_codes = set(re.findall(r'"([A-Z0-9_]+)"', types_match.group(1)))

    set_match = re.search(
        r"const CHATBOT_ERROR_CODES = new Set<ChatbotErrorCode>\(\[(.*?)\]\);",
        transport_source,
        re.DOTALL,
    )
    assert set_match is not None
    sdk_runtime_codes = set(re.findall(r'"([A-Z0-9_]+)"', set_match.group(1)))

    backend_codes = set(get_args(ChatbotErrorCode))
    assert backend_codes == sdk_type_codes == sdk_runtime_codes
