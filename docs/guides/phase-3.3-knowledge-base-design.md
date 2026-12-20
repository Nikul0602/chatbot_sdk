# Phase 3.3 — Knowledge base design and implementation

The November 29 design is implemented. See the [verification guide](phase-3.3-testing-guide.md)
for focused checks and [implementation status](../agent-context/STATUS.md)
for PostgreSQL, Redis and provider-double results.

## Overview

Each bot has an operator-managed, isolated knowledge base. For provider-generated replies, the backend retrieves relevant content **only from that bot's knowledge base** and passes it to the LLM as grounding context. The local sample mode (`DEMO_REPLIES=true`) skips retrieval for the selected bot.

```mermaid
flowchart TD
    A["Operator"] -->|"HTTP API or CLI"| B["Ingestion Service"]
    B -->|"Compute embeddings first"| C["EmbeddingProvider"]
    B -->|"Transactional write"| D[("PostgreSQL\nknowledge_documents\nknowledge_chunks + pgvector")]
    E["SDK Visitor"] -->|"POST /conversations/{id}/messages"| F["Chat Service"]
    F -->|"Embed query"| C
    F -->|"cosine similarity search\n(HNSW index with bot_id filter)"| D
    D -->|"top_k=5 chunks ≥ 0.30"| G["LLM Service"]
    G -->|"grounded response"| F
```

---

## 1. Operator Management Path

| Access method | Detail |
|---|---|
| **HTTP API** | `GET/POST/PUT/DELETE /api/v1/bots/{bot_id}/knowledge/...` authenticated with the operator platform JWT (`get_operator_user`), verified against `OPERATOR_EMAIL` and `Bot.owner_id`. |
| **Local CLI** | `python -m app.kb` sharing the same backend service layer as the HTTP API. |
| **Rejected callers** | SDK session tokens and installation keys are rejected on all knowledge-management routes. |

---

## 2. Storage & Indexing

### Database tables

| Table | Key columns |
|---|---|
| `knowledge_documents` | `id`, `bot_id`, `filename`, `source_format`, `raw_content` (normalized), `content_sha256`, `embedding_model`, `metadata`, `chunk_count`, `created_at`, `updated_at` |
| `knowledge_chunks` | `id`, `document_id`, `bot_id` (denormalized), `chunk_index`, `content`, `embedding Vector(1024)`, `metadata` (JSONB) |

### pgvector setup

- **Image:** `pgvector/pgvector:pg16` (replaces `postgres:16` in `docker-compose.yml`)
- **Package:** `pgvector` Python package added to `backend/pyproject.toml`
- **Index type:** Cosine HNSW on `knowledge_chunks.embedding`
- **Safety:** Filtered-scan safety via `hnsw.iterative_scan` + explicit `bot_id` scoping on every query

> [!IMPORTANT]
> The [retrieval query](../../backend/app/database/repositories/knowledge_repository.py) joins chunks to source documents and filters **both** tables by `bot_id`.

---

## 3. Embedding Providers

All providers standardize on **`EMBEDDING_DIMENSIONS=1024`**.

| Provider key | Backend | Model | Notes |
|---|---|---|---|
| `openai` | OpenAI SDK (`OPENAI_API_KEY`) | `text-embedding-3-small` | MRL truncation to 1024 via `dimensions` |
| `gemini` | Google GenAI SDK (`GEMINI_API_KEY`) | `gemini-embedding-001` | `output_dimensionality=1024` |
| `qwen3_local` | `sentence-transformers` (optional `[local-embeddings]` extra) | `Qwen/Qwen3-Embedding-0.6B` | In-process, no API key required |
| `openai_compatible` | OpenAI SDK with `EMBEDDING_BASE_URL` | Self-hosted Ollama / vLLM / TEI | `EMBEDDING_API_KEY` optional |

### Key behaviours

- The HTTP routes and local CLI (`app.kb`) share `LazyEmbeddingProvider` to defer
  provider creation until embedding is necessary (offloading `qwen3_local`
  initialization off the event loop). `qwen3_local` encoders are cached per
  process and `(model, dimensions)` with serialized cold-start, per-loop
  `Semaphore(1)` inference bounding, failure recovery, config-change eviction,
  and FastAPI shutdown cleanup (`AUDIT-012`). Use the host backend with
  `.[dev,local-embeddings]` for this optional model.
- Remote embedding clients enforce `EMBEDDING_REQUEST_TIMEOUT_SECONDS = 30.0`
  with zero SDK auto-retries and `120.0s` ingestion batch deadlines; document
  parsing and chunking run via `asyncio.to_thread()` (`AUDIT-029`).
- Reindex the bot after changing models or embedding configurations. Each
  document stores `embedding_fingerprint` (SHA-256 of provider, model,
  dimensions, query framing, and normalization; legacy `NULL` rows fall back to
  `embedding_model` until reindexed). Retrieval checks compatibility before
  embedding and again before returning results, failing closed with
  `502 AI_PROVIDER_ERROR` on mismatch or mixed versions (`AUDIT-008` in the
  [audit](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-008--retrieval-can-mix-incompatible-embedding-models)).

