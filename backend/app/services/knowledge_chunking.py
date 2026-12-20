"""Document validation, extraction, and structure-aware chunking for KB ingestion."""

from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pypdf import PdfReader

from app.schemas.knowledge import KnowledgeSourceFormat

DEFAULT_CHUNK_TARGET_CHARS = 1_200
DEFAULT_CHUNK_MAX_CHARS = 1_800
DEFAULT_CHUNK_OVERLAP_CHARS = 200

_SUPPORTED_EXTENSIONS: dict[str, KnowledgeSourceFormat] = {
    ".txt": "txt",
    ".md": "md",
    ".pdf": "pdf",
    ".json": "json",
}
_MARKDOWN_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_PDF_MARKER_TYPE = "pdf_pages_v1"


class KnowledgeValidationError(ValueError):
    """Raised when an uploaded or stored knowledge document fails validation."""


@dataclass(frozen=True)
class ChunkDraft:
    """Chunk text and structural metadata prior to vector embedding."""

    chunk_index: int
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedKnowledgeDocument:
    """Validated and normalized knowledge document ready for chunking and hashing."""

    filename: str
    source_format: KnowledgeSourceFormat
    raw_content: str
    content_sha256: str
    chunks: list[ChunkDraft]


class _JsonQAPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)


class _JsonQADocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    qa_pairs: list[_JsonQAPair] = Field(min_length=1)


class _JsonSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    heading: str | None = None
    content: str = Field(min_length=1)


class _JsonSectionsDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    sections: list[_JsonSection] = Field(min_length=1)


class _JsonPlainDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    content: str = Field(min_length=1)


def detect_source_format(filename: str) -> tuple[str, KnowledgeSourceFormat]:
    """Validate filename safety and map its extension to a supported source format."""
    normalized = filename.strip().replace("\\", "/")
    if normalized.endswith("/"):
        raise KnowledgeValidationError("Document filename must be between 1 and 255 characters.")
    cleaned = PurePosixPath(normalized).name
    if not cleaned or len(cleaned) > 255:
        raise KnowledgeValidationError("Document filename must be between 1 and 255 characters.")
    ext = PurePosixPath(cleaned).suffix.casefold()
    source_format = _SUPPORTED_EXTENSIONS.get(ext)
    if source_format is None:
        raise KnowledgeValidationError(
            "Unsupported document format. Supported extensions are .txt, .md, .pdf, and .json."
        )
    return cleaned, source_format


def compute_content_sha256(raw_content: str) -> str:
    """Compute a deterministic SHA-256 hex digest over normalized document content."""
    return hashlib.sha256(raw_content.encode("utf-8")).hexdigest()


def parse_and_chunk_bytes(
    filename: str,
    raw_bytes: bytes,
    *,
    max_bytes: int,
    max_chars: int,
    max_pdf_pages: int,
) -> ParsedKnowledgeDocument:
    """Validate raw file bytes, extract normalized content, and produce structure-aware chunks."""
    clean_name, source_format = detect_source_format(filename)
    if not raw_bytes:
        raise KnowledgeValidationError("Document payload is empty.")
    if len(raw_bytes) > max_bytes:
        raise KnowledgeValidationError(
            f"Document exceeds the maximum allowed size of {max_bytes} bytes."
        )

    if source_format == "pdf":
        raw_content, total_chars = _extract_pdf_payload(raw_bytes, max_pdf_pages=max_pdf_pages)
    else:
        try:
            decoded = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise KnowledgeValidationError("Text documents must be valid UTF-8.") from exc
        raw_content, total_chars = _normalize_text_format(decoded, source_format=source_format)

    if total_chars == 0:
        raise KnowledgeValidationError("Document contains no extractable text.")
    if total_chars > max_chars:
        raise KnowledgeValidationError(
            f"Document extracted text exceeds the {max_chars}-character limit."
        )

    chunks = chunk_normalized_content(raw_content, source_format=source_format)
    if not chunks:
        raise KnowledgeValidationError("Document produced no indexable chunks.")

    return ParsedKnowledgeDocument(
        filename=clean_name,
        source_format=source_format,
        raw_content=raw_content,
        content_sha256=compute_content_sha256(raw_content),
        chunks=chunks,
    )


