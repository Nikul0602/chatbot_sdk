"""Authentication dependencies for platform and SDK bearer tokens."""

from __future__ import annotations

import secrets
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_platform_jwt, decode_session_token
from app.database.session import get_session
from app.models.user import User
from app.schemas.auth import SessionClaims
from app.services.auth_service import is_anonymous_session_active
from app.services.rate_limit_service import (
    RateLimitExceeded,
    RateLimitStoreUnavailable,
    enforce_session_request_limits,
)

_platform_bearer = HTTPBearer(auto_error=False)
_sdk_bearer = HTTPBearer(auto_error=False)
_installation_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_installation_credential(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_installation_bearer),
    ],
) -> None:
    """Authenticate a trusted host backend using a rotatable installation key."""
    settings = get_settings()
    current_key = settings.installation_api_key
    if current_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The installation credential is not configured.",
        )
    if credentials is None:
        raise _unauthorized()

    candidate = credentials.credentials.encode("utf-8")
    current_matches = secrets.compare_digest(
        candidate,
        current_key.get_secret_value().encode("utf-8"),
    )
    previous_key = settings.installation_api_key_previous
    previous_matches = (
        secrets.compare_digest(candidate, previous_key.get_secret_value().encode("utf-8"))
        if previous_key is not None
        else False
    )
    if not (current_matches | previous_matches):
        raise _unauthorized()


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
    claims = _decode_sdk_claims(credentials)

    if claims.session_kind == "anonymous":
        if not await is_anonymous_session_active(claims.bot_id, claims.session_id):
            raise _unauthorized()
    return claims


async def get_rate_limited_session_claims(
    claims: Annotated[SessionClaims, Depends(get_session_claims)],
) -> SessionClaims:
    """Validate the SDK session and charge its request against both limits."""

    try:
        await enforce_session_request_limits(claims.bot_id, claims.session_id)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except RateLimitStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiting is temporarily unavailable.",
        ) from None
    return claims


async def get_session_claims_for_end(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_sdk_bearer)],
) -> SessionClaims:
    """Validate a signed SDK token without requiring an active session for idempotent end."""
    return _decode_sdk_claims(credentials)


def _decode_sdk_claims(
    credentials: HTTPAuthorizationCredentials | None,
) -> SessionClaims:
    """Decode SDK claims shared by normal access and the idempotent end endpoint."""
    if credentials is None:
        raise _unauthorized()
    try:
        return SessionClaims.model_validate(decode_session_token(credentials.credentials))
    except (JWTError, ValueError):
        raise _unauthorized() from None
