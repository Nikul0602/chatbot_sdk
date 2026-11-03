from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)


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
