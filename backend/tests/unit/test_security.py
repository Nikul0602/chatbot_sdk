"""Focused checks for password hashing and authentication tokens."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from jose import JWTError, jwt  # type: ignore[import-untyped]
from jose.exceptions import ExpiredSignatureError  # type: ignore[import-untyped]
from pydantic import SecretStr

from app.core import security

PLATFORM_SECRET = "platform-test-secret-" + "p" * 32
SESSION_SECRET = "session-test-secret-" + "s" * 32


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(
            jwt_secret=SecretStr(PLATFORM_SECRET),
            session_token_secret=SecretStr(SESSION_SECRET),
        ),
    )


def _token(
    payload: dict[str, object],
    *,
    secret: str = SESSION_SECRET,
    algorithm: str = security.JWT_ALGORITHM,
) -> str:
    return str(jwt.encode(payload, secret, algorithm=algorithm))


def _valid_platform_claims() -> dict[str, object]:
    issued_at = int(datetime.now(UTC).timestamp())
    return {
        "iss": security.PLATFORM_TOKEN_ISSUER,
        "sub": str(uuid4()),
        "aud": security.PLATFORM_TOKEN_AUDIENCE,
        "iat": issued_at,
        "exp": issued_at + 3600,
    }


def _valid_session_claims() -> dict[str, object]:
    issued_at = int(datetime.now(UTC).timestamp())
    return {
        "iss": security.SESSION_TOKEN_ISSUER,
        "aud": security.SESSION_TOKEN_AUDIENCE,
        "iat": issued_at,
        "exp": issued_at + 900,
        "bot_id": str(uuid4()),
        "session_id": "opaque-session_123",
        "session_kind": "anonymous",
    }


def test_password_hashing_and_verification() -> None:
    password = "correct horse battery staple"

    hashed = security.hash_password(password)

    assert hashed.startswith("$2")
    assert hashed != password
    assert security.verify_password(password, hashed)
    assert not security.verify_password("incorrect password", hashed)
    assert security.hash_password(password) != hashed


@pytest.mark.parametrize("hashed", ["", "not-a-hash", "$2b$invalid"])
def test_password_verification_rejects_malformed_hashes(hashed: str) -> None:
    assert not security.verify_password("some password", hashed)


def test_bcrypt_passwords_over_72_utf8_bytes_are_rejected() -> None:
    password = "🔒" * 19

    with pytest.raises(ValueError, match="72-byte"):
        security.hash_password(password)
    assert not security.verify_password(password, "not-a-hash")


def test_platform_token_contains_expected_claims_and_one_hour_lifetime() -> None:
    user_id = uuid4()

    claims = security.decode_platform_jwt(security.create_platform_jwt(user_id))

    assert claims["iss"] == security.PLATFORM_TOKEN_ISSUER
    assert claims["sub"] == str(user_id)
    assert claims["aud"] == security.PLATFORM_TOKEN_AUDIENCE
    assert claims["exp"] - claims["iat"] == 3600  # type: ignore[operator]


@pytest.mark.parametrize("claim", ["iss", "sub", "aud", "iat", "exp"])
def test_platform_decoder_requires_standard_claims(claim: str) -> None:
    claims = _valid_platform_claims()
    claims.pop(claim)

    with pytest.raises(JWTError):
        security.decode_platform_jwt(_token(claims, secret=PLATFORM_SECRET))


@pytest.mark.parametrize(
    ("claim", "value"),
    [("iss", "wrong-issuer"), ("aud", "wrong-audience"), ("sub", "not-a-uuid")],
)
def test_platform_decoder_rejects_invalid_claims(claim: str, value: str) -> None:
    claims = _valid_platform_claims()
    claims[claim] = value

    with pytest.raises(JWTError):
        security.decode_platform_jwt(_token(claims, secret=PLATFORM_SECRET))


def test_platform_decoder_rejects_expired_malformed_and_wrong_secret_tokens() -> None:
    claims = _valid_platform_claims()
    claims["exp"] = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())

    with pytest.raises(JWTError):
        security.decode_platform_jwt(_token(claims, secret=PLATFORM_SECRET))
    with pytest.raises(JWTError):
        security.decode_platform_jwt("not-a-jwt")
    with pytest.raises(JWTError):
        security.decode_platform_jwt(_token(_valid_platform_claims(), secret=SESSION_SECRET))


def test_session_token_contains_expected_claims_and_15_minute_lifetime() -> None:
    bot_id = uuid4()

    claims = security.decode_session_token(
        security.create_session_token(bot_id, "opaque-session_123", "anonymous")
    )

    assert claims["iss"] == security.SESSION_TOKEN_ISSUER
    assert claims["aud"] == security.SESSION_TOKEN_AUDIENCE
    assert claims["bot_id"] == str(bot_id)
    assert claims["session_id"] == "opaque-session_123"
    assert claims["session_kind"] == "anonymous"
    assert claims["exp"] - claims["iat"] == 900  # type: ignore[operator]


def test_session_token_expiry_is_capped_at_the_anonymous_deadline() -> None:
    deadline = int(datetime.now(UTC).timestamp()) + 20
    token = security.create_session_token(
        uuid4(), "opaque-session_123", "anonymous", max_expires_at=deadline
    )
    assert security.decode_session_token(token)["exp"] == deadline


def test_authenticated_session_token_carries_host_verified_identity() -> None:
    bot_id = uuid4()
    external_user_id = "host-user-123"
    conversation_id = uuid4()

    claims = security.decode_session_token(
        security.create_session_token(
            bot_id,
            "authenticated-session",
            "authenticated",
            external_user_id=external_user_id,
            conversation_id=conversation_id,
        )
    )

    assert claims["bot_id"] == str(bot_id)
    assert claims["session_kind"] == "authenticated"
    assert claims["external_user_id"] == external_user_id
    assert claims["conversation_id"] == str(conversation_id)
    assert "user_id" not in claims


def test_authenticated_session_token_supports_platform_user_and_distinct_jti() -> None:
    bot_id = uuid4()
    user_id = uuid4()
    conversation_id = uuid4()

    first = security.create_session_token(
        bot_id,
        "platform-session-1",
        "authenticated",
        user_id=user_id,
        conversation_id=conversation_id,
    )
    second = security.create_session_token(
        bot_id,
        "platform-session-1",
        "authenticated",
        user_id=user_id,
        conversation_id=conversation_id,
    )
    claims = security.decode_session_token(first)

    assert first != second
    assert claims["bot_id"] == str(bot_id)
    assert claims["session_kind"] == "authenticated"
    assert claims["user_id"] == str(user_id)
    assert claims["conversation_id"] == str(conversation_id)
    assert "external_user_id" not in claims


@pytest.mark.parametrize(
    "claim", ["iss", "aud", "iat", "exp", "bot_id", "session_id", "session_kind"]
)
def test_session_decoder_requires_claims(claim: str) -> None:
    claims = _valid_session_claims()
    claims.pop(claim)

    with pytest.raises(JWTError):
        security.decode_session_token(_token(claims))


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("iss", "wrong-issuer"),
        ("aud", "wrong-audience"),
        ("bot_id", "not-a-uuid"),
        ("session_id", ""),
        ("session_id", "contains space"),
        ("session_kind", "unknown"),
        ("user_id", "not-a-uuid"),
        ("conversation_id", "not-a-uuid"),
    ],
)
def test_session_decoder_rejects_invalid_claim_values(claim: str, value: str) -> None:
    claims = _valid_session_claims()
    claims[claim] = value

    with pytest.raises(JWTError):
        security.decode_session_token(_token(claims))


def test_session_creator_rejects_invalid_session_claims() -> None:
    with pytest.raises(JWTError):
        security.create_session_token(uuid4(), "bad session id", "anonymous")
    with pytest.raises(JWTError):
        security.create_session_token(uuid4(), "valid-session", "unknown")  # type: ignore[arg-type]
    with pytest.raises(JWTError):
        security.create_session_token(uuid4(), "valid-session", "authenticated")
    with pytest.raises(JWTError):
        security.create_session_token(
            uuid4(),
            "valid-session",
            "authenticated",
            user_id=uuid4(),
            external_user_id="host-user-123",
        )
    with pytest.raises(JWTError):
        security.create_session_token(
            uuid4(),
            "valid-session",
            "anonymous",
            external_user_id="host-user-123",
        )
    with pytest.raises(JWTError):
        security.create_session_token(
            uuid4(),
            "valid-session",
            "anonymous",
            user_id=uuid4(),
        )
    with pytest.raises(JWTError):
        security.create_session_token(
            uuid4(),
            "valid-session",
            "anonymous",
            conversation_id=uuid4(),
        )


def test_session_decoder_rejects_expired_malformed_wrong_secret_and_wrong_algorithm() -> None:
    claims = _valid_session_claims()
    claims["exp"] = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())

    with pytest.raises(ExpiredSignatureError):
        security.decode_session_token(_token(claims))
    with pytest.raises(JWTError):
        security.decode_session_token("not-a-jwt")
    with pytest.raises(JWTError):
        security.decode_session_token(_token(_valid_session_claims(), secret=PLATFORM_SECRET))
    with pytest.raises(JWTError):
        security.decode_session_token(_token(_valid_session_claims(), algorithm="HS384"))


def test_platform_and_session_tokens_cannot_be_used_interchangeably() -> None:
    platform_token = security.create_platform_jwt(uuid4())
    session_token = security.create_session_token(
        uuid4(),
        "session-987",
        "authenticated",
        external_user_id="host-user-123",
    )

    with pytest.raises(JWTError):
        security.decode_session_token(platform_token)
    with pytest.raises(JWTError):
        security.decode_platform_jwt(session_token)
