"""Focused checks for JSON logging and request context."""

import json
import logging
import sys

import pytest

from app.core.logging import (
    JsonFormatter,
    configure_logging,
    get_request_id,
    reset_request_id,
    set_request_id,
)


def _record(message: str) -> logging.LogRecord:
    return logging.LogRecord(
        name="chatbot.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )


def test_formatter_emits_json_with_current_request_id() -> None:
    token = set_request_id("request-123")
    try:
        output = JsonFormatter().format(_record("request handled"))
    finally:
        reset_request_id(token)

    payload = json.loads(output)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "chatbot.test"
    assert payload["message"] == "request handled"
    assert payload["request_id"] == "request-123"
    assert payload["timestamp"].endswith("Z")
    assert get_request_id() is None


def test_formatter_redacts_credentials_and_jwt() -> None:
    api_key = "sk-proj-" + "a" * 24
    bearer_token = "opaque-bearer-token-value"
    jwt = "eyJhbGciOiJub25lIn0.eyJzdWIiOiJ0ZXN0In0.fake-signature"
    password = "not-a-real password with spaces"
    message = (
        f"OPENAI_API_KEY={api_key} Authorization: Bearer {bearer_token} "
        f"jwt='{jwt}' password='{password}'"
    )

    output = JsonFormatter().format(_record(message))

    for secret in (api_key, bearer_token, jwt, password):
        assert secret not in output
    assert output.count("[REDACTED]") >= 4


def test_formatter_does_not_serialize_extra_fields() -> None:
    secret = "extra-field-secret"
    record = _record("safe message")
    record.api_key = secret  # type: ignore[attr-defined]

    output = JsonFormatter().format(record)
    payload = json.loads(output)

    assert secret not in output
    assert "api_key" not in payload


def test_configure_logging_emits_json_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers.copy()
    original_level = root_logger.level
    try:
        configure_logging(logging.INFO)
        logging.getLogger("chatbot.test.configure").info("configured")
        payload = json.loads(capsys.readouterr().out)
    finally:
        root_logger.handlers.clear()
        root_logger.handlers.extend(original_handlers)
        root_logger.setLevel(original_level)

    assert payload["message"] == "configured"
    assert payload["logger"] == "chatbot.test.configure"


def test_formatter_redacts_exception_text() -> None:
    secret = "exception-password-value"
    record = _record("operation failed")
    try:
        raise RuntimeError(f"password={secret}")
    except RuntimeError:
        record.exc_info = sys.exc_info()

    output = JsonFormatter().format(record)
    payload = json.loads(output)

    assert secret not in output
    assert "[REDACTED]" in payload["exception"]


@pytest.mark.parametrize("request_id", ["", "contains space", "line\nbreak", "x" * 129])
def test_request_id_rejects_unsafe_values(request_id: str) -> None:
    with pytest.raises(ValueError):
        set_request_id(request_id)
