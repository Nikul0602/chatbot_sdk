"""Database and Redis operations for platform authentication."""

from __future__ import annotations

from uuid import UUID, uuid4

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    SESSION_TOKEN_LIFETIME,
    create_platform_jwt,
    verify_password,
)
from app.core.security import (
    create_session_token as encode_session_token,
)
from app.models.bot import Bot
from app.models.user import User
from app.schemas.auth import SessionClaims

_ANONYMOUS_SESSION_KEY_PREFIX = "chatbot:anonymous-session"
_ACTIVE_SESSION_VALUE = "active"


class InvalidCredentialsError(Exception):
    """Raised for invalid or inactive platform account credentials."""


class BotAccessError(Exception):
    """Raised when a user does not own the requested bot."""


def _normalize_email(email: str) -> str:
    return email.strip().casefold()


def anonymous_session_key(bot_id: UUID, session_id: UUID) -> str:
    """Build the Redis key for one bot-scoped anonymous session."""
    return f"{_ANONYMOUS_SESSION_KEY_PREFIX}:{bot_id}:{session_id}"


async def login_user(session: AsyncSession, email: str, password: str) -> str:
    """Verify an active account and return its platform JWT."""
    settings = get_settings()
    normalized_email = _normalize_email(email)
    user = await session.scalar(select(User).where(User.email == normalized_email))
    if (
        user is None
        or not user.is_active
        or normalized_email != _normalize_email(str(settings.operator_email))
        or not verify_password(password, user.hashed_password)
    ):
        raise InvalidCredentialsError
    return create_platform_jwt(user.id)


async def create_session_token(
    session: AsyncSession,
    bot_id: UUID,
    external_user_id: str | None = None,
) -> str:
    """Issue an operator-bot SDK token for an anonymous or host-authenticated visitor."""
    settings = get_settings()
    operator_email = _normalize_email(str(settings.operator_email))
    bot = await session.scalar(
        select(Bot)
        .join(User, Bot.owner_id == User.id)
        .where(
            Bot.id == bot_id,
            User.email == operator_email,
            User.is_active.is_(True),
        )
    )
    if bot is None:
        raise BotAccessError

    if external_user_id is not None:
        return encode_session_token(
            bot_id,
            str(uuid4()),
            "authenticated",
            external_user_id=external_user_id,
        )

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        for _ in range(3):
            session_id = uuid4()
            created = await redis.set(
                anonymous_session_key(bot_id, session_id),
                _ACTIVE_SESSION_VALUE,
                ex=int(SESSION_TOKEN_LIFETIME.total_seconds()),
                nx=True,
            )
            if created:
                return encode_session_token(bot_id, str(session_id), "anonymous")
    finally:
        await redis.aclose()
    raise RuntimeError("Could not allocate an anonymous session.")


async def is_anonymous_session_active(bot_id: UUID, session_id: UUID) -> bool:
    """Check whether an anonymous SDK token's server-side session is active."""
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        return bool(
            await redis.get(anonymous_session_key(bot_id, session_id)) == _ACTIVE_SESSION_VALUE
        )
    finally:
        await redis.aclose()


async def _revoke_anonymous_session(bot_id: UUID, session_id: UUID) -> None:
    """Revoke one anonymous session; deleting a missing key is idempotent."""
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        await redis.delete(anonymous_session_key(bot_id, session_id))
    finally:
        await redis.aclose()


async def end_anonymous_session(claims: SessionClaims) -> None:
    """Revoke the claims' anonymous session; authenticated sessions need no revocation."""
    if claims.session_kind == "anonymous":
        await _revoke_anonymous_session(claims.bot_id, claims.session_id)
