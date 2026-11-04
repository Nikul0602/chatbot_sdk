"""JSON logging setup with request ID context and credential redaction."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar, Token
from datetime import UTC, datetime

_REQUEST_ID: ContextVar[str | None] = ContextVar("request_id", default=None)
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

_SENSITIVE_ASSIGNMENT_PATTERN = re.compile(
    r"(?ix)"
    r"(?P<prefix>['\"]?[\w.-]*(?:api[\s_-]?key|password|passwd|secret|token|credential|authorization|jwt)"
    r"['\"]?\s*[:=]\s*)"
    r"(?:"
    r"(?P<quote>['\"])(?P<quoted>.*?)(?P=quote)"
    r"|(?P<unquoted>[^\s,;&]+)"
    r")"
)
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_PROVIDER_KEY_PATTERN = re.compile(
    r"\b(?:sk-(?:or-v1-)?[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,})\b"
)
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")


def set_request_id(request_id: str) -> Token[str | None]:
    """Set the request ID for the current async context and return its reset token."""

    if not _REQUEST_ID_PATTERN.fullmatch(request_id):
        raise ValueError("Request ID must contain 1 to 128 safe ASCII characters.")
    return _REQUEST_ID.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the request ID context after a request has finished."""

    _REQUEST_ID.reset(token)


def get_request_id() -> str | None:
    """Return the request ID for the current async context, if one is set."""

    return _REQUEST_ID.get()


def _redact_sensitive_text(value: str) -> str:
    """Redact common credential formats and labeled secret values from text."""

    value = _BEARER_PATTERN.sub("Bearer [REDACTED]", value)
    value = _SENSITIVE_ASSIGNMENT_PATTERN.sub(
        lambda match: (
            f"{match.group('prefix')}{match.group('quote')}[REDACTED]{match.group('quote')}"
            if match.group("quote")
            else f"{match.group('prefix')}[REDACTED]"
        ),
        value,
    )
    value = _PROVIDER_KEY_PATTERN.sub("[REDACTED]", value)
    return _JWT_PATTERN.sub("[REDACTED]", value)


class JsonFormatter(logging.Formatter):
    """Format each log record as one JSON object with only approved fields."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, tz=UTC)
        payload: dict[str, str | None] = {
            "timestamp": timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact_sensitive_text(record.getMessage()),
            "request_id": get_request_id(),
        }
        if record.exc_info:
            payload["exception"] = _redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(level: int = logging.INFO) -> None:
    """Configure the root logger to emit redacted JSON records to stdout."""

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)
