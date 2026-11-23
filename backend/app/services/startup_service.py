"""Provision the installation operator and default bot at startup."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.database.session import get_session_factory
from app.models.bot import Bot
from app.models.user import User

_OPERATOR_ID = UUID("00000000-0000-0000-0000-000000000001")
_DEFAULT_BOT_ID = UUID("00000000-0000-0000-0000-000000000002")
_SYSTEM_OWNER_EMAIL = "system-bot-owner@chatbot.invalid"


class OperatorBootstrapError(RuntimeError):
    """Raised when first-startup operator credentials are not configured."""


def _normalize_email(email: str) -> str:
    return email.strip().casefold()


async def startup_service(settings: Settings | None = None) -> None:
    """Ensure one active operator owns every bot and the configured default bot."""

    configured_settings = settings or get_settings()
    operator_email = _normalize_email(str(configured_settings.operator_email))
    async with get_session_factory()() as session:
        operator = await session.scalar(select(User).where(User.email == operator_email))
        if operator is None:
            bootstrap_password = configured_settings.operator_bootstrap_password
            if bootstrap_password is None:
                raise OperatorBootstrapError(
                    "Configure OPERATOR_BOOTSTRAP_PASSWORD for the first operator startup."
                )
            password = bootstrap_password.get_secret_value()
            if len(password.encode("utf-8")) > 72:
                raise OperatorBootstrapError(
                    "OPERATOR_BOOTSTRAP_PASSWORD exceeds bcrypt's 72-byte limit."
                )

            system_owner = await session.scalar(select(User).where(User.id == _OPERATOR_ID))
            hashed_password = hash_password(password)
            if system_owner is not None:
                system_owner.email = operator_email
                system_owner.hashed_password = hashed_password
                system_owner.is_active = True
                operator = system_owner
            else:
                operator_insert = insert(User).values(
                    id=_OPERATOR_ID,
                    email=operator_email,
                    hashed_password=hashed_password,
                    is_active=True,
                )
                await session.execute(
                    operator_insert.on_conflict_do_nothing(index_elements=[User.id])
                )
                operator = await session.scalar(
                    select(User).where(User.email == operator_email)
                )
                if operator is None:
                    raise OperatorBootstrapError("Could not provision the installation operator.")

        operator.is_active = True
        await session.execute(
            update(User)
            .where(User.id != operator.id)
            .values(is_active=False)
        )

        default_bot = insert(Bot).values(
            id=_DEFAULT_BOT_ID,
            owner_id=operator.id,
            name=configured_settings.default_bot_name,
            system_prompt=configured_settings.default_bot_system_prompt,
            model=configured_settings.default_bot_model,
        )
        await session.execute(
            default_bot.on_conflict_do_update(
                index_elements=[Bot.id],
                set_={
                    "owner_id": operator.id,
                    "name": configured_settings.default_bot_name,
                    "system_prompt": configured_settings.default_bot_system_prompt,
                    "model": configured_settings.default_bot_model,
                },
            )
        )
        await session.execute(
            update(Bot).where(Bot.id != _DEFAULT_BOT_ID).values(owner_id=operator.id)
        )
        await session.commit()
