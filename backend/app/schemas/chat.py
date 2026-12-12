from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.message import MessageResponse


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)
    request_id: UUID | None = Field(
        default=None, description="Reuse this UUID when retrying the same logical message."
    )

    @field_validator("content")
    @classmethod
    def reject_whitespace_only_content(cls, value: str) -> str:
        """Reject visually blank messages without changing valid content."""
        if not value.strip():
            raise ValueError("Message content must not be blank.")
        return value


class SendMessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_message: MessageResponse
    assistant_message: MessageResponse
