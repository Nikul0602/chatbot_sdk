from typing import Literal

from pydantic import BaseModel, ConfigDict

ChatbotErrorCode = Literal[
    "NETWORK_ERROR",
    "INVALID_MESSAGE",
    "INVALID_REQUEST",
    "UNAUTHORIZED",
    "TOKEN_EXPIRED",
    "SESSION_INACTIVE",
    "FORBIDDEN",
    "CONVERSATION_NOT_FOUND",
    "MESSAGE_IN_PROGRESS",
    "IDEMPOTENCY_CONFLICT",
    "RATE_LIMITED",
    "AI_PROVIDER_ERROR",
    "SERVER_ERROR",
]


class ErrorDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ChatbotErrorCode
    message: str


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: ErrorDetail
