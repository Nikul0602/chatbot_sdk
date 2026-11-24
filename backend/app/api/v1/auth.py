"""Authentication and anonymous-session lifecycle endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_installation_credential, get_session_claims_for_end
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
    InvalidCredentialsError,
    create_session_token,
    end_anonymous_session,
    login_user,
)
from app.services.conversation_service import delete_anonymous_conversations

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> LoginResponse:
    """Verify credentials and return a short-lived platform JWT."""
    try:
        access_token = await login_user(session, str(payload.email), payload.password)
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
    _credential: Annotated[None, Depends(get_installation_credential)],
) -> SessionTokenResponse:
    """Issue an SDK token to a trusted host backend for an operator-owned bot."""
    try:
        token = await create_session_token(
            session,
            payload.bot_id,
            payload.external_user_id,
        )
    except BotAccessError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested bot was not found.",
        ) from None
    return SessionTokenResponse(
        session_token=token,
        expires_in=int(SESSION_TOKEN_LIFETIME.total_seconds()),
        bot_id=payload.bot_id,
    )


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def end_current_session(
    claims: Annotated[SessionClaims, Depends(get_session_claims_for_end)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """End an anonymous session and remove its conversation data."""
    await end_anonymous_session(claims)
    await delete_anonymous_conversations(session, claims)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
