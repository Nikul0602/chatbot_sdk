"""Chat orchestration helpers."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.message import Message
from app.schemas.auth import SessionClaims
from app.services.conversation_service import add_user_message, get_messages


class ChatService:
    """Coordinate the initial user-message persistence and history load."""

    async def persist_user_message_and_load_history(
        self,
        session: AsyncSession,
        claims: SessionClaims,
        conversation_id: UUID,
        content: str,
    ) -> tuple[Message, list[Message]]:
        """Persist an identity-scoped user message, then return full conversation history."""
        user_message = await add_user_message(session, claims, conversation_id, content)
        history = await get_messages(session, claims, conversation_id)
        return user_message, history
