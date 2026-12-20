"""Focused tests for KB format parsing, guardrails, and structure-aware chunking."""

from __future__ import annotations

import io
import json

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.services.knowledge_chunking import (
    KnowledgeValidationError,
    chunk_normalized_content,
    detect_source_format,
    parse_and_chunk_bytes,
)


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    """Build a valid in-memory PDF with optional extractable text per page."""
    writer = PdfWriter()
    for text in page_texts:
        page = writer.add_blank_page(width=612, height=792)
        if text:
            font = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
            font_ref = writer._add_object(font)
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
            )
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1"))
            stream_ref = writer._add_object(stream)
            page[NameObject("/Contents")] = stream_ref
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_markdown_preserves_heading_breadcrumbs_and_enforces_chunk_bounds() -> None:
    long_para = ("Policy clause details. " * 120).strip()
    md = (
        "# Handbook\n\n"
        "Intro text.\n\n"
        "## Returns\n\n"
        "### Eligibility\n\n"
        f"{long_para}\n\n"
        "## Billing\n\n"
        "Invoices are sent monthly.\n"
    ).encode()

    parsed = parse_and_chunk_bytes(
        "handbook.md",
        md,
        max_bytes=5 * 1024 * 1024,
        max_chars=500_000,
        max_pdf_pages=200,
    )

    assert parsed.source_format == "md"
    assert any(
        chunk.metadata.get("heading_breadcrumb") == "Handbook > Returns > Eligibility"
        for chunk in parsed.chunks
    )
    assert any(
        chunk.metadata.get("heading_breadcrumb") == "Handbook > Billing" for chunk in parsed.chunks
    )
    assert all(len(chunk.content) <= 1_800 for chunk in parsed.chunks)
    assert [c.chunk_index for c in parsed.chunks] == list(range(len(parsed.chunks)))


def test_pdf_extracts_page_numbers_and_rejects_scanned_or_oversized_pdfs() -> None:
    pdf_bytes = _make_pdf_bytes(["First page content", "Second page content"])
    parsed = parse_and_chunk_bytes(
        "guide.pdf",
        pdf_bytes,
        max_bytes=5 * 1024 * 1024,
        max_chars=500_000,
        max_pdf_pages=200,
    )

    assert parsed.source_format == "pdf"
    assert [c.metadata["page_number"] for c in parsed.chunks] == [1, 2]
    assert "First page content" in parsed.chunks[0].content
    # Re-chunking stored raw_content for reindex preserves page numbers cleanly.
    rechunked = chunk_normalized_content(parsed.raw_content, source_format="pdf")
    assert [c.metadata["page_number"] for c in rechunked] == [1, 2]

    scanned_pdf = _make_pdf_bytes(["", ""])
    with pytest.raises(KnowledgeValidationError, match="no extractable text"):
        parse_and_chunk_bytes(
            "scanned.pdf",
            scanned_pdf,
            max_bytes=5 * 1024 * 1024,
            max_chars=500_000,
            max_pdf_pages=200,
        )

    with pytest.raises(KnowledgeValidationError, match="exceeds the limit"):
        parse_and_chunk_bytes(
            "too-many-pages.pdf",
            pdf_bytes,
            max_bytes=5 * 1024 * 1024,
            max_chars=500_000,
            max_pdf_pages=1,
        )


@pytest.mark.parametrize("answer", ["z" * 4100, "word " * 900])
def test_long_faq_progresses_without_overlap(answer: str) -> None:
    payload = json.dumps({"qa_pairs": [{"question": "Why?", "answer": answer}]}).encode()
    doc = parse_and_chunk_bytes(
        "faq.json", payload, max_bytes=100_000, max_chars=50_000, max_pdf_pages=10
    )
    assert len(doc.chunks) >= 3
    assert all(0 < len(chunk.content) <= 1800 for chunk in doc.chunks)
    combined = "".join(chunk.content for chunk in doc.chunks)
    assert "".join(combined.split()) == "Q:Why?A:" + "".join(answer.split())


