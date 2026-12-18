"""Typed application settings loaded from environment variables and dotenv files."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import EmailStr, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPOSITORY_ROOT = _BACKEND_DIR.parent
DEFAULT_BOT_ID = UUID("00000000-0000-0000-0000-000000000002")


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
    demo_replies: bool = False
    demo_bot_id: UUID = DEFAULT_BOT_ID
    anonymous_max_lifetime_seconds: int = Field(default=86_400, ge=900)
    login_attempts_per_ip: int = Field(default=10, gt=0)
    login_attempts_per_email: int = Field(default=5, gt=0)
    login_attempts_per_installation: int = Field(default=60, gt=0)
    rate_limit_session_requests: int = Field(default=25, gt=0)
    rate_limit_session_window_seconds: int = Field(default=60, gt=0)
    installation_daily_request_limit: int = Field(default=15_000, gt=0)
    default_bot_name: str = Field(default="Default Chatbot", min_length=1, max_length=255)
    default_bot_model: str = Field(default="default", min_length=1, max_length=255)
    default_bot_system_prompt: str = Field(default="You are a helpful assistant.", min_length=1)

    embedding_provider: Literal["openai", "gemini", "qwen3_local", "openai_compatible"] | None = (
        None
    )
    embedding_model: str | None = Field(default=None, min_length=1)
    embedding_dimensions: int = Field(default=1024, ge=1024, le=1024)
    embedding_base_url: str | None = Field(default=None, min_length=1)
    embedding_api_key: SecretStr | None = Field(default=None, min_length=1)
    kb_max_document_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    kb_max_document_chars: int = Field(default=500_000, gt=0)
    kb_max_pdf_pages: int = Field(default=200, gt=0)
    kb_max_documents_per_bot: int = Field(default=200, gt=0)
    kb_max_chunks_per_bot: int = Field(default=10_000, gt=0)
    kb_retrieval_top_k: int = Field(default=5, gt=0)
    kb_retrieval_min_similarity: float = Field(default=0.30, ge=-1.0, le=1.0)
    kb_retrieval_max_context_chars: int = Field(default=6_000, gt=0)

    @field_validator("allowed_origins")
    @classmethod
    def validate_explicit_cors_origins(cls, origins: list[str]) -> list[str]:
        """Require explicit http(s) origin values and reject wildcard origins."""
        validated: list[str] = []
        for raw_origin in origins:
            origin = raw_origin.strip()
            if not origin or "*" in origin:
                raise ValueError(
                    "ALLOWED_ORIGINS must specify explicit http(s) origins without wildcards."
                )
            parsed = urlsplit(origin)
            if (
                parsed.scheme.lower() not in {"http", "https"}
                or not parsed.netloc
                or parsed.hostname is None
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "Each entry in ALLOWED_ORIGINS must be an explicit origin "
                    "(scheme and host, with optional port)."
                )
            validated.append(origin)
        return validated


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings instance."""

    # Pydantic loads the required fields from environment and dotenv sources.
    return (
        Settings()  # type: ignore[call-arg]
    )
