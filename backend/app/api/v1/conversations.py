"""Conversation creation and message-history endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_rate_limited_session_claims
from app.database.session import get_session
from app.schemas.auth import SessionClaims
from app.schemas.conversation import ConversationResponse, CreateConversationRequest
from app.schemas.message import MessageResponse
from app.services.conversation_service import (
    ConversationNotFoundError,
    ConversationScopeError,
    create_conversation,
    get_messages,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse, status_code=201)
async def create_conversation_route(
    payload: CreateConversationRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    claims: Annotated[SessionClaims, Depends(get_rate_limited_session_claims)],
) -> ConversationResponse:
    """Create a conversation using only the verified SDK token scope."""
    try:
        conversation = await create_conversation(session, claims, payload.metadata)
    except ConversationScopeError:
        raise HTTPException(
            status_code=403,
            detail="Session token is scoped to an existing conversation.",
        ) from None
    return ConversationResponse(
        conversation_id=conversation.id,
        bot_id=conversation.bot_id,
        created_at=conversation.created_at,
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
async def get_conversation_messages(
    conversation_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    claims: Annotated[SessionClaims, Depends(get_rate_limited_session_claims)],
) -> list[MessageResponse]:
    """Return history only for this token's bot and verified actor/session."""
    try:
        messages = await get_messages(session, claims, conversation_id)
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    return [MessageResponse.model_validate(message) for message in messages]
