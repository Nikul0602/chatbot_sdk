"""Shared fixtures for tests that import the configured application."""

import os
from collections.abc import Iterator
from importlib import import_module
from types import ModuleType

import pytest

from app.core.config import Settings, get_settings


@pytest.fixture
def main_module(monkeypatch: pytest.MonkeyPatch) -> Iterator[ModuleType]:
    # app.main constructs the ASGI app during import. Supply isolated test settings first.
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in list(os.environ):
        if name.lower() in Settings.model_fields:
            monkeypatch.delenv(name)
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

    async def no_op_startup_service(_settings=None) -> None:
        return None

    get_settings.cache_clear()
    try:
        module = import_module("app.main")
        get_settings.cache_clear()
        monkeypatch.setattr(module, "startup_service", no_op_startup_service)
        yield module
    finally:
        get_settings.cache_clear()
