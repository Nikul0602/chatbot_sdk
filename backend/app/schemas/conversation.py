from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_CONVERSATION_METADATA_BYTES = 4_096
MAX_CONVERSATION_METADATA_DEPTH = 5


def _validate_metadata_bounds(value: dict[str, Any]) -> dict[str, Any]:
    """Enforce nesting-depth and serialized byte ceilings on conversation metadata."""
    depth_error = f"Conversation metadata nesting exceeds {MAX_CONVERSATION_METADATA_DEPTH} levels."
    stack: list[tuple[Any, int]] = [(value, 1)]
    while stack:
        node, depth = stack.pop()
        if isinstance(node, (dict, list)) and depth > MAX_CONVERSATION_METADATA_DEPTH:
            raise ValueError(depth_error)
        if isinstance(node, dict):
            for key, child in node.items():
                if not isinstance(key, str):
                    raise ValueError("Conversation metadata keys must be strings.")
                if isinstance(child, (dict, list)):
                    stack.append((child, depth + 1))
        elif isinstance(node, list):
            for child in node:
                if isinstance(child, (dict, list)):
                    stack.append((child, depth + 1))

    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Conversation metadata must contain valid JSON values.") from exc

    if len(encoded) > MAX_CONVERSATION_METADATA_BYTES:
        raise ValueError(
            f"Conversation metadata exceeds the {MAX_CONVERSATION_METADATA_BYTES}-byte limit."
        )
    return value


class CreateConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def validate_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        """Reject oversized, deeply nested, or non-JSON-compliant metadata."""
        return _validate_metadata_bounds(value)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    bot_id: UUID
    created_at: datetime
