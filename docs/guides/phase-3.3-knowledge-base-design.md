# Phase 3.3 — Knowledge-Base Design Plan

> [!NOTE]
> Design decisions recorded on **2026-11-29 (IST)** and approved before any implementation.
> Implementation begins only after Phase 3.1 (AI provider adapter) and Phase 3.2 (LLM service) are complete and approved.

---

## Overview

Each bot has an operator-managed, isolated knowledge base. When a user sends a message, the backend retrieves relevant content **only from that bot's knowledge base** and passes it to the LLM as grounding context. Retrieval must never cross bot boundaries.

```mermaid
flowchart TD
    A["Operator"] -->|"HTTP API or CLI"| B["Ingestion Service"]
    B -->|"Compute embeddings first"| C["EmbeddingProvider"]
    B -->|"Transactional write"| D[("PostgreSQL\nknowledge_documents\nknowledge_chunks + pgvector")]
    E["SDK Visitor"] -->|"POST /conversations/{id}/messages"| F["Chat Service"]
    F -->|"Embed query"| C
    F -->|"cosine similarity search\n(bot_id-scoped HNSW index)"| D
    D -->|"top_k=5 chunks ≥ 0.30"| G["LLM Service"]
    G -->|"grounded response"| F
```

---

## 1. Operator Management Path

| Access method | Detail |
|---|---|
| **HTTP API** | `POST/PUT/DELETE /api/v1/bots/{bot_id}/knowledge/...` authenticated with the operator platform JWT (`get_current_platform_user`), verified against `OPERATOR_EMAIL` and `Bot.owner_id`. |
| **Local CLI** | `python -m app.kb` sharing the same backend service layer as the HTTP API. |
| **Rejected callers** | SDK session tokens and installation keys are rejected on all knowledge-management routes. |

---

## 2. Storage & Indexing

### Database tables

| Table | Key columns |
|---|---|
| `knowledge_documents` | `id`, `bot_id`, `filename`, `format`, `raw_content` (normalized), `content_sha256`, `created_at`, `updated_at` |
| `knowledge_chunks` | `id`, `document_id`, `bot_id` (denormalized), `chunk_index`, `content`, `embedding Vector(1024)`, `metadata` (JSONB) |

### pgvector setup

- **Image:** `pgvector/pgvector:pg16` (replaces `postgres:16` in `docker-compose.yml`)
- **Package:** `pgvector` Python package added to `backend/pyproject.toml`
- **Index type:** Cosine HNSW on `knowledge_chunks.embedding`
- **Safety:** Filtered-scan safety via `hnsw.iterative_scan` + explicit `bot_id` scoping on every query

> [!IMPORTANT]
> `bot_id` is denormalized onto `knowledge_chunks` to make every similarity search filterable by bot without a join, ensuring strict cross-bot isolation at the query level.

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

> [!TIP]
> These are platform guardrails, not provider limits. Adjust them via environment settings when needed.

---

## 5. Chunking Strategy

**Structure-aware chunking** that respects document structure rather than naively splitting on character count:

| Parameter | Value |
|---|---|
| Target chunk size | ~1,200 characters |
| Maximum chunk size | 1,800 characters |
| Overlap | 200 characters |

### Metadata preserved per chunk

- **Markdown/text:** Heading breadcrumb trail (e.g., `## Section > ### Subsection`)
- **PDF:** Page number
- **JSON:** Intact FAQ Q&A pairs kept together (not split mid-pair)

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
| **Update (replace)** | Same `content_sha256` + metadata + model → idempotent no-op. Otherwise: compute new embeddings → transaction deletes old chunks, writes new document + chunks → commit. Prior indexed chunks are preserved if embedding fails. |
| **Delete** | Cascades to all associated `knowledge_chunks` → `204 No Content` |
| **Reindex** | Reads stored `raw_content` per document in independent transactions; reports per-document success/failure counts |

**Idempotence rule:** Identical `content_sha256` + metadata + embedding model → no-op (no duplicate chunks created).

---

## 8. Implementation Checklist (Phase 3.3)

- [x] Decide and record all design decisions (done 2026-11-29)
- [ ] Define `knowledge_documents` and `knowledge_chunks` Pydantic schemas and SQLAlchemy models
- [ ] Add required Alembic migration (including `pgvector` extension and HNSW index)
- [ ] Implement `EmbeddingProvider` abstraction with `openai`, `gemini`, `qwen3_local`, and `openai_compatible` backends
- [ ] Implement ingestion and indexing for `.txt`, `.md`, `.pdf`, and `.json` with safe partial-failure handling
- [ ] Implement bot-scoped cosine similarity retrieval with source metadata
- [ ] Implement update, delete, and reindex operations with the transactional semantics above
- [ ] Add operator HTTP API (`/api/v1/bots/{bot_id}/knowledge/...`)
- [ ] Add local CLI (`python -m app.kb`)
- [ ] Add focused tests: validation, indexing failures, update/delete/reindex, retrieval, no-match, and strict cross-bot isolation (all with mocked embedding and index dependencies)

> [!IMPORTANT]
> Phase 3.3 implementation requires Phase 3.1 (AI provider adapter) and Phase 3.2 (LLM service) to be complete and approved first.

---

## 9. Related Files

| File | Purpose |
|---|---|
| [`docs/agent-context/DECISIONS.md`](../agent-context/DECISIONS.md) | Canonical approved decisions for all items above |
| [`MASTER_IMPLEMENTATION_PLAN.md`](../../MASTER_IMPLEMENTATION_PLAN.md#phase-33-knowledge-base-ingestion-and-retrieval) | Phase 3.3 checklist and Phase 3 goal |
| [`docs/agent-context/STATUS.md`](../agent-context/STATUS.md) | `PLAN-KB-MVP-001` live status entry |
