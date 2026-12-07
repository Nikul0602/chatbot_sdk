"""Pydantic contracts for bot-scoped knowledge management and retrieval."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

KnowledgeSourceFormat = Literal["txt", "md", "pdf", "json"]


class KnowledgeDocumentResponse(BaseModel):
    """Public metadata for one operator-managed bot knowledge document."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    bot_id: UUID
    filename: str
    source_format: KnowledgeSourceFormat
    content_sha256: str
    embedding_model: str
    chunk_count: int
    metadata: dict[str, Any] = Field(validation_alias="document_metadata")
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentListResponse(BaseModel):
    """List of knowledge documents owned by one bot."""

    model_config = ConfigDict(extra="forbid")

    bot_id: UUID
    documents: list[KnowledgeDocumentResponse]


class KnowledgeChunkMatch(BaseModel):
    """One retrieved passage and its bounded source metadata."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID
    document_id: UUID
    bot_id: UUID
    filename: str
    source_format: KnowledgeSourceFormat
    chunk_index: int
    content: str
    similarity: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeRetrievalResult(BaseModel):
    """Retrieved passages and formatted untrusted context for LLM grounding."""

    model_config = ConfigDict(extra="forbid")

    chunks: list[KnowledgeChunkMatch] = Field(default_factory=list)
    formatted_context: str | None = None


class KnowledgeReindexItemResult(BaseModel):
    """Outcome for one document during a bot knowledge reindex."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    filename: str
    status: Literal["reindexed", "skipped", "failed"]
    chunk_count: int
    error: str | None = None


class KnowledgeReindexResponse(BaseModel):
    """Summary of per-document outcomes from reindexing a bot's knowledge base."""

    model_config = ConfigDict(extra="forbid")

    bot_id: UUID
    total_documents: int
    reindexed_count: int
    skipped_count: int
    failed_count: int
    results: list[KnowledgeReindexItemResult]