def chunk_normalized_content(
    raw_content: str,
    *,
    source_format: KnowledgeSourceFormat,
    target_chars: int = DEFAULT_CHUNK_TARGET_CHARS,
    max_chars: int = DEFAULT_CHUNK_MAX_CHARS,
    overlap_chars: int = DEFAULT_CHUNK_OVERLAP_CHARS,
) -> list[ChunkDraft]:
    """Re-chunk normalized raw_content according to its stored source format."""
    if source_format == "txt":
        return _build_chunks_from_sections(
            [(raw_content, {})],
            target_chars=target_chars,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
    if source_format == "md":
        sections = _split_markdown_sections(raw_content)
        return _build_chunks_from_sections(
            sections,
            target_chars=target_chars,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
    if source_format == "pdf":
        pages = _decode_pdf_payload(raw_content)
        sections = [(text, {"page_number": page_num}) for page_num, text in pages]
        return _build_chunks_from_sections(
            sections,
            target_chars=target_chars,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
    return _chunk_json_content(
        raw_content,
        target_chars=target_chars,
        max_chars=max_chars,
        overlap_chars=overlap_chars,
    )


def _normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _normalize_text_format(
    decoded: str,
    *,
    source_format: KnowledgeSourceFormat,
) -> tuple[str, int]:
    if source_format in {"txt", "md"}:
        normalized = _normalize_line_endings(decoded)
        return normalized, len(normalized)

    if source_format == "json":
        try:
            parsed = json.loads(decoded)
        except json.JSONDecodeError as exc:
            raise KnowledgeValidationError("Invalid JSON document.") from exc
        canonical_obj, total_chars = _validate_json_payload(parsed)
        canonical_str = json.dumps(canonical_obj, ensure_ascii=False, sort_keys=True)
        return canonical_str, total_chars

    raise KnowledgeValidationError("Unsupported text format.")


def _extract_pdf_payload(raw_bytes: bytes, *, max_pdf_pages: int) -> tuple[str, int]:
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        if reader.is_encrypted:
            raise KnowledgeValidationError("Encrypted PDF documents are not supported.")
        page_count = len(reader.pages)
    except KnowledgeValidationError:
        raise
    except Exception as exc:
        raise KnowledgeValidationError("Could not read PDF document.") from exc

    if page_count == 0:
        raise KnowledgeValidationError("PDF document contains no pages.")
    if page_count > max_pdf_pages:
        raise KnowledgeValidationError(
            f"PDF page count ({page_count}) exceeds the limit of {max_pdf_pages} pages."
        )

    pages: list[dict[str, Any]] = []
    total_chars = 0
    for idx, page in enumerate(reader.pages, start=1):
        try:
            extracted = _normalize_line_endings(page.extract_text() or "")
        except Exception as exc:
            raise KnowledgeValidationError("Could not extract text from PDF page.") from exc
        if extracted:
            pages.append({"page": idx, "text": extracted})
            total_chars += len(extracted)

    if total_chars == 0 or not pages:
        raise KnowledgeValidationError(
            "PDF contains no extractable text; scanned or image-only PDFs are not supported."
        )

    payload = json.dumps({"type": _PDF_MARKER_TYPE, "pages": pages}, ensure_ascii=False)
    return payload, total_chars


def _decode_pdf_payload(raw_content: str) -> list[tuple[int, str]]:
    try:
        data = json.loads(raw_content)
        if not isinstance(data, dict) or data.get("type") != _PDF_MARKER_TYPE:
            raise ValueError("Missing PDF payload marker")
        raw_pages = data["pages"]
        pages: list[tuple[int, str]] = []
        for entry in raw_pages:
            page_num = int(entry["page"])
            text = str(entry["text"]).strip()
            if text:
                pages.append((page_num, text))
        return pages
    except Exception as exc:
        raise KnowledgeValidationError("Stored PDF raw content is invalid.") from exc


def _validate_json_payload(parsed: object) -> tuple[dict[str, Any] | list[Any], int]:
    if isinstance(parsed, list):
        try:
            pairs = [_JsonQAPair.model_validate(item) for item in parsed]
        except ValidationError as exc:
            raise KnowledgeValidationError(
                "JSON arrays must contain valid {question, answer} objects."
            ) from exc
        if not pairs:
            raise KnowledgeValidationError("JSON Q&A list cannot be empty.")
        normalized_list = [
            {"question": pair.question.strip(), "answer": pair.answer.strip()}
            for pair in pairs
            if pair.question.strip() and pair.answer.strip()
        ]
        if len(normalized_list) != len(pairs):
            raise KnowledgeValidationError("Q&A entries cannot have blank questions or answers.")
        chars = sum(len(item["question"]) + len(item["answer"]) for item in normalized_list)
        return normalized_list, chars

    if not isinstance(parsed, dict):
        raise KnowledgeValidationError("JSON knowledge document must be an object or Q&A list.")

    if "qa_pairs" in parsed:
        try:
            qa_doc = _JsonQADocument.model_validate(parsed)
        except ValidationError as exc:
            raise KnowledgeValidationError("Invalid JSON Q&A document schema.") from exc
        normalized_pairs = [
            {"question": pair.question.strip(), "answer": pair.answer.strip()}
            for pair in qa_doc.qa_pairs
        ]
        if any(not item["question"] or not item["answer"] for item in normalized_pairs):
            raise KnowledgeValidationError("Q&A entries cannot have blank questions or answers.")
        result: dict[str, Any] = {"qa_pairs": normalized_pairs}
        if qa_doc.title and qa_doc.title.strip():
            result["title"] = qa_doc.title.strip()
        chars = sum(len(p["question"]) + len(p["answer"]) for p in normalized_pairs)
        return result, chars

    if "sections" in parsed:
        try:
            sec_doc = _JsonSectionsDocument.model_validate(parsed)
        except ValidationError as exc:
            raise KnowledgeValidationError("Invalid JSON sections document schema.") from exc
        normalized_sections = []
        chars = 0
        for section in sec_doc.sections:
            content = _normalize_line_endings(section.content)
            if not content:
                raise KnowledgeValidationError("JSON section content cannot be blank.")
            entry: dict[str, Any] = {"content": content}
            if section.heading and section.heading.strip():
                entry["heading"] = section.heading.strip()
            normalized_sections.append(entry)
            chars += len(content)
        result = {"sections": normalized_sections}
        if sec_doc.title and sec_doc.title.strip():
            result["title"] = sec_doc.title.strip()
        return result, chars

    try:
        plain_doc = _JsonPlainDocument.model_validate(parsed)
    except ValidationError as exc:
        raise KnowledgeValidationError("Unsupported JSON knowledge document schema.") from exc
    content = _normalize_line_endings(plain_doc.content)
    if not content:
        raise KnowledgeValidationError("JSON document content cannot be blank.")
    result = {"content": content}
    if plain_doc.title and plain_doc.title.strip():
        result["title"] = plain_doc.title.strip()
    return result, len(content)


def _split_markdown_sections(raw_content: str) -> list[tuple[str, dict[str, Any]]]:
    heading_stack: list[tuple[int, str]] = []
    sections: list[tuple[str, dict[str, Any]]] = []
    buffer: list[str] = []

    def _current_metadata() -> dict[str, Any]:
        if not heading_stack:
            return {}
        return {"heading_breadcrumb": " > ".join(title for _, title in heading_stack)}

    def _flush() -> None:
        text = "\n".join(buffer).strip()
        buffer.clear()
        if text:
            sections.append((text, _current_metadata()))

    for line in raw_content.split("\n"):
        match = _MARKDOWN_HEADING_RE.match(line)
        if match:
            _flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            buffer.append(line)
        else:
            buffer.append(line)

    _flush()
    return sections


def _chunk_json_content(
    raw_content: str,
    *,
    target_chars: int,
    max_chars: int,
    overlap_chars: int,
) -> list[ChunkDraft]:
    data = json.loads(raw_content)
    if isinstance(data, list):
        return _chunk_qa_pairs(data, title=None, target_chars=target_chars, max_chars=max_chars)
    if "qa_pairs" in data:
        return _chunk_qa_pairs(
            data["qa_pairs"],
            title=data.get("title"),
            target_chars=target_chars,
            max_chars=max_chars,
        )
    if "sections" in data:
        title = data.get("title")
        sections: list[tuple[str, dict[str, Any]]] = []
        for section in data["sections"]:
            heading = section.get("heading")
            parts = [p for p in (title, heading) if p]
            meta = {"heading_breadcrumb": " > ".join(parts)} if parts else {}
            sections.append((section["content"], meta))
        return _build_chunks_from_sections(
            sections,
            target_chars=target_chars,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )

    meta = {"heading_breadcrumb": data["title"]} if data.get("title") else {}
    return _build_chunks_from_sections(
        [(data["content"], meta)],
        target_chars=target_chars,
        max_chars=max_chars,
        overlap_chars=overlap_chars,
    )


def _chunk_qa_pairs(
    pairs: list[dict[str, str]],
    *,
    title: str | None,
    target_chars: int,
    max_chars: int,
) -> list[ChunkDraft]:
    base_meta: dict[str, Any] = {"entry_type": "qa"}
    if title:
        base_meta["heading_breadcrumb"] = title

    chunks: list[ChunkDraft] = []
    current_blocks: list[str] = []
    current_len = 0

    for pair in pairs:
        block = f"Q: {pair['question']}\nA: {pair['answer']}"
        if len(block) > max_chars:
            if current_blocks:
                chunks.append(
                    ChunkDraft(
                        chunk_index=len(chunks),
                        content="\n\n".join(current_blocks),
                        metadata=dict(base_meta),
                    )
                )
                current_blocks = []
                current_len = 0
            for piece in _split_oversized_block(block, max_chars=max_chars, overlap_chars=0):
                chunks.append(
                    ChunkDraft(chunk_index=len(chunks), content=piece, metadata=dict(base_meta))
                )
            continue

        added_len = len(block) if not current_blocks else len(block) + 2
        if current_blocks and current_len + added_len > target_chars:
            chunks.append(
                ChunkDraft(
                    chunk_index=len(chunks),
                    content="\n\n".join(current_blocks),
                    metadata=dict(base_meta),
                )
            )
            current_blocks = [block]
            current_len = len(block)
        else:
            current_blocks.append(block)
            current_len += added_len

    if current_blocks:
        chunks.append(
            ChunkDraft(
                chunk_index=len(chunks),
                content="\n\n".join(current_blocks),
                metadata=dict(base_meta),
            )
        )
    return chunks


def _build_chunks_from_sections(
    sections: list[tuple[str, dict[str, Any]]],
    *,
    target_chars: int,
    max_chars: int,
    overlap_chars: int,
) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    for section_text, metadata in sections:
        pieces = _split_text_blocks(
            section_text,
            target_chars=target_chars,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
        for piece in pieces:
            drafts.append(
                ChunkDraft(chunk_index=len(drafts), content=piece, metadata=dict(metadata))
            )
    return drafts


def _split_text_blocks(
    text: str,
    *,
    target_chars: int,
    max_chars: int,
    overlap_chars: int,
) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    units: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            units.append(paragraph)
        else:
            units.extend(
                _split_oversized_block(
                    paragraph, max_chars=target_chars, overlap_chars=overlap_chars
                )
            )

    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for unit in units:
        sep_len = 2 if current_parts else 0
        if current_parts and current_len + sep_len + len(unit) > target_chars:
            chunk_text = "\n\n".join(current_parts)
            chunks.append(chunk_text)
            tail = _overlap_tail(chunk_text, overlap_chars=overlap_chars)
            if tail and len(tail) + 2 + len(unit) <= max_chars:
                current_parts = [tail, unit]
                current_len = len(tail) + 2 + len(unit)
            else:
                current_parts = [unit]
                current_len = len(unit)
        else:
            current_parts.append(unit)
            current_len += sep_len + len(unit)

    if current_parts:
        chunks.append("\n\n".join(current_parts))
    return chunks


def _split_oversized_block(text: str, *, max_chars: int, overlap_chars: int) -> list[str]:
    pieces: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(length, start + max_chars)
        if end < length:
            boundary = text.rfind(" ", start + max_chars // 2, end)
            if boundary > start:
                end = boundary
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= length:
            break
        start = max(start + 1, end - max(0, overlap_chars))
    return pieces


def _overlap_tail(text: str, *, overlap_chars: int) -> str:
    if overlap_chars <= 0 or len(text) <= overlap_chars:
        return ""
    slice_start = len(text) - overlap_chars
    space = text.find(" ", slice_start)
    if space != -1 and space + 1 < len(text):
        return text[space + 1 :].strip()
    return text[slice_start:].strip()
