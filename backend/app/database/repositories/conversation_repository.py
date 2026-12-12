"""Persistence operations for conversations."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.models.message import Message


class ConversationRepository:
    """Read and create conversations within a caller-managed transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        bot_id: UUID,
        user_id: UUID | None = None,
        external_user_id: str | None = None,
        external_session_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Conversation:
        """Add a conversation and flush it without committing the transaction."""
        conversation = Conversation(
            bot_id=bot_id,
            user_id=user_id,
            external_user_id=external_user_id,
            external_session_id=external_session_id,
            conversation_metadata=metadata if metadata is not None else {},
        )
        self._session.add(conversation)
        await self._session.flush()
        return conversation

    async def get_for_identity(
        self,
        conversation_id: UUID,
        bot_id: UUID,
        *,
        user_id: UUID | None = None,
        external_user_id: str | None = None,
        external_session_id: UUID | None = None,
        for_update: bool = False,
    ) -> Conversation | None:
        """Find a conversation scoped to its bot and at least one participant identity.

        If more than one identity is supplied, all supplied identities must match.
        The caller owns transaction handling and active-session validation.
        """
        identity_filters = []
        if user_id is not None:
            identity_filters.append(Conversation.user_id == user_id)
        if external_user_id is not None:
            identity_filters.append(Conversation.external_user_id == external_user_id)
        if external_session_id is not None:
            identity_filters.append(Conversation.external_session_id == external_session_id)
        if not identity_filters:
            raise ValueError("At least one participant identity is required.")

        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.bot_id == bot_id,
            *identity_filters,
        )
        if for_update:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def list_ids_for_anonymous_session(
        self,
        bot_id: UUID,
        external_session_id: UUID,
    ) -> list[UUID]:
        """Lock the session's conversations before deleting them and their messages."""
        statement = (
            select(Conversation.id)
            .where(
                Conversation.bot_id == bot_id,
                Conversation.external_session_id == external_session_id,
            )
            .order_by(Conversation.id)
            .with_for_update()
        )
        result = await self._session.scalars(statement)
        return list(result.all())

    async def delete_by_ids(self, conversation_ids: list[UUID]) -> None:
        """Delete selected conversations without committing the transaction."""
        if conversation_ids:
            await self._session.execute(
                delete(Conversation).where(Conversation.id.in_(conversation_ids))
            )

    async def list_stale_anonymous_sessions(
        self,
        inactive_before: datetime,
        *,
        limit: int = 100,
    ) -> list[tuple[UUID, UUID]]:
        """Return distinct (bot_id, external_session_id) pairs for inactive anonymous chats."""
        if limit <= 0:
            return []

        latest_message_at = (
            select(func.max(Message.created_at))
            .where(Message.conversation_id == Conversation.id)
            .correlate(Conversation)
            .scalar_subquery()
        )
        statement = (
            select(Conversation.bot_id, Conversation.external_session_id)
            .where(
                Conversation.external_session_id.is_not(None),
                Conversation.user_id.is_(None),
                Conversation.external_user_id.is_(None),
                Conversation.updated_at <= inactive_before,
                or_(
                    latest_message_at.is_(None),
                    latest_message_at <= inactive_before,
                ),
            )
            .distinct()
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return [
            (bot_id, external_session_id)
            for bot_id, external_session_id in result.all()
            if external_session_id is not None
        ]
