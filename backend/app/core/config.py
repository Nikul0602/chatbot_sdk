"""Typed application settings loaded from environment variables and dotenv files."""

from functools import lru_cache
from pathlib import Path

from pydantic import EmailStr, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPOSITORY_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application configuration shared by backend components."""

    model_config = SettingsConfigDict(
        env_file=(
            _REPOSITORY_ROOT / ".env",
            _BACKEND_DIR / ".env",
        ),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = Field(min_length=1)
    redis_url: str = Field(min_length=1)
    operator_email: EmailStr
    operator_bootstrap_password: SecretStr | None = Field(default=None, min_length=8)
    installation_api_key: SecretStr | None = Field(default=None, min_length=32)
    installation_api_key_previous: SecretStr | None = Field(default=None, min_length=32)
    openai_api_key: SecretStr | None = Field(default=None, min_length=1)
    gemini_api_key: SecretStr | None = Field(default=None, min_length=1)
    anthropic_api_key: SecretStr | None = Field(default=None, min_length=1)
    openrouter_api_key: SecretStr | None = Field(default=None, min_length=1)
    openai_model: str | None = Field(default=None, min_length=1)
    gemini_model: str | None = Field(default=None, min_length=1)
    anthropic_model: str | None = Field(default=None, min_length=1)
    openrouter_model: str | None = Field(default=None, min_length=1)
    jwt_secret: SecretStr = Field(min_length=32)
    session_token_secret: SecretStr = Field(min_length=32)
    allowed_origins: list[str]
    rate_limit_session_requests: int = Field(default=25, gt=0)
    rate_limit_session_window_seconds: int = Field(default=60, gt=0)
    installation_daily_request_limit: int = Field(default=15_000, gt=0)
    default_bot_name: str = Field(default="Default Chatbot", min_length=1, max_length=255)
    default_bot_model: str = Field(default="default", min_length=1, max_length=255)
    default_bot_system_prompt: str = Field(default="You are a helpful assistant.", min_length=1)


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance."""

    # Pydantic loads the required fields from environment and dotenv sources.
    return (
        Settings()  # type: ignore[call-arg]
    )
