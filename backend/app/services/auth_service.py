"""Database and Redis operations for platform authentication."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable
from contextlib import suppress
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    SESSION_TOKEN_LIFETIME,
    SessionKind,
    create_platform_jwt,
    verify_password,
)
from app.core.security import (
    create_session_token as encode_session_token,
)
from app.database.repositories.conversation_repository import ConversationRepository
from app.database.session import get_session_factory
from app.models.bot import Bot
from app.models.user import User
from app.schemas.auth import SessionClaims
from app.services.conversation_service import delete_anonymous_session_conversations

logger = logging.getLogger(__name__)

_ANONYMOUS_SESSION_KEY_PREFIX = "chatbot:anonymous-session"
_AUTHENTICATED_SESSION_KEY_PREFIX = "chatbot:authenticated-session"
ANONYMOUS_SESSION_EXPIRIES_KEY = "chatbot:anonymous-session-expiries"
_ACTIVE_SESSION_VALUE = "active"
ANONYMOUS_SESSION_CLEANUP_INTERVAL_SECONDS = 60.0

_REFRESH_SESSION_SCRIPT = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then
    return 0
end
redis.call('SET', KEYS[1], ARGV[1], 'EX', tonumber(ARGV[2]))
if ARGV[3] ~= '' then
    redis.call('ZADD', KEYS[2], tonumber(ARGV[4]), ARGV[3])
end
return 1
"""


class InvalidCredentialsError(Exception):
    """Raised for invalid or inactive platform account credentials."""


class BotAccessError(Exception):
    """Raised when a user does not own the requested bot."""


class ConversationAccessError(Exception):
    """Raised when a requested conversation does not exist or is not owned by the actor."""


class InvalidSessionRequestError(Exception):
    """Raised when session issuance inputs violate actor or resumption rules."""


class SessionInactiveError(Exception):
    """Raised when an SDK session is expired, revoked, or no longer valid."""


class SessionStoreUnavailable(Exception):
    """Raised when Redis cannot verify, issue, renew, or revoke an SDK session."""


def _normalize_email(email: str) -> str:
    return email.strip().casefold()


def anonymous_session_key(bot_id: UUID, session_id: UUID) -> str:
    """Build the Redis key for one bot-scoped anonymous session."""
    return f"{_ANONYMOUS_SESSION_KEY_PREFIX}:{bot_id}:{session_id}"


def authenticated_session_key(bot_id: UUID, session_id: UUID) -> str:
    """Build the Redis key for one bot-scoped authenticated access session."""
    return f"{_AUTHENTICATED_SESSION_KEY_PREFIX}:{bot_id}:{session_id}"


def session_state_key(session_kind: SessionKind, bot_id: UUID, session_id: UUID) -> str:
    """Return the Redis key storing active state for an anonymous or authenticated session."""
    if session_kind == "anonymous":
        return anonymous_session_key(bot_id, session_id)
    return authenticated_session_key(bot_id, session_id)


def _expiry_member(bot_id: UUID, session_id: UUID) -> str:
    return f"{bot_id}:{session_id}"


def _open_redis() -> Redis:
    return cast(
        Redis,
        Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        ),
    )


