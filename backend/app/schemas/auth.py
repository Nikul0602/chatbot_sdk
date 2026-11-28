from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_bcrypt_password_length(cls, password: str) -> str:
        if len(password.encode("utf-8")) > 72:
            raise ValueError("Password exceeds bcrypt's 72-byte input limit.")
        return password


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0)


class SessionTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bot_id: UUID
    external_user_id: str | None = Field(default=None, min_length=1, max_length=255)
    conversation_id: UUID | None = None

    @field_validator("external_user_id")
    @classmethod
    def normalize_external_user_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("External user identity cannot be blank.")
        return normalized


class SessionTokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0)
    bot_id: UUID


class SessionClaims(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bot_id: UUID
    session_id: UUID
    session_kind: Literal["anonymous", "authenticated"]
    user_id: UUID | None = None
    external_user_id: str | None = Field(default=None, min_length=1, max_length=255)
    conversation_id: UUID | None = None

    @field_validator("external_user_id")
    @classmethod
    def normalize_external_user_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("External user identity cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_identity_scope(self) -> SessionClaims:
        if self.session_kind == "anonymous":
            if self.user_id is not None or self.external_user_id is not None:
                raise ValueError("Anonymous sessions cannot include an authenticated actor.")
            if self.conversation_id is not None:
                raise ValueError(
                    "Anonymous sessions cannot be scoped to an existing conversation."
                )
            return self

        has_user = self.user_id is not None
        has_external = self.external_user_id is not None
        if has_user == has_external:
            raise ValueError(
                "Authenticated sessions require exactly one verified actor identity."
            )
        return self
