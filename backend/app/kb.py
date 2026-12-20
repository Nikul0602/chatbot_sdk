"""Local operator CLI for managing bot-scoped knowledge bases (`python -m app.kb`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings
from app.core.logging import configure_runtime_logging, redact_sensitive_text
from app.database.session import get_engine, get_session_factory
from app.integrations.embedding_provider import LazyEmbeddingProvider, create_embedding_provider
from app.schemas.knowledge import KnowledgeDocumentResponse
from app.services.knowledge_chunking import KnowledgeValidationError
from app.services.knowledge_service import KnowledgeService, parse_metadata_json


def _read_bounded_file(file_path: Path, max_bytes: int) -> bytes:
    """Verify file_path is a regular file and read at most max_bytes + 1 bytes."""
    if not file_path.is_file():
        raise KnowledgeValidationError(
            f"Document file does not exist or is not a file: {file_path}"
        )
    with file_path.open("rb") as handle:
        raw_bytes = handle.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise KnowledgeValidationError(
            f"Document exceeds the maximum allowed size of {max_bytes} bytes."
        )
    return raw_bytes


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.kb",
        description="Operator CLI for managing bot-scoped knowledge bases.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_cmd = subparsers.add_parser("list", help="List knowledge documents for a bot.")
    list_cmd.add_argument("--bot-id", type=UUID, required=True)

    ingest_cmd = subparsers.add_parser("ingest", help="Ingest a document into a bot KB.")
    ingest_cmd.add_argument("--bot-id", type=UUID, required=True)
    ingest_cmd.add_argument("file_path", type=Path)
    ingest_cmd.add_argument("--metadata", default=None, help="Optional JSON object metadata.")
    ingest_cmd.add_argument(
        "--replace",
        action="store_true",
        help="Replace an existing document with the same filename.",
    )

    delete_cmd = subparsers.add_parser("delete", help="Delete one document from a bot KB.")
    delete_cmd.add_argument("--bot-id", type=UUID, required=True)
    delete_cmd.add_argument("--document-id", type=UUID, required=True)

    reindex_cmd = subparsers.add_parser("reindex", help="Reindex all documents for a bot.")
    reindex_cmd.add_argument("--bot-id", type=UUID, required=True)

    query_cmd = subparsers.add_parser("query", help="Run a bot-scoped retrieval query.")
    query_cmd.add_argument("--bot-id", type=UUID, required=True)
    query_cmd.add_argument("query_text")
    return parser


async def _run_command(args: argparse.Namespace) -> int:
    settings = get_settings()
    service = KnowledgeService(settings)
    session_factory = get_session_factory()

    try:
        if args.command == "list":
            async with session_factory() as session:
                docs = await service.list_documents(session, args.bot_id)
                payload = [
                    KnowledgeDocumentResponse.model_validate(doc).model_dump(mode="json")
                    for doc in docs
                ]
                print(json.dumps(payload, indent=2))
                return 0

        if args.command == "delete":
            async with session_factory() as session:
                await service.delete_document(session, args.bot_id, args.document_id)
                print(json.dumps({"deleted": str(args.document_id)}))
                return 0

        if args.command == "ingest":
            metadata = parse_metadata_json(args.metadata)
            raw_bytes = _read_bounded_file(args.file_path, settings.kb_max_document_bytes)

        provider = LazyEmbeddingProvider(settings, provider_factory=create_embedding_provider)
        try:
            if args.command == "ingest":
                async with session_factory() as session:
                    doc = await service.create_document(
                        session,
                        args.bot_id,
                        args.file_path.name,
                        raw_bytes,
                        provider,
                        metadata=metadata,
                        replace_existing=args.replace,
                    )
                    print(
                        json.dumps(
                            KnowledgeDocumentResponse.model_validate(doc).model_dump(mode="json"),
                            indent=2,
                        )
                    )
                    return 0

            if args.command == "reindex":
                summary = await service.reindex_bot(
                    args.bot_id,
                    provider,
                    session_factory=session_factory,
                )
                print(json.dumps(summary.model_dump(mode="json"), indent=2))
                return 1 if summary.failed_count > 0 else 0

            if args.command == "query":
                async with session_factory() as session:
                    result = await service.retrieve_relevant_context(
                        session,
                        args.bot_id,
                        args.query_text,
                        provider,
                    )
                    print(json.dumps(result.model_dump(mode="json"), indent=2))
                    return 0
        finally:
            await provider.aclose()
    finally:
        await get_engine().dispose()

    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and run the knowledge-base command cleanly on any OS."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    configure_runtime_logging(stream=sys.stderr)
    try:
        if sys.platform == "win32":
            return asyncio.run(_run_command(args), loop_factory=asyncio.SelectorEventLoop)
        return asyncio.run(_run_command(args))
    except Exception as exc:
        print(f"Error: {redact_sensitive_text(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