async def _verify_operator_bot_and_actor(
    session: AsyncSession,
    bot_id: UUID,
    *,
    user_id: UUID | None = None,
    external_user_id: str | None = None,
    conversation_id: UUID | None = None,
) -> None:
    """Verify active operator ownership of the bot and optional conversation access."""
    settings = get_settings()
    operator_email = _normalize_email(str(settings.operator_email))
    criteria = [
        Bot.id == bot_id,
        User.email == operator_email,
        User.is_active.is_(True),
    ]
    if user_id is not None:
        criteria.append(Bot.owner_id == user_id)

    bot = await session.scalar(
        select(Bot)
        .join(User, Bot.owner_id == User.id)
        .where(*criteria)
    )
    if bot is None:
        raise BotAccessError

    if conversation_id is not None:
        conversation = await ConversationRepository(session).get_for_identity(
            conversation_id,
            bot_id,
            user_id=user_id,
            external_user_id=external_user_id,
        )
        if conversation is None:
            raise ConversationAccessError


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
    *,
    user_id: UUID | None = None,
    conversation_id: UUID | None = None,
) -> str:
    """Issue an operator-bot SDK token for an anonymous or verified authenticated visitor."""
    if external_user_id is not None:
        external_user_id = external_user_id.strip()
        if not external_user_id:
            raise InvalidSessionRequestError("External user identity cannot be blank.")
    if user_id is not None and external_user_id is not None:
        raise InvalidSessionRequestError(
            "Cannot combine platform user and external user identities."
        )

    session_kind: SessionKind = (
        "authenticated" if (user_id is not None or external_user_id is not None) else "anonymous"
    )
    if session_kind == "anonymous" and conversation_id is not None:
        raise InvalidSessionRequestError(
            "Anonymous sessions cannot resume an existing conversation."
        )

    await _verify_operator_bot_and_actor(
        session,
        bot_id,
        user_id=user_id,
        external_user_id=external_user_id,
        conversation_id=conversation_id,
    )

    ttl_seconds = int(SESSION_TOKEN_LIFETIME.total_seconds())
    expires_at = datetime.now(UTC).timestamp() + ttl_seconds
    redis = _open_redis()
    try:
        for _ in range(3):
            session_id = uuid4()
            key = session_state_key(session_kind, bot_id, session_id)
            created = await redis.set(
                key,
                _ACTIVE_SESSION_VALUE,
                ex=ttl_seconds,
                nx=True,
            )
            if created:
                if session_kind == "anonymous":
                    try:
                        await redis.zadd(
                            ANONYMOUS_SESSION_EXPIRIES_KEY,
                            {_expiry_member(bot_id, session_id): expires_at},
                        )
                    except RedisError:
                        with suppress(RedisError):
                            await redis.delete(key)
                        raise
                return encode_session_token(
                    bot_id,
                    str(session_id),
                    session_kind,
                    user_id=user_id,
                    external_user_id=external_user_id,
                    conversation_id=conversation_id,
                )
    except RedisError as exc:
        raise SessionStoreUnavailable from exc
    finally:
        await redis.aclose()
    raise RuntimeError("Could not allocate an SDK session.")


async def refresh_session_token(session: AsyncSession, claims: SessionClaims) -> str:
    """Renew an active SDK session with the same bot, actor, and session scope."""
    try:
        await _verify_operator_bot_and_actor(
            session,
            claims.bot_id,
            user_id=claims.user_id,
            external_user_id=claims.external_user_id,
            conversation_id=claims.conversation_id,
        )
    except (BotAccessError, ConversationAccessError):
        raise SessionInactiveError from None

    ttl_seconds = int(SESSION_TOKEN_LIFETIME.total_seconds())
    expires_at = datetime.now(UTC).timestamp() + ttl_seconds
    key = session_state_key(claims.session_kind, claims.bot_id, claims.session_id)
    member = (
        _expiry_member(claims.bot_id, claims.session_id)
        if claims.session_kind == "anonymous"
        else ""
    )

    redis = _open_redis()
    try:
        result = await cast(
            Awaitable[object],
            redis.eval(
                _REFRESH_SESSION_SCRIPT,
                2,
                key,
                ANONYMOUS_SESSION_EXPIRIES_KEY,
                _ACTIVE_SESSION_VALUE,
                str(ttl_seconds),
                member,
                str(expires_at),
            ),
        )
    except RedisError as exc:
        raise SessionStoreUnavailable from exc
    finally:
        await redis.aclose()

    try:
        renewed = int(cast(int | str, result))
    except (TypeError, ValueError) as exc:
        raise SessionStoreUnavailable from exc

    if renewed != 1:
        raise SessionInactiveError

    return encode_session_token(
        claims.bot_id,
        str(claims.session_id),
        claims.session_kind,
        user_id=claims.user_id,
        external_user_id=claims.external_user_id,
        conversation_id=claims.conversation_id,
    )


async def is_session_active(claims: SessionClaims) -> bool:
    """Check whether an SDK token's server-side session remains active."""
    return await _is_key_active(
        session_state_key(claims.session_kind, claims.bot_id, claims.session_id)
    )


