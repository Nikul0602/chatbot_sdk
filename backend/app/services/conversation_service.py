"""Authorization-aware persistence operations for conversations and messages."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.conversation_repository import ConversationRepository
from app.database.repositories.message_repository import MessageRepository
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.auth import SessionClaims


class ConversationNotFoundError(Exception):
    """Raised when a conversation is missing or outside the caller's scope."""


def _external_user_id(claims: SessionClaims) -> str:
    external_user_id = claims.external_user_id
    if claims.session_kind != "authenticated" or external_user_id is None:
        raise ValueError("Authenticated session claims require an external user identity.")
    return external_user_id


async def _get_owned_conversation(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
) -> Conversation:
    repository = ConversationRepository(session)
    if claims.session_kind == "anonymous":
        conversation = await repository.get_for_identity(
            conversation_id,
            claims.bot_id,
            external_session_id=claims.session_id,
        )
    else:
        conversation = await repository.get_for_identity(
            conversation_id,
            claims.bot_id,
            external_user_id=_external_user_id(claims),
        )
    if conversation is None:
        raise ConversationNotFoundError
    return conversation


async def create_conversation(
    session: AsyncSession,
    claims: SessionClaims,
    metadata: dict[str, Any] | None = None,
) -> Conversation:
    """Create a conversation using only the bot and actor from verified claims."""
    repository = ConversationRepository(session)
    if claims.session_kind == "anonymous":
        conversation = await repository.create(
            bot_id=claims.bot_id,
            external_session_id=claims.session_id,
            metadata=metadata,
        )
    else:
        conversation = await repository.create(
            bot_id=claims.bot_id,
            external_user_id=_external_user_id(claims),
            metadata=metadata,
        )
    await session.commit()
    await session.refresh(conversation)
    return conversation


async def get_messages(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
) -> list[Message]:
    """Return history only if bot and verified visitor identity all match."""
    await _get_owned_conversation(session, claims, conversation_id)
    return await MessageRepository(session).list_for_conversation(conversation_id)


async def delete_anonymous_conversations(
    session: AsyncSession,
    claims: SessionClaims,
) -> int:
    """Delete conversations and messages belonging to an ended anonymous session."""
    if claims.session_kind != "anonymous":
        return 0

    conversations = ConversationRepository(session)
    conversation_ids = await conversations.list_ids_for_anonymous_session(
        claims.bot_id,
        claims.session_id,
    )
    if not conversation_ids:
        return 0

    await MessageRepository(session).delete_for_conversations(conversation_ids)
    await conversations.delete_by_ids(conversation_ids)
    await session.commit()
    return len(conversation_ids)


async def _add_message(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
    *,
    role: Literal["user", "assistant"],
    content: str,
) -> Message:
    await _get_owned_conversation(session, claims, conversation_id)
    message = await MessageRepository(session).create(
        conversation_id=conversation_id,
        role=role,
        content=content,
    )
    await session.commit()
    await session.refresh(message)
    return message


async def add_user_message(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
    content: str,
) -> Message:
    """Persist a user message after verifying access to its conversation."""
    return await _add_message(
        session,
        claims,
        conversation_id,
        role="user",
        content=content,
    )


async def add_assistant_message(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
    content: str,
    *,
    provider_message_id: str | None = None,
    token_count: int = 0,
) -> Message:
    """Persist an assistant message after verifying conversation ownership."""
    await _get_owned_conversation(session, claims, conversation_id)
    message = await MessageRepository(session).create(
        conversation_id=conversation_id,
        role="assistant",
        content=content,
        provider_message_id=provider_message_id,
        token_count=token_count,
    )
    await session.commit()
    await session.refresh(message)
    return message
