"""Focused checks for JSON logging and request context."""

import json
import logging
import sys
from uuid import uuid4

import pytest

from app import kb as kb_module
from app.core import logging as logging_module
from app.core.logging import (
    JsonFormatter,
    configure_logging,
    configure_runtime_logging,
    get_request_id,
    redact_sensitive_text,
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


def _snapshot_uvicorn_loggers() -> dict[str, tuple[list[logging.Handler], bool, bool]]:
    return {
        name: (
            logging.getLogger(name).handlers.copy(),
            logging.getLogger(name).propagate,
            logging.getLogger(name).disabled,
        )
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access")
    }


def _restore_loggers(
    root_handlers: list[logging.Handler],
    root_level: int,
    uvicorn_state: dict[str, tuple[list[logging.Handler], bool, bool]],
) -> None:
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.handlers.extend(root_handlers)
    root_logger.setLevel(root_level)
    for name, (handlers, propagate, disabled) in uvicorn_state.items():
        target = logging.getLogger(name)
        target.handlers.clear()
        target.handlers.extend(handlers)
        target.propagate = propagate
        target.disabled = disabled


def test_configure_logging_routes_uvicorn_loggers_through_json_redaction(
    capsys: pytest.CaptureFixture[str],
) -> None:
    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers.copy()
    original_level = root_logger.level
    uvicorn_state = _snapshot_uvicorn_loggers()

    try:
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            server_logger = logging.getLogger(name)
            server_logger.handlers.clear()
            server_logger.addHandler(logging.NullHandler())
            server_logger.propagate = False

        configure_logging(logging.INFO)
        token = set_request_id("req-uvicorn-1")
        try:
            logging.getLogger("uvicorn.access").info(
                '127.0.0.1 - "GET /api/v1/health HTTP/1.1" 200 Authorization: Bearer secret-jwt'
            )
            logging.getLogger("uvicorn.error").error("api_key=sk-proj-1234567890abcdef")
        finally:
            reset_request_id(token)

        lines = [json.loads(line) for line in capsys.readouterr().out.strip().splitlines()]
        assert [item["logger"] for item in lines] == ["uvicorn.access", "uvicorn.error"]
        assert all(item["request_id"] == "req-uvicorn-1" for item in lines)
        assert "secret-jwt" not in lines[0]["message"]
        assert "[REDACTED]" in lines[0]["message"]
        assert "sk-proj-1234567890abcdef" not in lines[1]["message"]
        assert "[REDACTED]" in lines[1]["message"]
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            assert logging.getLogger(name).propagate is True
            assert logging.getLogger(name).handlers == []
    finally:
        _restore_loggers(original_handlers, original_level, uvicorn_state)


def test_configure_logging_supports_stderr_for_cli(capsys: pytest.CaptureFixture[str]) -> None:
    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers.copy()
    original_level = root_logger.level
    uvicorn_state = _snapshot_uvicorn_loggers()

    try:
        configure_logging(logging.INFO, stream=sys.stderr)
        logging.getLogger("chatbot.cli").info("cli password=top-secret")
        captured = capsys.readouterr()
        assert captured.out == ""
        payload = json.loads(captured.err)
        assert payload["message"] == "cli password=[REDACTED]"
    finally:
        _restore_loggers(original_handlers, original_level, uvicorn_state)


def test_configure_runtime_logging_preserves_pytest_and_runs_outside_pytest(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers.copy()
    original_level = root_logger.level
    uvicorn_state = _snapshot_uvicorn_loggers()

    assert configure_runtime_logging() is False
    assert root_logger.handlers == original_handlers

    monkeypatch.setattr(logging_module, "_is_test_logging_active", lambda _logger: False)
    try:
        assert configure_runtime_logging(logging.INFO) is True
        logging.getLogger("chatbot.runtime").info("token=abc123")
        payload = json.loads(capsys.readouterr().out)
        assert payload["message"] == "token=[REDACTED]"
    finally:
        _restore_loggers(original_handlers, original_level, uvicorn_state)


def test_kb_main_configures_stderr_runtime_logging_and_redacts_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[object] = []

    def fake_configure_runtime_logging(level: int = logging.INFO, *, stream=None) -> bool:
        calls.append((level, stream))
        return False

    async def failing_command(_args) -> int:
        raise RuntimeError("OPENAI_API_KEY=sk-proj-" + "z" * 24)

    monkeypatch.setattr(kb_module, "configure_runtime_logging", fake_configure_runtime_logging)
    monkeypatch.setattr(kb_module, "_run_command", failing_command)

    exit_code = kb_module.main(["list", "--bot-id", str(uuid4())])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert calls == [(logging.INFO, sys.stderr)]
    assert "z" * 24 not in captured.err
    assert redact_sensitive_text("OPENAI_API_KEY=sk-proj-" + "z" * 24) in captured.err