async def is_anonymous_session_active(bot_id: UUID, session_id: UUID) -> bool:
    """Check whether an anonymous SDK token's server-side session is active."""
    return await _is_key_active(anonymous_session_key(bot_id, session_id))


async def _is_key_active(key: str) -> bool:
    redis = _open_redis()
    try:
        return bool(await redis.get(key) == _ACTIVE_SESSION_VALUE)
    except RedisError as exc:
        raise SessionStoreUnavailable from exc
    finally:
        await redis.aclose()


async def end_session(claims: SessionClaims) -> None:
    """Revoke one active SDK session in Redis; missing keys remain idempotent."""
    redis = _open_redis()
    try:
        await redis.delete(
            session_state_key(claims.session_kind, claims.bot_id, claims.session_id)
        )
        if claims.session_kind == "anonymous":
            await redis.zrem(
                ANONYMOUS_SESSION_EXPIRIES_KEY,
                _expiry_member(claims.bot_id, claims.session_id),
            )
    except RedisError as exc:
        raise SessionStoreUnavailable from exc
    finally:
        await redis.aclose()


async def cleanup_expired_anonymous_sessions(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    batch_size: int = 100,
) -> int:
    """Delete conversations and messages for abandoned anonymous sessions past expiry."""
    if batch_size <= 0:
        return 0

    current_time = now or datetime.now(UTC)
    now_ts = current_time.timestamp()
    inactivity_cutoff = current_time - SESSION_TOKEN_LIFETIME
    processed_sessions: set[tuple[UUID, UUID]] = set()
    deleted_conversations = 0

    redis = _open_redis()
    try:
        due_members = await redis.zrangebyscore(
            ANONYMOUS_SESSION_EXPIRIES_KEY,
            "-inf",
            now_ts,
            start=0,
            num=batch_size,
        )
        for member in due_members:
            try:
                bot_id_raw, session_id_raw = str(member).split(":", 1)
                bot_id = UUID(bot_id_raw)
                session_id = UUID(session_id_raw)
            except ValueError:
                await redis.zrem(ANONYMOUS_SESSION_EXPIRIES_KEY, member)
                continue

            processed_sessions.add((bot_id, session_id))
            if await redis.get(anonymous_session_key(bot_id, session_id)) == _ACTIVE_SESSION_VALUE:
                continue

            deleted_conversations += await delete_anonymous_session_conversations(
                session, bot_id, session_id
            )
            await redis.zrem(ANONYMOUS_SESSION_EXPIRIES_KEY, member)

        remaining = batch_size - len(due_members)
        if remaining > 0:
            stale_pairs = await ConversationRepository(session).list_stale_anonymous_sessions(
                inactivity_cutoff,
                limit=remaining,
            )
            for bot_id, session_id in stale_pairs:
                if (bot_id, session_id) in processed_sessions:
                    continue
                if (
                    await redis.get(anonymous_session_key(bot_id, session_id))
                    == _ACTIVE_SESSION_VALUE
                ):
                    continue
                deleted_conversations += await delete_anonymous_session_conversations(
                    session, bot_id, session_id
                )
    except RedisError as exc:
        raise SessionStoreUnavailable from exc
    finally:
        await redis.aclose()

    return deleted_conversations


class AnonymousSessionCleanupRunner:
    """Background loop that periodically removes expired anonymous session data."""

    def __init__(
        self, interval_seconds: float = ANONYMOUS_SESSION_CLEANUP_INTERVAL_SECONDS
    ) -> None:
        self._interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None

    async def run_once(self) -> int:
        """Execute one cleanup sweep using a dedicated async database session."""
        async with get_session_factory()() as session:
            return await cleanup_expired_anonymous_sessions(session)

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self._interval_seconds)
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Anonymous session cleanup failed (%s)", type(exc).__name__)

    async def start(self) -> None:
        """Start the periodic cleanup task if not already running."""
        if self._interval_seconds <= 0 or (self._task is not None and not self._task.done()):
            return
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Stop the periodic cleanup task on application shutdown."""
        task = self._task
        self._task = None
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
