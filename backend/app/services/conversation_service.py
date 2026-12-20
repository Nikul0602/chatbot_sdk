"""Authorization-aware persistence operations for conversations and messages."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.conversation_repository import ConversationRepository
from app.database.repositories.message_repository import DEFAULT_PAGE_SIZE, MessageRepository
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.auth import SessionClaims


class ConversationNotFoundError(Exception):
    """Raised when a conversation is missing or outside the caller's scope."""


class ConversationScopeError(Exception):
    """Raised when a conversation-scoped token attempts to create a new conversation."""


def _require_authenticated_actor(claims: SessionClaims) -> tuple[UUID | None, str | None]:
    if claims.session_kind != "authenticated":
        raise ValueError("Authenticated session claims require a verified actor.")
    if claims.user_id is not None and claims.external_user_id is None:
        return claims.user_id, None
    if claims.external_user_id is not None and claims.user_id is None:
        return None, claims.external_user_id
    raise ValueError("Authenticated session claims require exactly one verified actor.")


async def _get_owned_conversation(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
    *,
    for_update: bool = False,
) -> Conversation:
    if claims.conversation_id is not None and claims.conversation_id != conversation_id:
        raise ConversationNotFoundError

    repository = ConversationRepository(session)
    if claims.session_kind == "anonymous":
        conversation = await repository.get_for_identity(
            conversation_id,
            claims.bot_id,
            external_session_id=claims.session_id,
            for_update=for_update,
        )
    else:
        user_id, external_user_id = _require_authenticated_actor(claims)
        conversation = await repository.get_for_identity(
            conversation_id,
            claims.bot_id,
            user_id=user_id,
            external_user_id=external_user_id,
            for_update=for_update,
        )
    if conversation is None:
        raise ConversationNotFoundError
    return conversation


async def validate_conversation_access(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
    *,
    for_update: bool = False,
) -> Conversation:
    """Require a conversation to belong to the caller's verified token identity."""
    return await _get_owned_conversation(session, claims, conversation_id, for_update=for_update)


async def create_conversation(
    session: AsyncSession,
    claims: SessionClaims,
    metadata: dict[str, Any] | None = None,
) -> Conversation:
    """Create a conversation using only the bot and actor from verified claims."""
    if claims.conversation_id is not None:
        raise ConversationScopeError

    repository = ConversationRepository(session)
    if claims.session_kind == "anonymous":
        conversation = await repository.create(
            bot_id=claims.bot_id,
            external_session_id=claims.session_id,
            metadata=metadata,
        )
    else:
        user_id, external_user_id = _require_authenticated_actor(claims)
        if user_id is not None:
            conversation = await repository.create(
                bot_id=claims.bot_id,
                user_id=user_id,
                metadata=metadata,
            )
        else:
            conversation = await repository.create(
                bot_id=claims.bot_id,
                external_user_id=external_user_id,
                metadata=metadata,
            )
    await session.commit()
    await session.refresh(conversation)
    return conversation


async def get_messages(
    session: AsyncSession,
    claims: SessionClaims,
    conversation_id: UUID,
    *,
    limit: int = DEFAULT_PAGE_SIZE,
    before: UUID | None = None,
) -> list[Message]:
    """Return history only if bot and verified visitor identity all match."""
    await _get_owned_conversation(session, claims, conversation_id)
    return await MessageRepository(session).list_for_conversation(
        conversation_id, limit=limit, before=before
    )


async def delete_anonymous_session_conversations(
    session: AsyncSession,
    bot_id: UUID,
    session_id: UUID,
    *,
    commit: bool = True,
) -> int:
    """Delete conversations and messages belonging to one anonymous session."""
    conversations = ConversationRepository(session)
    conversation_ids = await conversations.list_ids_for_anonymous_session(
        bot_id,
        session_id,
    )
    if not conversation_ids:
        if commit:
            await session.rollback()
        return 0

    await MessageRepository(session).delete_for_conversations(conversation_ids)
    await conversations.delete_by_ids(conversation_ids)
    if commit:
        await session.commit()
    return len(conversation_ids)


async def delete_anonymous_conversations(
    session: AsyncSession,
    claims: SessionClaims,
) -> int:
    """Delete conversations and messages belonging to an ended anonymous session."""
    if claims.session_kind != "anonymous":
        return 0

    return await delete_anonymous_session_conversations(
        session,
        claims.bot_id,
        claims.session_id,
    )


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
