from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_bcrypt_password_length(cls, password: str) -> str:
        if len(password.encode("utf-8")) > 72:
            raise ValueError("Password exceeds bcrypt's 72-byte input limit.")
        return password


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


class RegisterResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: EmailStr
    is_active: bool


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0)


class SessionTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bot_id: UUID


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
