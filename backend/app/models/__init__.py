"""SQLAlchemy model package and metadata registration."""

from app.models.bot import Bot
from app.models.chat_request import ChatRequest
from app.models.conversation import Conversation
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.message import Message
from app.models.user import User

__all__ = [
    "Bot", "ChatRequest", "Conversation", "KnowledgeChunk", "KnowledgeDocument", "Message", "User"
]