def test_json_qa_keeps_pairs_intact_and_computes_deterministic_sha256() -> None:
    payload_a = json.dumps(
        {
            "title": "FAQ",
            "qa_pairs": [
                {"question": "What is the refund window?", "answer": "30 days."},
                {"question": "How to cancel?", "answer": "Use the account settings page."},
            ],
        }
    ).encode("utf-8")
    payload_b = json.dumps(
        {
            "qa_pairs": [
                {"answer": "30 days.", "question": "What is the refund window?"},
                {"answer": "Use the account settings page.", "question": "How to cancel?"},
            ],
            "title": "FAQ",
        },
        indent=2,
    ).encode("utf-8")

    doc_a = parse_and_chunk_bytes(
        "faq.json", payload_a, max_bytes=100_000, max_chars=50_000, max_pdf_pages=10
    )
    doc_b = parse_and_chunk_bytes(
        "faq.json", payload_b, max_bytes=100_000, max_chars=50_000, max_pdf_pages=10
    )

    assert doc_a.content_sha256 == doc_b.content_sha256
    assert doc_a.chunks[0].metadata["entry_type"] == "qa"
    assert "Q: What is the refund window?\nA: 30 days." in doc_a.chunks[0].content


@pytest.mark.parametrize(
    ("filename", "payload", "pattern"),
    [
        ("notes.exe", b"hello", "Unsupported document format"),
        ("empty.txt", b"", "empty"),
        ("bad.txt", b"\xff\xfe\xfd", "UTF-8"),
        ("bad.json", b"{not-json", "Invalid JSON"),
        ("unknown.json", b'{"foo": "bar"}', "Unsupported JSON"),
    ],
)
def test_validation_rejects_invalid_inputs_and_size_limits(
    filename: str, payload: bytes, pattern: str
) -> None:
    with pytest.raises(KnowledgeValidationError, match=pattern):
        parse_and_chunk_bytes(
            filename,
            payload,
            max_bytes=1024,
            max_chars=500,
            max_pdf_pages=10,
        )

    with pytest.raises(KnowledgeValidationError, match="maximum allowed size"):
        parse_and_chunk_bytes(
            "big.txt",
            b"a" * 200,
            max_bytes=100,
            max_chars=500,
            max_pdf_pages=10,
        )

    with pytest.raises(KnowledgeValidationError, match="character limit"):
        parse_and_chunk_bytes(
            "long.txt",
            b"a" * 200,
            max_bytes=500,
            max_chars=100,
            max_pdf_pages=10,
        )


def test_utf8_bom_is_stripped_for_json_markdown_and_text_uploads() -> None:
    bom = b"\xef\xbb\xbf"

    json_body = json.dumps({"qa_pairs": [{"question": "Hours?", "answer": "9-5"}]}).encode("utf-8")
    plain_json = parse_and_chunk_bytes(
        "faq.json", json_body, max_bytes=10_000, max_chars=5_000, max_pdf_pages=10
    )
    bom_json = parse_and_chunk_bytes(
        "faq.json", bom + json_body, max_bytes=10_000, max_chars=5_000, max_pdf_pages=10
    )
    assert bom_json.content_sha256 == plain_json.content_sha256
    assert bom_json.chunks[0].metadata["entry_type"] == "qa"

    md_body = b"# Handbook\n\nWelcome guide.\n"
    plain_md = parse_and_chunk_bytes(
        "handbook.md", md_body, max_bytes=10_000, max_chars=5_000, max_pdf_pages=10
    )
    bom_md = parse_and_chunk_bytes(
        "handbook.md", bom + md_body, max_bytes=10_000, max_chars=5_000, max_pdf_pages=10
    )
    assert bom_md.content_sha256 == plain_md.content_sha256
    assert bom_md.chunks[0].metadata["heading_breadcrumb"] == "Handbook"

    bom_txt = parse_and_chunk_bytes(
        "notes.txt", bom + b"Plain text body.", max_bytes=10_000, max_chars=5_000, max_pdf_pages=10
    )
    assert not bom_txt.raw_content.startswith("\ufeff")
    assert bom_txt.raw_content == "Plain text body."

    with pytest.raises(KnowledgeValidationError, match="no extractable text"):
        parse_and_chunk_bytes(
            "bom-only.txt", bom, max_bytes=10_000, max_chars=5_000, max_pdf_pages=10
        )


@pytest.mark.parametrize(
    ("raw_name", "expected_name", "expected_format"),
    [
        (r"C:\docs\guide.md", "guide.md", "md"),
        (r"  nested\sub\faq.json  ", "faq.json", "json"),
        (r"..\escape\notes.txt", "notes.txt", "txt"),
        ("/var/tmp/manual.pdf", "manual.pdf", "pdf"),
    ],
)
def test_detect_source_format_normalizes_windows_backslashes(
    raw_name: str,
    expected_name: str,
    expected_format: str,
) -> None:
    assert detect_source_format(raw_name) == (expected_name, expected_format)


def test_detect_source_format_rejects_trailing_separator() -> None:
    with pytest.raises(KnowledgeValidationError, match="between 1 and 255 characters"):
        detect_source_format("docs\\guide.md\\")
