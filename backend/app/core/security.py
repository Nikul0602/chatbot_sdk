"""Password hashing and signed authentication-token utilities."""

import re
from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID, uuid4

import bcrypt
from jose import JWTError, jwt  # type: ignore[import-untyped]
from jose.exceptions import ExpiredSignatureError  # type: ignore[import-untyped]

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"
PLATFORM_TOKEN_ISSUER = "chatbot-platform"
PLATFORM_TOKEN_AUDIENCE = "chatbot-platform-api"
SESSION_TOKEN_ISSUER = "chatbot-platform"
SESSION_TOKEN_AUDIENCE = "chatbot-sdk"
PLATFORM_TOKEN_LIFETIME = timedelta(hours=1)
SESSION_TOKEN_LIFETIME = timedelta(minutes=15)
SessionKind = Literal["anonymous", "authenticated"]

_SESSION_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _check_bcrypt_password(password: str) -> None:
    """Reject input that bcrypt would otherwise truncate at 72 UTF-8 bytes."""

    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password exceeds bcrypt's 72-byte input limit.")


def hash_password(plain: str) -> str:
    """Hash a password with bcrypt, rejecting input bcrypt cannot represent safely."""

    _check_bcrypt_password(plain)
    password_hash = bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt())
    return password_hash.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a password, returning false for oversized input or malformed hashes."""

    try:
        _check_bcrypt_password(plain)
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (TypeError, UnicodeError, ValueError):
        return False


def _encode_token(payload: dict[str, str | int], secret: str) -> str:
    return cast(str, jwt.encode(payload, secret, algorithm=JWT_ALGORITHM))


def _decode_token(
    token: str,
    *,
    secret: str,
    issuer: str,
    audience: str,
    required_claims: list[str],
) -> dict[str, object]:
    if not isinstance(token, str) or not token:
        raise JWTError("Invalid authentication token.")

    options = {f"require_{claim}": True for claim in required_claims}
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer=issuer,
            audience=audience,
            options=options,
        )
    except ExpiredSignatureError:
        raise ExpiredSignatureError("Authentication token expired.") from None
    except JWTError:
        raise JWTError("Invalid authentication token.") from None

    return cast(dict[str, object], claims)


def _issued_at_and_expiry(lifetime: timedelta) -> tuple[int, int]:
    issued_at = int(datetime.now(UTC).timestamp())
    return issued_at, issued_at + int(lifetime.total_seconds())


def create_platform_jwt(user_id: UUID) -> str:
    """Create a one-hour platform JWT for a registered platform user."""

    issued_at, expires_at = _issued_at_and_expiry(PLATFORM_TOKEN_LIFETIME)
    settings = get_settings()
    return _encode_token(
        {
            "iss": PLATFORM_TOKEN_ISSUER,
            "sub": str(user_id),
            "aud": PLATFORM_TOKEN_AUDIENCE,
            "iat": issued_at,
            "exp": expires_at,
        },
        settings.jwt_secret.get_secret_value(),
    )


def decode_platform_jwt(token: str) -> dict[str, object]:
    """Validate a platform JWT and return its claims."""

    settings = get_settings()
    claims = _decode_token(
        token,
        secret=settings.jwt_secret.get_secret_value(),
        issuer=PLATFORM_TOKEN_ISSUER,
        audience=PLATFORM_TOKEN_AUDIENCE,
        required_claims=["iss", "sub", "aud", "iat", "exp"],
    )
    subject = claims["sub"]
    if not isinstance(subject, str):
        raise JWTError("Invalid authentication token.")
    try:
        UUID(subject)
    except ValueError:
        raise JWTError("Invalid authentication token.") from None
    return claims


def create_session_token(
    bot_id: UUID,
    session_id: str,
    session_kind: SessionKind,
    *,
    user_id: UUID | None = None,
    external_user_id: str | None = None,
    conversation_id: UUID | None = None,
    max_expires_at: int | None = None,
) -> str:
    """Create a 15-minute SDK token scoped to a bot and verified actor/session."""

    if external_user_id is not None:
        external_user_id = external_user_id.strip()
    _validate_session_claims(
        str(bot_id),
        session_id,
        session_kind,
        external_user_id=external_user_id,
        user_id=str(user_id) if user_id is not None else None,
        conversation_id=str(conversation_id) if conversation_id is not None else None,
    )
    issued_at, expires_at = _issued_at_and_expiry(SESSION_TOKEN_LIFETIME)
    if max_expires_at is not None:
        expires_at = min(expires_at, max_expires_at)
    settings = get_settings()
    payload: dict[str, str | int] = {
        "iss": SESSION_TOKEN_ISSUER,
        "aud": SESSION_TOKEN_AUDIENCE,
        "iat": issued_at,
        "exp": expires_at,
        "jti": uuid4().hex,
        "bot_id": str(bot_id),
        "session_id": session_id,
        "session_kind": session_kind,
    }
    if user_id is not None:
        payload["user_id"] = str(user_id)
    if external_user_id is not None:
        payload["external_user_id"] = external_user_id
    if conversation_id is not None:
        payload["conversation_id"] = str(conversation_id)
    return _encode_token(payload, settings.session_token_secret.get_secret_value())


def _require_uuid_claim(value: object) -> None:
    if not isinstance(value, str):
        raise JWTError("Invalid authentication token.")
    try:
        UUID(value)
    except ValueError:
        raise JWTError("Invalid authentication token.") from None


def _validate_session_claims(
    bot_id: object,
    session_id: object,
    session_kind: object,
    external_user_id: object = None,
    user_id: object = None,
    conversation_id: object = None,
) -> None:
    _require_uuid_claim(bot_id)

    if not isinstance(session_id, str) or _SESSION_ID_PATTERN.fullmatch(session_id) is None:
        raise JWTError("Invalid authentication token.")
    if session_kind not in ("anonymous", "authenticated"):
        raise JWTError("Invalid authentication token.")
    if conversation_id is not None:
        _require_uuid_claim(conversation_id)
        if session_kind == "anonymous":
            raise JWTError("Invalid authentication token.")

    if session_kind == "anonymous":
        if external_user_id is not None or user_id is not None:
            raise JWTError("Invalid authentication token.")
        return

    has_user_id = user_id is not None
    has_external_user_id = external_user_id is not None
    if has_user_id == has_external_user_id:
        raise JWTError("Invalid authentication token.")
    if user_id is not None:
        _require_uuid_claim(user_id)
    if external_user_id is not None and (
        not isinstance(external_user_id, str)
        or not external_user_id.strip()
        or len(external_user_id) > 255
    ):
        raise JWTError("Invalid authentication token.")


def decode_session_token(token: str) -> dict[str, object]:
    """Validate an SDK token and its bot, session, and session-kind claims."""

    settings = get_settings()
    claims = _decode_token(
        token,
        secret=settings.session_token_secret.get_secret_value(),
        issuer=SESSION_TOKEN_ISSUER,
        audience=SESSION_TOKEN_AUDIENCE,
        required_claims=[
            "iss",
            "aud",
            "iat",
            "exp",
            "bot_id",
            "session_id",
            "session_kind",
        ],
    )
    _validate_session_claims(
        claims["bot_id"],
        claims["session_id"],
        claims["session_kind"],
        external_user_id=claims.get("external_user_id"),
        user_id=claims.get("user_id"),
        conversation_id=claims.get("conversation_id"),
    )
    return claims
