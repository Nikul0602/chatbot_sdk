"""Application-wide HTTP error responses with a stable public shape."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.integrations.ai_provider import AIProviderError
from app.schemas.common import ChatbotErrorCode, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


class SDKAuthHTTPException(HTTPException):
    """Mark SDK token expiry or an inactive session without exposing token details."""

    def __init__(self, code: Literal["TOKEN_EXPIRED", "SESSION_INACTIVE"]) -> None:
        super().__init__(
            status_code=401,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
        self.code = code


class ChatRequestHTTPException(HTTPException):
    """Expose only the two public chat idempotency conflict responses."""

    def __init__(self, code: Literal["MESSAGE_IN_PROGRESS", "IDEMPOTENCY_CONFLICT"]) -> None:
        self.code = code
        if code == "MESSAGE_IN_PROGRESS":
            detail = "This message is still being processed. Retry with the same request ID."
            headers = {"Retry-After": "1"}
        else:
            detail = "This request ID is already associated with a different message."
            headers = None
        super().__init__(status_code=409, detail=detail, headers=headers)


def _error_response(
    request: Request,
    status_code: int,
    code: ChatbotErrorCode,
    message: str,
    *,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build the public error payload while keeping its schema consistent."""

    payload = ErrorResponse(error=ErrorDetail(code=code, message=message))
    request_id = getattr(request.state, "request_id", None)
    response_headers = dict(headers) if headers else {}
    if request_id is not None:
        response_headers["X-Request-ID"] = request_id
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers=response_headers or None,
    )


def _http_error(request: Request, status_code: int) -> tuple[ChatbotErrorCode, str]:
    """Translate an HTTP status into a stable code and non-sensitive message."""

    if status_code == 401:
        return "UNAUTHORIZED", "Authentication is required."
    if status_code == 403:
        return "FORBIDDEN", "You are not allowed to perform this action."
    if status_code == 404:
        route = request.scope.get("route")
        route_path = getattr(route, "path", "")
        if "/conversations/" in route_path:
            return "CONVERSATION_NOT_FOUND", "The requested conversation was not found."
        return "INVALID_REQUEST", "The requested resource was not found."
    if status_code == 429:
        return "RATE_LIMITED", "Too many requests. Please try again later."
    if status_code >= 500:
        return "SERVER_ERROR", "An unexpected server error occurred."
    return "INVALID_REQUEST", "The request could not be processed."


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a normalized response for FastAPI and Starlette HTTP errors."""

    if not isinstance(exc, StarletteHTTPException):
        return _error_response(request, 500, "SERVER_ERROR", "An unexpected server error occurred.")

    code, message = _http_error(request, exc.status_code)
    if isinstance(exc, SDKAuthHTTPException):
        code = exc.code
    elif isinstance(exc, ChatRequestHTTPException):
        code, message = exc.code, str(exc.detail)
    safe_headers = {
        name: value
        for name, value in (exc.headers or {}).items()
        if name.lower() in {"www-authenticate", "retry-after", "allow"}
    }
    return _error_response(request, exc.status_code, code, message, headers=safe_headers)


async def validation_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
    """Hide submitted values and schema internals in validation failures."""

    return _error_response(request, 422, "INVALID_REQUEST", "The request is invalid.")


async def ai_provider_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
    """Return a stable 502 without exposing provider or SDK error details."""

    return _error_response(
        request,
        502,
        "AI_PROVIDER_ERROR",
        "The AI provider could not generate a response.",
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log only a generic event and return no exception details to the caller."""

    logger.error("Unhandled application exception (%s)", type(exc).__name__)
    return _error_response(request, 500, "SERVER_ERROR", "An unexpected server error occurred.")


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers that normalize expected and unexpected API failures."""

    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(AIProviderError, ai_provider_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
