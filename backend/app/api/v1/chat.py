"""Conversation message endpoint backed by the chat orchestrator."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_session_claims
from app.core.config import get_settings
from app.core.errors import ChatRequestHTTPException, SDKAuthHTTPException
from app.database.session import get_session
from app.integrations.ai_provider import ChatMessage, LLMProvider
from app.integrations.openai_provider import OpenAIProvider
from app.schemas.auth import SessionClaims
from app.schemas.chat import SendMessageRequest, SendMessageResponse
from app.schemas.common import ErrorResponse
from app.schemas.message import MessageResponse
from app.services.auth_service import SessionInactiveError, SessionStoreUnavailable
from app.services.chat_service import ChatRequestConflict, ChatRequestInProgress, ChatService
from app.services.conversation_service import ConversationNotFoundError
from app.services.llm_service import LLMService
from app.services.rate_limit_service import RateLimitExceeded, RateLimitStoreUnavailable

router = APIRouter(prefix="/conversations", tags=["chat"])


class _LazyLLMProvider:
    """Create the selected provider only when a chat reaches generation."""

    def __init__(self, provider_factory: Callable[[], LLMProvider]) -> None:
        self._provider_factory = provider_factory
        self._provider: LLMProvider | None = None

    async def generate_response(
        self, messages: list[ChatMessage], system_prompt: str | None = None
    ) -> str:
        """Initialize the provider on the first generation request."""
        if self._provider is None:
            self._provider = self._provider_factory()
        return await self._provider.generate_response(messages, system_prompt)

    async def aclose(self) -> None:
        """Close an initialized provider without initializing an unused one."""
        if self._provider is not None:
            provider = self._provider
            self._provider = None
            await provider.aclose()


async def get_llm_service() -> AsyncIterator[LLMService]:
    """Yield a lazy provider service and close its client if it was created."""
    provider = _LazyLLMProvider(lambda: OpenAIProvider(get_settings()))
    service = LLMService(provider)
    try:
        yield service
    finally:
        await service.aclose()


@router.post(
    "/{conversation_id}/messages",
    response_model=SendMessageResponse,
    status_code=status.HTTP_200_OK,
    responses={409: {"model": ErrorResponse, "description": "Message request conflict"}},
)
async def send_conversation_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    claims: Annotated[SessionClaims, Depends(get_session_claims)],
    llm_service: Annotated[LLMService, Depends(get_llm_service)],
) -> SendMessageResponse:
    """Send one user message and return the persisted user/assistant pair."""
    try:
        user_message, assistant_message = await ChatService().send_message(
            session,
            claims,
            conversation_id,
            payload.content,
            llm_service,
            request_id=payload.request_id,
        )
    except ChatRequestConflict:
        raise ChatRequestHTTPException("IDEMPOTENCY_CONFLICT") from None
    except ChatRequestInProgress:
        raise ChatRequestHTTPException("MESSAGE_IN_PROGRESS") from None
    except ConversationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from None
    except SessionInactiveError:
        raise SDKAuthHTTPException("SESSION_INACTIVE") from None
    except SessionStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session validation is temporarily unavailable.",
        ) from None
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except RateLimitStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiting is temporarily unavailable.",
        ) from None

    return SendMessageResponse(
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
    )
