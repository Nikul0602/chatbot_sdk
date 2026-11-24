"""Focused tests for normalized and sanitized API error responses."""

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from pytest import LogCaptureFixture

from app.core.errors import register_exception_handlers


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


def test_unhandled_errors_hide_traceback_and_exception_message(
    caplog: LogCaptureFixture,
) -> None:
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
