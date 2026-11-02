from pydantic import BaseModel, ConfigDict, Field

from app.schemas.message import MessageResponse


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)


class SendMessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_message: MessageResponse
    assistant_message: MessageResponse
