"""Authentication and anonymous-session lifecycle endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_platform_user, get_session_claims
from app.core.security import PLATFORM_TOKEN_LIFETIME, SESSION_TOKEN_LIFETIME
from app.database.session import get_session
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegisterResponse,
    SessionClaims,
    SessionTokenRequest,
    SessionTokenResponse,
)
from app.services.auth_service import (
    AccountAlreadyExistsError,
    BotAccessError,
    InvalidCredentialsError,
    create_session_token,
    end_anonymous_session,
    login_user,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RegisterResponse:
    """Register a platform user without exposing the stored password hash."""
    try:
        user = await register_user(session, str(payload.email), payload.password)
    except AccountAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with those details already exists.",
        ) from None
    return RegisterResponse(id=user.id, email=user.email, is_active=user.is_active)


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
    user: Annotated[User, Depends(get_current_platform_user)],
) -> SessionTokenResponse:
    """Issue a bot-scoped anonymous SDK token for a trusted host backend."""
    try:
        token = await create_session_token(session, payload.bot_id, user)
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
    claims: Annotated[SessionClaims, Depends(get_session_claims)],
) -> Response:
    """Idempotently end the current anonymous SDK session."""
    await end_anonymous_session(claims)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
