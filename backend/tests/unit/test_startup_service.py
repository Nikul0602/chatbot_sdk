"""Focused tests for idempotent single-operator startup provisioning."""

from __future__ import annotations

from collections import deque
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import SecretStr
from sqlalchemy.dialects.postgresql import dialect

from app.services import startup_service as startup_module

_DEFAULT_BOT_ID = UUID("00000000-0000-0000-0000-000000000002")
_OPERATOR_ID = UUID("00000000-0000-0000-0000-000000000001")


class _FakeSession:
    def __init__(self, scalar_results: list[object]) -> None:
        self.scalar_results = deque(scalar_results)
        self.statements: list[tuple[str, str, dict[str, object]]] = []
        self.commit_count = 0

    async def scalar(self, _statement: object) -> object:
        return self.scalar_results.popleft()

    async def execute(self, statement: object) -> None:
        compiled = statement.compile(dialect=dialect())  # type: ignore[attr-defined]
        table = statement.table.name  # type: ignore[attr-defined]
        self.statements.append((table, str(compiled), dict(compiled.params)))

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
    *,
    bootstrap_password: str | None = "bootstrap-password",
) -> None:
    context = _SessionContext(session)
    monkeypatch.setattr(startup_module, "get_session_factory", lambda: lambda: context)
    monkeypatch.setattr(
        startup_module,
        "get_settings",
        lambda: SimpleNamespace(
            operator_email=" Operator@Example.com ",
            operator_bootstrap_password=(
                SecretStr(bootstrap_password) if bootstrap_password is not None else None
            ),
            default_bot_name="Support Bot",
            default_bot_model="configured-model",
            default_bot_system_prompt="Configured system prompt.",
        ),
    )

    def fake_hash_password(_password: str) -> str:
        return "fake-hash"

    monkeypatch.setattr(startup_module, "hash_password", fake_hash_password)


@pytest.mark.asyncio
async def test_startup_bootstraps_operator_and_assigns_configured_default_bot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = SimpleNamespace(id=_OPERATOR_ID)
    session = _FakeSession([None, None, operator])
    _configure_service(monkeypatch, session)

    await startup_module.startup_service()

    assert session.commit_count == 1
    assert [table for table, _, _ in session.statements] == [
        "users",
        "users",
        "bots",
        "bots",
    ]
    user_insert = next(
        row for row in session.statements if row[0] == "users" and "INSERT" in row[1]
    )
    assert "ON CONFLICT (id) DO NOTHING" in user_insert[1]
    assert user_insert[2]["id"] == _OPERATOR_ID
    assert user_insert[2]["email"] == "operator@example.com"
    assert user_insert[2]["is_active"] is True
    assert user_insert[2]["hashed_password"] == "fake-hash"

    bot_insert = next(row for row in session.statements if row[0] == "bots")
    assert "ON CONFLICT (id) DO UPDATE" in bot_insert[1]
    assert bot_insert[2]["id"] == _DEFAULT_BOT_ID
    assert bot_insert[2]["owner_id"] == _OPERATOR_ID
    assert bot_insert[2]["name"] == "Support Bot"
    assert bot_insert[2]["system_prompt"] == "Configured system prompt."
    assert bot_insert[2]["model"] == "configured-model"


@pytest.mark.asyncio
async def test_startup_reuses_existing_operator_and_reassigns_default_bot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = SimpleNamespace(id=UUID("00000000-0000-0000-0000-000000000099"))
    session = _FakeSession([operator])
    _configure_service(monkeypatch, session, bootstrap_password=None)

    await startup_module.startup_service()

    assert session.commit_count == 1
    assert all("INSERT INTO users" not in statement for _, statement, _ in session.statements)
    bot_insert = next(row for row in session.statements if row[0] == "bots")
    assert bot_insert[2]["owner_id"] == operator.id
    assert any(
        table == "users" and statement.startswith("UPDATE users")
        for table, statement, _ in session.statements
    )
    assert any(
        table == "bots" and statement.startswith("UPDATE bots")
        for table, statement, _ in session.statements
    )


@pytest.mark.asyncio
async def test_startup_adopts_legacy_system_owner_as_operator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    legacy_owner = SimpleNamespace(id=_OPERATOR_ID, email="system-bot-owner@chatbot.invalid")
    session = _FakeSession([None, legacy_owner])
    _configure_service(monkeypatch, session)

    await startup_module.startup_service()

    assert legacy_owner.email == "operator@example.com"
    assert legacy_owner.hashed_password == "fake-hash"
    assert legacy_owner.is_active is True
    assert all("INSERT INTO users" not in statement for _, statement, _ in session.statements)
    default_bot = next(row for row in session.statements if row[0] == "bots")
    assert default_bot[2]["owner_id"] == _OPERATOR_ID
    assert session.commit_count == 1


@pytest.mark.asyncio
async def test_first_startup_requires_bootstrap_password(monkeypatch: pytest.MonkeyPatch) -> None:
    session = _FakeSession([None, None])
    _configure_service(monkeypatch, session, bootstrap_password=None)

    with pytest.raises(startup_module.OperatorBootstrapError, match="OPERATOR_BOOTSTRAP_PASSWORD"):
        await startup_module.startup_service()

    assert session.statements == []
    assert session.commit_count == 0


@pytest.mark.asyncio
async def test_startup_rejects_bcrypt_oversized_bootstrap_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _FakeSession([None, None])
    _configure_service(monkeypatch, session, bootstrap_password="🔒" * 19)

    with pytest.raises(startup_module.OperatorBootstrapError, match="72-byte"):
        await startup_module.startup_service()

    assert session.statements == []
    assert session.commit_count == 0
