"""Authentication and SDK session lifecycle endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    SessionTokenCaller,
    get_rate_limited_session_claims,
    get_session_claims_for_end,
    get_session_token_caller,
)
from app.core.errors import SDKAuthHTTPException
from app.core.security import PLATFORM_TOKEN_LIFETIME, SESSION_TOKEN_LIFETIME
from app.database.session import get_session
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    SessionClaims,
    SessionTokenRequest,
    SessionTokenResponse,
)
from app.services.auth_service import (
    BotAccessError,
    ConversationAccessError,
    InvalidCredentialsError,
    InvalidSessionRequestError,
    SessionInactiveError,
    SessionStoreUnavailable,
    create_session_token,
    end_session,
    login_user,
    refresh_session_token,
)
from app.services.conversation_service import delete_anonymous_conversations
from app.services.rate_limit_service import (
    RateLimitExceeded,
    RateLimitStoreUnavailable,
    enforce_login_limits,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> LoginResponse:
    """Verify credentials and return a short-lived platform JWT."""
    try:
        await enforce_login_limits(
            request.client.host if request.client else "unknown", payload.email
        )
        access_token = await login_user(session, payload.email, payload.password)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail="Too many requests.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except RateLimitStoreUnavailable:
        raise HTTPException(
            status_code=503, detail="Rate limiting is temporarily unavailable."
        ) from None
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    return LoginResponse(
        access_token=access_token,
        expires_in=int(PLATFORM_TOKEN_LIFETIME.total_seconds()),
    )


@router.post("/session_token", response_model=SessionTokenResponse)
async def issue_session_token(
    payload: SessionTokenRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    caller: Annotated[SessionTokenCaller, Depends(get_session_token_caller)],
) -> SessionTokenResponse:
    """Issue an SDK token to a trusted host backend or authenticated platform user."""
    if caller.platform_user is not None and payload.external_user_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Platform user requests cannot specify an external user identity.",
        )

    try:
        if caller.platform_user is not None:
            token = await create_session_token(
                session,
                payload.bot_id,
                user_id=caller.platform_user.id,
                conversation_id=payload.conversation_id,
            )
        else:
            token = await create_session_token(
                session,
                payload.bot_id,
                payload.external_user_id,
                conversation_id=payload.conversation_id,
            )
    except InvalidSessionRequestError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid session request.",
        ) from None
    except (BotAccessError, ConversationAccessError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested resource was not found.",
        ) from None
    except SessionStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session store is temporarily unavailable.",
        ) from None
    return SessionTokenResponse(
        session_token=token,
        expires_in=int(SESSION_TOKEN_LIFETIME.total_seconds()),
        bot_id=payload.bot_id,
    )


@router.post("/session_token/refresh", response_model=SessionTokenResponse)
async def refresh_session(
    claims: Annotated[SessionClaims, Depends(get_rate_limited_session_claims)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SessionTokenResponse:
    """Renew an active SDK session with the same bot, actor, and session scope."""
    try:
        token, remaining = await refresh_session_token(session, claims)
    except SessionInactiveError:
        raise SDKAuthHTTPException("SESSION_INACTIVE") from None
    except SessionStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session store is temporarily unavailable.",
        ) from None
    return SessionTokenResponse(
        session_token=token,
        expires_in=remaining,
        bot_id=claims.bot_id,
    )


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def end_current_session(
    claims: Annotated[SessionClaims, Depends(get_session_claims_for_end)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Revoke the current SDK session; delete only anonymous conversation data."""
    try:
        await end_session(claims)
    except SessionStoreUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session store is temporarily unavailable.",
        ) from None
    await delete_anonymous_conversations(session, claims)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
