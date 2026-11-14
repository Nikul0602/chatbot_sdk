"""Create the platform's default bot when the database has no bots."""

from __future__ import annotations

import secrets
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.database.session import get_session_factory
from app.models.bot import Bot
from app.models.user import User

_SYSTEM_OWNER_ID = UUID("00000000-0000-0000-0000-000000000001")
_DEFAULT_BOT_ID = UUID("00000000-0000-0000-0000-000000000002")
_SYSTEM_OWNER_EMAIL = "system-bot-owner@chatbot.invalid"
_DEFAULT_BOT_MODEL = "default"


async def startup_service(settings: Settings | None = None) -> None:
    """Create one default bot on first startup, without replacing existing bots."""

    configured_settings = settings or get_settings()
    async with get_session_factory()() as session:
        existing_bot_id = await session.scalar(select(Bot.id).limit(1))
        if existing_bot_id is not None:
            return

        system_owner = insert(User).values(
            id=_SYSTEM_OWNER_ID,
            email=_SYSTEM_OWNER_EMAIL,
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            is_active=False,
        )
        await session.execute(system_owner.on_conflict_do_nothing(index_elements=[User.id]))

        default_bot = insert(Bot).values(
            id=_DEFAULT_BOT_ID,
            owner_id=_SYSTEM_OWNER_ID,
            name="Default Chatbot",
            system_prompt=configured_settings.default_bot_system_prompt,
            model=_DEFAULT_BOT_MODEL,
        )
        await session.execute(default_bot.on_conflict_do_nothing(index_elements=[Bot.id]))
        await session.commit()