- Qwen3 query instruction framing applied for `task_type="query"`.
- `EMBEDDING_API_KEY` is optional and only used for self-hosted `openai_compatible` endpoints.
- Paid providers reuse `OPENAI_API_KEY` or `GEMINI_API_KEY`.
- **Bots with zero indexed documents** skip query embeddings entirely.
- **Bots with indexed documents** fail closed: if query embedding fails → `502 AI_PROVIDER_ERROR`.

---

## 4. Supported Formats & Limits

| Format | Notes |
|---|---|
| `.txt` | Plain text |
| `.md` | Markdown; heading structure preserved for chunk breadcrumbs |
| `.pdf` | Text extraction via pure-Python `pypdf`; scanned/image-only PDFs (no extractable text) are rejected |
| `.json` | Validated Q&A / document / section schemas |

### Default guardrails

| Limit | Default |
|---|---|
| Max file size | 5 MiB per document |
| Max extracted characters | 500,000 per document |
| Max PDF pages | 200 pages per document |
| Max documents per bot | 200 |
| Max chunks per bot | 10,000 |

Operator authentication precedes multipart parsing. The full request may use
up to `KB_MAX_DOCUMENT_BYTES` plus 64 KiB for framing and metadata. Metadata
parts over 64 KiB return `400 INVALID_REQUEST`.

---

## 5. Chunking Strategy

The chunker prefers document boundaries and splits oversized blocks.

| Parameter | Value |
|---|---|
| Target chunk size | ~1,200 characters |
| Maximum chunk size | 1,800 characters |
| Overlap | 200 characters |

### Metadata preserved per chunk

- **Markdown/text:** Heading breadcrumb trail (e.g., `## Section > ### Subsection`)
- **PDF:** Page number
- **JSON** keeps FAQ pairs together when they fit. Pairs over 1,800 characters
  split without overlap so every iteration advances.

---

## 6. Retrieval Behaviour

```mermaid
flowchart LR
    Q["User query"] --> E["Embed query\n(EmbeddingProvider)"]
    E --> S["Cosine similarity search\nbot_id = current bot\nHNSW index"]
    S --> F{"score ≥ 0.30?"}
    F -->|"Yes — up to top_k=5"| G["Collect chunks\ncap at 6,000 chars"]
    F -->|"No match"| H["Empty KB context"]
    G --> L["LLM with KB context\n+ source headers"]
    H --> M["LLM with grounding prompt\n(no fabrication)"]
```

| Parameter | Value |
|---|---|
| `top_k` | 5 chunks |
| Minimum similarity score | 0.30 (cosine) |
| Max context characters | 6,000 |
| Context framing | Source headers marking content as untrusted reference data |

### No-match behaviour

When no chunks meet the similarity threshold, the LLM is called with **empty KB context** and a strict grounding prompt: conversational replies remain natural while fabricating facts is forbidden.

---

## 7. Update, Delete & Reindex Semantics

> [!CAUTION]
> All embeddings are computed **before** opening any database write transaction. A failed ingestion or update leaves no partial records in the database.

| Operation | Behaviour |
|---|---|
| **Ingest (new)** | Compute embeddings → open transaction → write `knowledge_documents` row + `knowledge_chunks` rows → commit |
| **Update (replace)** | Skip unchanged replacements. Compute embeddings before replacing the document and chunks atomically. Preserve prior chunks on failure. |
| **Delete** | Cascades to all associated `knowledge_chunks` → `204 No Content` |
| **Reindex** | Rebuild from stored `raw_content`. Report reindexed, skipped and failed documents separately. |

An unchanged filename, content hash and metadata allow a no-op when the
model matches or the HTTP provider has no configured model. The
[service](../../backend/app/services/knowledge_service.py) locks the bot row
during writes and rechecks capacity before inserting or replacing chunks.
Filename conflicts return `409`. Updates compare `updated_at` before replacing
chunks. Reindex skips a document changed or deleted during embedding.

---

## 8. Implementation Checklist (Phase 3.3)

- [x] Decide and record all design decisions (done 2026-11-29)
- [x] Define SQLAlchemy document and chunk models and Pydantic API contracts
- [x] Add required Alembic migration (including `pgvector` extension and HNSW index)
- [x] Implement `EmbeddingProvider` abstraction with `openai`, `gemini`, `qwen3_local`, and `openai_compatible` backends
- [x] Implement ingestion and indexing for `.txt`, `.md`, `.pdf`, and `.json` with safe partial-failure handling
- [x] Implement bot-scoped cosine similarity retrieval with source metadata
- [x] Implement update, delete, and reindex operations with the transactional semantics above
- [x] Add operator HTTP API (`/api/v1/bots/{bot_id}/knowledge/...`)
- [x] Add local CLI (`python -m app.kb`)
- [x] Add focused tests: validation, indexing failures, update/delete/reindex, retrieval, no-match, and strict cross-bot isolation (all with mocked embedding and index dependencies)

---

## 9. Related Files

| File | Purpose |
|---|---|
| [`docs/agent-context/DECISIONS.md`](../agent-context/DECISIONS.md) | Canonical approved decisions for all items above |
| [`MASTER_IMPLEMENTATION_PLAN.md`](../../MASTER_IMPLEMENTATION_PLAN.md#33-knowledge-base-ingestion-and-retrieval) | Phase 3.3 checklist and Phase 3 goal |
| [`docs/agent-context/STATUS.md`](../agent-context/STATUS.md) | Phase 3.3 verification and `PRE-DEMO-001` concurrency checks |
