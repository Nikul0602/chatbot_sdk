"""Focused checks for application settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SETTING_ENV_NAMES = (
    "DATABASE_URL",
    "REDIS_URL",
    "OPERATOR_EMAIL",
    "OPERATOR_BOOTSTRAP_PASSWORD",
    "INSTALLATION_API_KEY",
    "INSTALLATION_API_KEY_PREVIOUS",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENAI_MODEL",
    "GEMINI_MODEL",
    "ANTHROPIC_MODEL",
    "OPENROUTER_MODEL",
    "JWT_SECRET",
    "SESSION_TOKEN_SECRET",
    "ALLOWED_ORIGINS",
    "DEMO_REPLIES",
    "DEMO_BOT_ID",
    "DEFAULT_BOT_NAME",
    "DEFAULT_BOT_MODEL",
    "DEFAULT_BOT_SYSTEM_PROMPT",
    "EMBEDDING_PROVIDER",
    "EMBEDDING_MODEL",
    "EMBEDDING_DIMENSIONS",
    "EMBEDDING_BASE_URL",
    "EMBEDDING_API_KEY",
    "KB_MAX_DOCUMENT_BYTES",
    "KB_MAX_DOCUMENT_CHARS",
    "KB_MAX_PDF_PAGES",
    "KB_MAX_DOCUMENTS_PER_BOT",
    "KB_MAX_CHUNKS_PER_BOT",
    "KB_RETRIEVAL_TOP_K",
    "KB_RETRIEVAL_MIN_SIMILARITY",
    "KB_RETRIEVAL_MAX_CONTEXT_CHARS",
)


def _clear_settings_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in SETTING_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def _set_minimum_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "DATABASE_URL": "postgresql+psycopg://postgres:postgres@localhost:5432/chatbot",
        "REDIS_URL": "redis://localhost:6379/0",
        "OPERATOR_EMAIL": "operator@example.com",
        "JWT_SECRET": "j" * 32,
        "SESSION_TOKEN_SECRET": "s" * 32,
        "ALLOWED_ORIGINS": '["https://example.test"]',
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize(
    "env_file",
    [REPOSITORY_ROOT / ".env.example", REPOSITORY_ROOT / "backend" / ".env.example"],
)
def test_settings_load_from_both_examples(env_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_environment(monkeypatch)

    settings = Settings(_env_file=env_file)

    assert settings.database_url.startswith("postgresql+")
    assert settings.redis_url.startswith("redis://")
    assert settings.openai_model == "replace-me"
    assert settings.gemini_model == "replace-me"
    assert settings.anthropic_model == "replace-me"
    assert settings.openrouter_model == "replace-me"
    assert str(settings.operator_email) == "operator@example.com"
    assert settings.installation_api_key is None
    assert settings.demo_replies is False
    assert settings.default_bot_name == "Default Chatbot"
    assert settings.default_bot_model == "default"
    assert settings.default_bot_system_prompt == "You are a helpful assistant."
    assert settings.openai_api_key is None
    assert settings.gemini_api_key is None
    assert settings.anthropic_api_key is None
    assert settings.openrouter_api_key is None
    assert settings.embedding_provider is None
    assert settings.embedding_dimensions == 1024
    assert settings.embedding_api_key is None
    assert settings.kb_max_document_bytes == 5 * 1024 * 1024
    assert settings.kb_max_document_chars == 500_000
    assert settings.kb_max_pdf_pages == 200
    assert settings.kb_max_documents_per_bot == 200
    assert settings.kb_max_chunks_per_bot == 10_000
    assert settings.kb_retrieval_top_k == 5
    assert settings.kb_retrieval_min_similarity == 0.30
    assert settings.kb_retrieval_max_context_chars == 6_000


def test_demo_replies_are_opt_in_and_target_one_bot(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)
    settings = Settings(_env_file=None)
    assert settings.demo_replies is False
    assert str(settings.demo_bot_id) == "00000000-0000-0000-0000-000000000002"

    monkeypatch.setenv("DEMO_REPLIES", "true")
    monkeypatch.setenv("DEMO_BOT_ID", "00000000-0000-0000-0000-000000000003")
    settings = Settings(_env_file=None)
    assert settings.demo_replies is True
    assert str(settings.demo_bot_id) == "00000000-0000-0000-0000-000000000003"


def test_default_bot_system_prompt_can_be_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)
    monkeypatch.setenv("DEFAULT_BOT_SYSTEM_PROMPT", "A configured system prompt.")

    settings = Settings(_env_file=None)

    assert settings.default_bot_system_prompt == "A configured system prompt."


def test_provider_specific_environment_names_and_secret_masking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai-key")
    monkeypatch.setenv("OPENAI_MODEL", "fake-openai-model")
    monkeypatch.setenv("EMBEDDING_API_KEY", "fake-embed-secret")

    settings = Settings(_env_file=None)

    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "fake-openai-key"
    assert settings.openai_model == "fake-openai-model"
    assert settings.gemini_api_key is None
    assert settings.embedding_api_key is not None
    assert settings.embedding_api_key.get_secret_value() == "fake-embed-secret"
    assert "fake-openai-key" not in repr(settings)
    assert "fake-embed-secret" not in repr(settings)


def test_jwt_secrets_require_at_least_32_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="too-short")


def test_get_settings_returns_cached_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)
    get_settings.cache_clear()
    try:
        first = get_settings()
        second = get_settings()
        assert first is second
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "bad_origins",
    [
        ["*"],
        ["https://*.example.test"],
        ["http://*:5173"],
        [""],
        ["   "],
        ["not-a-url"],
        ["ftp://example.test"],
        ["http://localhost:5173/path"],
        ["http://localhost:5173?query=1"],
        ["http://localhost:5173#frag"],
        ["https://user:pass@example.test"],
    ],
)
def test_allowed_origins_rejects_wildcards_and_invalid_origins(
    monkeypatch: pytest.MonkeyPatch,
    bad_origins: list[str],
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins=bad_origins)


def test_allowed_origins_strips_valid_explicit_http_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    settings = Settings(
        _env_file=None,
        allowed_origins=[" http://localhost:5173 ", "https://app.example.test:8443"],
    )

    assert settings.allowed_origins == ["http://localhost:5173", "https://app.example.test:8443"]


def test_allowed_origins_rejects_empty_list(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins=[])


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("jwt_secret", " " * 32),
        ("jwt_secret", " " + "secret-leak-sentinel-" + "x" * 10),
        ("jwt_secret", "secret-leak-sentinel-" + "x" * 11 + "\n"),
        ("jwt_secret", "secret-leak-sentinel-" + "x" * 5 + "\r" + "y" * 6),
        ("session_token_secret", "\t" * 32),
        ("session_token_secret", "secret-leak-sentinel-" + "x" * 11 + " "),
        ("installation_api_key", " " * 32),
        ("installation_api_key", "secret-leak-sentinel-" + "x" * 11 + "\n"),
        ("installation_api_key_previous", " " * 32),
        ("installation_api_key_previous", "secret-leak-sentinel-" + "x" * 11 + "\r"),
        ("operator_bootstrap_password", " " * 8),
        ("operator_bootstrap_password", " secret-leak-sentinel "),
        ("operator_bootstrap_password", "secret-leak-sentinel\n"),
        ("openai_api_key", "   "),
        ("openai_api_key", " secret-leak-sentinel"),
        ("gemini_api_key", "\n\t"),
        ("gemini_api_key", "secret-leak-sentinel\r"),
        ("anthropic_api_key", "   "),
        ("openrouter_api_key", "secret-leak-sentinel\n"),
        ("embedding_api_key", "   "),
    ],
)
def test_secret_fields_reject_whitespace_only_padding_and_newlines(
    monkeypatch: pytest.MonkeyPatch,
    field_name: str,
    bad_value: str,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **{field_name: bad_value})

    assert "secret-leak-sentinel" not in str(exc_info.value)


def test_passphrase_secrets_allow_internal_spaces_when_edge_clean(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    settings = Settings(
        _env_file=None,
        jwt_secret="correct horse battery staple now!",
        installation_api_key="install key with internal spaces!",
        operator_bootstrap_password="correct horse battery",
    )

    assert settings.jwt_secret.get_secret_value() == "correct horse battery staple now!"
    assert settings.installation_api_key is not None
    assert settings.installation_api_key.get_secret_value() == "install key with internal spaces!"
    assert settings.operator_bootstrap_password is not None
    assert settings.operator_bootstrap_password.get_secret_value() == "correct horse battery"


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("database_url", "   "),
        ("database_url", " postgresql+asyncpg://user:pass@localhost:5432/db"),
        ("database_url", "postgresql+asyncpg://user:pass@localhost:5432/db\n"),
        ("redis_url", "\t "),
        ("redis_url", "redis://localhost:6379/0\r"),
        ("embedding_base_url", "   "),
        ("embedding_base_url", " https://embeddings.example.test/v1"),
        ("embedding_base_url", "https://embeddings.example.test/v1\n"),
    ],
)
def test_connection_urls_reject_whitespace_and_newlines(
    monkeypatch: pytest.MonkeyPatch,
    field_name: str,
    bad_value: str,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field_name: bad_value})


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("default_bot_name", "   "),
        ("default_bot_name", "Bot\nName"),
        ("default_bot_model", "\t "),
        ("default_bot_model", "gpt-4o\r"),
        ("default_bot_system_prompt", "  \n\t "),
        ("openai_model", "   "),
        ("openai_model", "gpt-4o\n"),
        ("gemini_model", "\t "),
        ("anthropic_model", "   "),
        ("openrouter_model", "   "),
        ("embedding_model", "   "),
        ("embedding_model", "model\nname"),
    ],
)
def test_text_config_fields_reject_whitespace_only_and_invalid_newlines(
    monkeypatch: pytest.MonkeyPatch,
    field_name: str,
    bad_value: str,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field_name: bad_value})


def test_text_config_fields_trim_outer_whitespace_and_preserve_prompt_newlines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_environment(monkeypatch)
    _set_minimum_environment(monkeypatch)

    settings = Settings(
        _env_file=None,
        default_bot_name="  Support Bot  ",
        default_bot_model="  gpt-4o-mini  ",
        default_bot_system_prompt="  You are helpful.\nBe concise.  ",
        openai_model="  gpt-4o  ",
        gemini_model="  gemini-2.5-flash  ",
        anthropic_model="  claude-3-5-sonnet  ",
        openrouter_model="  openai/gpt-4o  ",
        embedding_model="  text-embedding-3-small  ",
        embedding_base_url="https://embeddings.example.test/v1",
    )

    assert settings.default_bot_name == "Support Bot"
    assert settings.default_bot_model == "gpt-4o-mini"
    assert settings.default_bot_system_prompt == "You are helpful.\nBe concise."
    assert settings.openai_model == "gpt-4o"
    assert settings.gemini_model == "gemini-2.5-flash"
    assert settings.anthropic_model == "claude-3-5-sonnet"
    assert settings.openrouter_model == "openai/gpt-4o"
    assert settings.embedding_model == "text-embedding-3-small"
    assert settings.embedding_base_url == "https://embeddings.example.test/v1"
