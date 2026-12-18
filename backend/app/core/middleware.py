"""ASGI middleware shared by application requests."""

from __future__ import annotations

from uuid import uuid4

from fastapi import Request
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import _error_response
from app.core.logging import reset_request_id, set_request_id

_REQUEST_ID_HEADER = b"x-request-id"
DEFAULT_REQUEST_BODY_LIMIT_BYTES = 64 * 1024
CHAT_MESSAGE_BODY_LIMIT_BYTES = DEFAULT_REQUEST_BODY_LIMIT_BYTES


class RequestBodySizeLimitMiddleware:
    """Bound JSON and non-upload request bodies while preserving KB upload limits."""

    def __init__(
        self,
        app: ASGIApp,
        max_body_bytes: int = DEFAULT_REQUEST_BODY_LIMIT_BYTES,
    ) -> None:
        if max_body_bytes <= 0:
            raise ValueError("The request body limit must be positive.")
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._is_knowledge_upload_request(scope):
            await self.app(scope, receive, send)
            return

        if self._declared_body_is_too_large(scope):
            response = _error_response(
                Request(scope),
                413,
                "INVALID_REQUEST",
                "The request could not be processed.",
            )
            await response(scope, receive, send)
            return

        received_bytes = 0

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_body_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Request body is too large.",
                    )
            return message

        await self.app(scope, receive_with_limit, send)

    @staticmethod
    def _is_knowledge_upload_request(scope: Scope) -> bool:
        """Exempt multipart KB upload endpoints, which check auth before bounded streaming."""
        path_parts = [part for part in scope.get("path", "").split("/") if part]
        method = scope.get("method")
        if len(path_parts) == 6 and method == "POST":
            return path_parts[:3] == ["api", "v1", "bots"] and path_parts[4:] == [
                "knowledge",
                "documents",
            ]
        if len(path_parts) == 7 and method == "PUT":
            return path_parts[:3] == ["api", "v1", "bots"] and path_parts[4:6] == [
                "knowledge",
                "documents",
            ]
        return False

    def _declared_body_is_too_large(self, scope: Scope) -> bool:
        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    if int(value) > self.max_body_bytes:
                        return True
                except ValueError:
                    continue
        return False


ChatRequestBodySizeLimitMiddleware = RequestBodySizeLimitMiddleware


class RequestIDMiddleware:
    """Attach a safe request ID to logs, request state, and response headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._incoming_request_id(scope) or uuid4().hex
        token = set_request_id(request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != _REQUEST_ID_HEADER
                ]
                headers.append((_REQUEST_ID_HEADER, request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            reset_request_id(token)

    @staticmethod
    def _incoming_request_id(scope: Scope) -> str | None:
        for name, value in scope.get("headers", []):
            if name.lower() == _REQUEST_ID_HEADER:
                if not isinstance(value, bytes):
                    return None
                try:
                    candidate = value.decode("ascii")
                    token = set_request_id(candidate)
                except (UnicodeDecodeError, ValueError):
                    return None
                reset_request_id(token)
                return candidate
        return None
