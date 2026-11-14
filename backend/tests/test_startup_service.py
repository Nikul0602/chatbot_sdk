"""Focused tests for idempotent startup initialization."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.sql.dml import Insert

from app.services import startup_service as startup_module

_DEFAULT_BOT_ID = UUID("00000000-0000-0000-0000-000000000002")
_SYSTEM_OWNER_ID = UUID("00000000-0000-0000-0000-000000000001")


class _FakeSession:
    def __init__(self, *, bot_exists: bool = False) -> None:
        self.bot_exists = bot_exists
        self.statements: list[tuple[str, str, dict[str, object]]] = []
        self.commit_count = 0
        self.scalar_count = 0

    async def scalar(self, _statement: object) -> UUID | None:
        self.scalar_count += 1
        return _DEFAULT_BOT_ID if self.bot_exists else None

    async def execute(self, statement: Insert) -> None:
        compiled = statement.compile(dialect=dialect())
        self.statements.append(
            (statement.table.name, str(compiled), dict(compiled.params))
        )
        if statement.table.name == "bots":
            self.bot_exists = True

    async def commit(self) -> None:
        self.commit_count += 1


class _SessionContext:
    def __init__(self, session: _FakeSession) -> None:
        self.session = session

    async def __aenter__(self) -> _FakeSession:
        return self.session

    async def __aexit__(self, *_args: object) -> None:
        return None


def _configure_service(
    monkeypatch: pytest.MonkeyPatch,
    session: _FakeSession,
) -> None:
    context = _SessionContext(session)

    def factory() -> _SessionContext:
        return context

    monkeypatch.setattr(startup_module, "get_session_factory", lambda: factory)
    monkeypatch.setattr(
        startup_module,
        "get_settings",
        lambda: SimpleNamespace(default_bot_system_prompt="Configured system prompt."),
    )
    monkeypatch.setattr(startup_module, "hash_password", lambda _password: "fake-hash")


@pytest.mark.asyncio
async def test_startup_creates_system_owner_and_default_bot_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _FakeSession()
    _configure_service(monkeypatch, session)

    await startup_module.startup_service()
    await startup_module.startup_service()

    assert session.scalar_count == 2
    assert session.commit_count == 1
    assert [table for table, _, _ in session.statements] == ["users", "bots"]

    owner_sql, owner_params = session.statements[0][1:]
    bot_sql, bot_params = session.statements[1][1:]
    assert "ON CONFLICT (id) DO NOTHING" in owner_sql
    assert owner_params["id"] == _SYSTEM_OWNER_ID
    assert owner_params["email"] == "system-bot-owner@chatbot.invalid"
    assert owner_params["is_active"] is False
    assert owner_params["hashed_password"] == "fake-hash"
    assert "ON CONFLICT (id) DO NOTHING" in bot_sql
    assert bot_params["id"] == _DEFAULT_BOT_ID
    assert bot_params["owner_id"] == _SYSTEM_OWNER_ID
    assert bot_params["name"] == "Default Chatbot"
    assert bot_params["system_prompt"] == "Configured system prompt."
    assert bot_params["model"] == "default"


@pytest.mark.asyncio
async def test_startup_does_not_modify_database_when_a_bot_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _FakeSession(bot_exists=True)
    _configure_service(monkeypatch, session)

    await startup_module.startup_service()

    assert session.scalar_count == 1
    assert session.statements == []
    assert session.commit_count == 0
