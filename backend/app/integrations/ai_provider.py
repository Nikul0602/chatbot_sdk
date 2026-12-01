"""Shared contract and safe helpers for asynchronous AI provider adapters."""

from __future__ import annotations
from typing import Literal, Protocol, TypedDict
from pydantic import SecretStr
from app.core.config import Settings, get_settings


class SystemChatMessage(TypedDict):
    """A system instruction in a provider-neutral chat request."""

    role: Literal["system"]
    content: str


class UserChatMessage(TypedDict):
    """A user message in a provider-neutral chat request."""

    role: Literal["user"]
    content: str


class AssistantChatMessage(TypedDict):
    """An assistant message in a provider-neutral chat request."""

    role: Literal["assistant"]
    content: str


ChatMessage = SystemChatMessage | UserChatMessage | AssistantChatMessage
ConversationMessage = UserChatMessage | AssistantChatMessage


class LLMProvider(Protocol):
    """Normalized asynchronous contract implemented by each provider adapter."""

    async def generate_response(
        self, messages: list[ChatMessage], system_prompt: str | None = None
    ) -> str:
        """Return generated assistant text for the supplied conversation."""

    async def aclose(self) -> None:
        """Release the provider SDK's reusable asynchronous client."""


class AIProviderError(RuntimeError):
    """Provider failure with a message safe to expose to application code."""


class AIProviderConfigurationError(AIProviderError):
    """A provider's deployment configuration is missing or invalid."""


def get_provider_settings(settings: Settings | None) -> Settings:
    """Use injected settings when provided, otherwise load application settings."""

    return settings if settings is not None else get_settings()


def require_provider_config(
    api_key: SecretStr | None,
    model: str | None,
    provider_name: str,
) -> tuple[str, str]:
    """Resolve a provider key and model without placing secrets in error text."""

    if api_key is None or not api_key.get_secret_value().strip():
        raise AIProviderConfigurationError(f"{provider_name} API key is not configured.")
    if model is None or not model.strip() or model.strip().casefold() == "replace-me":
        raise AIProviderConfigurationError(f"{provider_name} model is not configured.")

    return api_key.get_secret_value(), model.strip()


def prepare_chat_request(
    messages: list[ChatMessage], system_prompt: str | None
) -> tuple[str | None, list[ConversationMessage]]:
    """Separate system instructions from the user/assistant conversation history."""

    system_messages = [system_prompt] if system_prompt is not None else []
    conversation: list[ConversationMessage] = []

    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if role not in {"system", "user", "assistant"} or not isinstance(content, str):
            raise ValueError("Messages must contain a supported role and string content.")

        if role == "system":
            system_messages.append(content)
        elif role == "user":
            conversation.append({"role": "user", "content": content})
        else:
            conversation.append({"role": "assistant", "content": content})

    combined_system_prompt = "\n\n".join(system_messages) if system_messages else None
    return combined_system_prompt, conversation
