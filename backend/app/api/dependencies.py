"""Authentication dependencies for platform and SDK bearer tokens."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_platform_jwt, decode_session_token
from app.database.session import get_session
from app.models.user import User
from app.schemas.auth import SessionClaims
from app.services.auth_service import is_anonymous_session_active

_platform_bearer = HTTPBearer(auto_error=False)
_sdk_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_platform_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_platform_bearer)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    """Decode a platform JWT and load its active user account."""
    if credentials is None:
        raise _unauthorized()
    try:
        claims = decode_platform_jwt(credentials.credentials)
        user_id = UUID(str(claims["sub"]))
    except (JWTError, KeyError, TypeError, ValueError):
        raise _unauthorized() from None

    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


async def get_session_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_sdk_bearer)],
) -> SessionClaims:
    """Decode an SDK token and require its anonymous session to remain active."""
    if credentials is None:
        raise _unauthorized()
    try:
        claims = SessionClaims.model_validate(decode_session_token(credentials.credentials))
    except (JWTError, ValueError):
        raise _unauthorized() from None

    if claims.session_kind == "anonymous":
        if not await is_anonymous_session_active(claims.bot_id, claims.session_id):
            raise _unauthorized()
    return claims
