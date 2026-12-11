"""Persistence operations for conversation messages."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.message import Message


class MessageRepository:
    """Read and create messages within a caller-managed transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        conversation_id: UUID,
        role: Literal["user", "assistant", "system"],
        content: str,
        provider_message_id: str | None = None,
        token_count: int = 0,
        created_at: datetime | None = None,
    ) -> Message:
        """Add a message and flush it without committing the transaction."""
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            provider_message_id=provider_message_id,
            token_count=token_count,
        )
        if created_at is not None:
            message.created_at = created_at
        self._session.add(message)
        await self._session.flush()
        return message

    async def list_for_conversation(self, conversation_id: UUID) -> list[Message]:
        """Return messages in stable chronological order for one conversation."""
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        result = await self._session.scalars(statement)
        return list(result.all())

    async def delete_for_conversations(self, conversation_ids: list[UUID]) -> None:
        """Delete messages for selected conversations without committing."""
        if conversation_ids:
            await self._session.execute(
                delete(Message).where(Message.conversation_id.in_(conversation_ids))
            )
