"""Orchestrate identity-scoped chatbot message processing."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import time
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.repositories.message_repository import MessageRepository
from app.integrations.ai_provider import (
    AIProviderError,
    AssistantChatMessage,
    ChatMessage,
    SystemChatMessage,
    UserChatMessage,
)
from app.integrations.embedding_provider import EmbeddingProvider
from app.models.bot import Bot
from app.models.chat_request import ChatRequest
from app.models.message import Message
from app.schemas.auth import SessionClaims
from app.services.auth_service import SessionInactiveError, is_session_active
from app.services.conversation_service import (
    ConversationNotFoundError,
    validate_conversation_access,
)
from app.services.knowledge_service import KnowledgeService
from app.services.llm_service import LLMService
from app.services.rate_limit_service import enforce_session_request_limits

_HISTORY_TURNS = 20
_CONTEXT_CHARACTERS = 32_000
_REPLY_RESERVE = 4_000
_GENERATION_TIMEOUT_SECONDS = 120
_RETRIEVAL_TIMEOUT_SECONDS = 30
_REQUEST_LEASE_SECONDS = 180
logger = logging.getLogger(__name__)


class ChatRequestInProgress(Exception):
    """Another attempt currently owns this message request."""


class ChatRequestConflict(Exception):
    """The request ID is already associated with different message content."""


class ChatService:
    """Coordinate access, retrieval, generation, and atomic message persistence."""

    async def send_message(
        self,
        session: AsyncSession,
        claims: SessionClaims,
        conversation_id: UUID,
        content: str,
        llm_service: LLMService,
        embedding_provider: EmbeddingProvider | None = None,
        *,
        request_id: UUID | None = None,
    ) -> tuple[Message, Message]:
        """Validate access, inspect idempotency before charging quota, and persist messages."""
        if not await is_session_active(claims):
            raise SessionInactiveError

        key = (conversation_id, request_id or uuid4())
        lease_id = uuid4()
        content_hash = sha256(content.encode()).hexdigest()

        async with session.begin():
            await validate_conversation_access(session, claims, conversation_id)
            if request_id is not None:
                existing = await session.get(ChatRequest, key, populate_existing=True)
                if existing is not None:
                    if existing.content_sha256 != content_hash:
                        raise ChatRequestConflict
                    saved = await _completed_pair(session, existing)
                    if saved is not None:
                        return saved
                    if existing.lease_expires_at is not None and existing.lease_expires_at > time():
                        raise ChatRequestInProgress

        await enforce_session_request_limits(claims.bot_id, claims.session_id)

        async with session.begin():
            # Serialize reservations and finalization for a conversation without
            # holding its lock while AI providers are running.
            await validate_conversation_access(session, claims, conversation_id, for_update=True)
            request = await session.get(ChatRequest, key, populate_existing=True)
            if request is None:
                request = ChatRequest(
                    conversation_id=key[0], request_id=key[1], content_sha256=content_hash
                )
                session.add(request)
            else:
                if request.content_sha256 != content_hash:
                    raise ChatRequestConflict
                saved = await _completed_pair(session, request)
                if saved is not None:
                    return saved
                if request.lease_expires_at is not None and request.lease_expires_at > time():
                    raise ChatRequestInProgress
            request.lease_id = lease_id
            request.lease_expires_at = int(time()) + _REQUEST_LEASE_SECONDS

        try:
            assistant_content = await _generate_reply(
                session, claims.bot_id, conversation_id, content, llm_service, embedding_provider
            )
            if not await is_session_active(claims):
                raise SessionInactiveError
            async with session.begin():
                await validate_conversation_access(
                    session, claims, conversation_id, for_update=True
                )
                request = await session.get(ChatRequest, key, populate_existing=True)
                if request is None:
                    raise ChatRequestInProgress
                if request.lease_id != lease_id:
                    saved = await _completed_pair(session, request)
                    if saved is not None:
                        return saved
                    raise ChatRequestInProgress
                repo = MessageRepository(session)
                # PostgreSQL's default timestamp is constant within a transaction.
                # Explicit times keep the user's message ordered before its reply.
                created_at = datetime.now(UTC)
                user_message = await repo.create(
                    conversation_id=conversation_id,
                    role="user",
                    content=content,
                    created_at=created_at,
                )
                assistant_message = await repo.create(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=assistant_content,
                    created_at=created_at + timedelta(microseconds=1),
                )
                request.user_message_id = user_message.id
                request.assistant_message_id = assistant_message.id
                request.lease_id = None
                request.lease_expires_at = None
                return user_message, assistant_message
        except (Exception, asyncio.CancelledError):
            # The message transaction has rolled back. Release only this attempt's
            # lease; if cleanup fails or the process dies, it expires on its own.
            try:
                async with session.begin():
                    await session.execute(
                        update(ChatRequest)
                        .where(
                            ChatRequest.conversation_id == key[0],
                            ChatRequest.request_id == key[1],
                            ChatRequest.lease_id == lease_id,
                        )
                        .values(lease_id=None, lease_expires_at=None)
                    )
            except SQLAlchemyError:
                logger.warning("Could not release a chat request lease")
            raise


async def _completed_pair(
    session: AsyncSession,
    request: ChatRequest,
) -> tuple[Message, Message] | None:
    if request.user_message_id is None or request.assistant_message_id is None:
        return None
    return (
        await session.get_one(Message, request.user_message_id),
        await session.get_one(Message, request.assistant_message_id),
    )


def _demo_reply(content: str) -> str:
    """Respond locally without echoing arbitrary input or calling providers."""
    text = " ".join(content.casefold().split()).strip(" ,!.?👋")
    match text:
        case "hey" | "heyy" | "hey there":
            return "Hey! How's it going?"
        case "hello" | "hello there":
            return "Hello! How can I help you?"
        case "hi" | "hii" | "hiii" | "hi there":
            return "Hi there! Nice to meet you."
        case "how are you" | "how's it going":
            return "I'm doing well, thanks! How are you?"
        case "thanks" | "thank you":
            return "You're welcome!"
        case "bye" | "goodbye":
            return "Bye! Have a great day."
        case _:
            return 'I\'m a demo bot. Try saying "hello" or asking "how are you?"'


async def _generate_reply(
    session: AsyncSession,
    bot_id: UUID,
    conversation_id: UUID,
    content: str,
    llm_service: LLMService,
    embedding_provider: EmbeddingProvider | None,
) -> str:
    settings = get_settings()
    if settings.demo_replies and settings.demo_bot_id == bot_id:
        return _demo_reply(content)

    deadline = asyncio.timeout(_GENERATION_TIMEOUT_SECONDS)
    retrieval_deadline = asyncio.timeout(_RETRIEVAL_TIMEOUT_SECONDS)
    try:
        async with deadline:
            async with session.begin():
                bot = await session.get(Bot, bot_id)
                if bot is None:
                    raise ConversationNotFoundError
                system_prompt = bot.system_prompt
                history = await MessageRepository(session).list_for_conversation(
                    conversation_id, limit=2 * _HISTORY_TURNS
                )
                messages = _to_chat_messages(history)
            async with retrieval_deadline:
                knowledge = await KnowledgeService().retrieve_relevant_context(
                    session, bot_id, content, embedding_provider
                )
            context = knowledge.formatted_context
            prompt = LLMService.format_system_prompt(system_prompt, context)
            available = _CONTEXT_CHARACTERS - _REPLY_RESERVE - len(prompt) - len(content)
            messages = _recent_history(messages, available)
            messages.append(UserChatMessage(role="user", content=content))
            return await llm_service.generate_response(
                messages, system_prompt=system_prompt, retrieved_context=context
            )
    except TimeoutError:
        if deadline.expired() or retrieval_deadline.expired():
            raise AIProviderError("Chat generation timed out.") from None
        raise


def _recent_history(messages: list[ChatMessage], available: int) -> list[ChatMessage]:
    """Keep a contiguous suffix without splitting a stored user/assistant pair."""
    start = len(messages)
    while start > 0:
        index = start - 1
        if (
            messages[index]["role"] == "assistant"
            and index > 0
            and messages[index - 1]["role"] == "user"
        ):
            index -= 1
        available -= sum(len(message["content"]) for message in messages[index:start])
        if available < 0:
            break
        start = index
    return messages[start:]


def _to_chat_messages(history: list[Message]) -> list[ChatMessage]:
    """Convert persisted message rows to the provider-neutral chat contract."""
    messages: list[ChatMessage] = []
    for message in history:
        if message.role == "system":
            system_message: SystemChatMessage = {"role": "system", "content": message.content}
            messages.append(system_message)
        elif message.role == "user":
            user_message: UserChatMessage = {"role": "user", "content": message.content}
            messages.append(user_message)
        else:
            assistant_message: AssistantChatMessage = {
                "role": "assistant",
                "content": message.content,
            }
            messages.append(assistant_message)
    return messages
