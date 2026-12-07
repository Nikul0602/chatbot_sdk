"""Orchestrate identity-scoped chatbot message processing."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.ai_provider import (
    AssistantChatMessage,
    ChatMessage,
    SystemChatMessage,
    UserChatMessage,
)
from app.integrations.embedding_provider import EmbeddingProvider
from app.models.bot import Bot
from app.models.message import Message
from app.schemas.auth import SessionClaims
from app.services.auth_service import SessionInactiveError, is_session_active
from app.services.conversation_service import (
    ConversationNotFoundError,
    add_assistant_message,
    add_user_message,
    get_messages,
    validate_conversation_access,
)
from app.services.knowledge_service import KnowledgeService
from app.services.llm_service import LLMService
from app.services.rate_limit_service import enforce_session_request_limits


class ChatService:
    """Coordinate access checks, retrieval, generation, and message persistence."""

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

    async def send_message(
        self,
        session: AsyncSession,
        claims: SessionClaims,
        conversation_id: UUID,
        content: str,
        llm_service: LLMService,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> tuple[Message, Message]:
        """Validate access, charge limits, and return persisted user/assistant messages."""
        if not await is_session_active(claims):
            raise SessionInactiveError

        await validate_conversation_access(session, claims, conversation_id)
        await enforce_session_request_limits(claims.bot_id, claims.session_id)

        bot = await session.get(Bot, claims.bot_id)
        if bot is None:
            raise ConversationNotFoundError

        user_message, history = await self.persist_user_message_and_load_history(
            session, claims, conversation_id, content
        )
        knowledge = await KnowledgeService().retrieve_relevant_context(
            session,
            claims.bot_id,
            content,
            embedding_provider,
        )
        assistant_content = await llm_service.generate_response(
            _to_chat_messages(history),
            system_prompt=bot.system_prompt,
            retrieved_context=knowledge.formatted_context,
        )
        assistant_message = await add_assistant_message(
            session,
            claims,
            conversation_id,
            assistant_content,
        )
        return user_message, assistant_message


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
