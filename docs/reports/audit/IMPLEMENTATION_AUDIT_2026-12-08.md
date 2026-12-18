# Implementation audit and follow-ups

Original review: 2026-12-08 (IST), commit `c4b8eed3062620f160fc9d3d4a828e462c88f102`,
covering the implemented backend and SDK through Phases 4.1 and 4.2.

Follow-up review: 2026-12-10 (IST), commit `5a321cb191cb440939a4192d80fb73a7617c2acb`,
covering the Phase 1–4 implementation, live-test guide, and remaining items from
the technical documentation review.

Documentation review on 2026-12-16 at `9184211` updated AUDIT-022–024
and recorded AUDIT-032. A post-Phase 6.3 codebase review on 2026-12-16 at
`761fe12` recorded AUDIT-033 through AUDIT-040. A 2026-12-17 reconciliation
against the [Phase 1–4 live verification report](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
recorded `AUDIT-041` and `AUDIT-042`, restored interleaved section text from
`7d6c66f`, and updated relative links for `docs/reports/audit/`. Findings below
describe the issues as observed;
[STATUS.md](../../agent-context/STATUS.md#tracked-work-items) records live
execution evidence for completed items.

This document separates **Open & Pending Audits** (organized into sequential audit
remediation phases) from **Fixed & Implemented Audits** (separated at the end),
with three progressive checkboxes under each item: **Implemented**, **Verified**
(automated/focused checks), and **Live tests verified**.

This note records findings, their observed or likely impact, and proposed
solutions. Proposed solutions do not authorize scope or phase-order changes; the
[master implementation plan](../../../MASTER_IMPLEMENTATION_PLAN.md) remains the
implementation authority.

Source line references reflect the original review commit for `AUDIT-001`–`012`,
the follow-up commit for `AUDIT-013`–`024`, `9184211` for `AUDIT-032`,
`761fe12` for `AUDIT-033`–`040`, and `0b10660` for `AUDIT-041`–`042`.
Reproductions were isolated checks, not committed tests unless listed in
`STATUS.md`. Findings marked **code review** have an identified code path but
were not stress-tested under production load. Mocked concurrency checks do not
replace PostgreSQL concurrency verification. This audit cannot establish the
absence of other defects.

---

## Findings at a glance

### Open & pending audits by remediation phase (16 items)

| Audit Phase | ID | Severity | Finding | Evidence |
|---|---|---|---|---|
| **Audit Phase 3 — Knowledge Base, Embeddings & CLI** | [AUDIT-008](#audit-008--retrieval-can-mix-incompatible-embedding-models) | Medium | Retrieval can mix incompatible embedding models | Code review |
| | [AUDIT-012](#audit-012--local-qwen-models-initialize-repeatedly-during-requests) | Medium | Local Qwen models initialize repeatedly during requests | Code review; no model benchmark |
| | [AUDIT-029](#audit-029--sync-pypdftext-extraction-blocks-event-loop-embedding-http-clients-lack-timeouts) | Medium | Sync `pypdf`/text extraction blocks event loop; embedding HTTP clients lack timeouts | Code review |
| | [AUDIT-030](#audit-030--blank-embedding_model-bypasses-fallback-in-adapters-windows-backslash-filenames) | Low | Blank `EMBEDDING_MODEL` bypasses fallback in adapters; Windows backslashes in names | Config/chunker reproduction |
| | [AUDIT-037](#audit-037--operator-kb-cli-appkb-loads-embeddings-eagerly-reads-unbounded-files-and-lacks-tests) | Medium | Operator KB CLI (`app.kb`) loads embeddings eagerly, reads unbounded files, and has zero tests | Code review and test inspection |
| | [AUDIT-039](#audit-039--utf-8-bom-ufeff-breaks-json-kb-uploads-and-skips-first-line-markdown-headings) | Low | UTF-8 BOM breaks `.json` KB uploads and skips first-line Markdown headings | Python chunker reproduction |
| **Audit Phase 4 — Runtime, Providers, Logging & Cleanup** | [AUDIT-034](#audit-034--non-openai-llm-adapters-omit-http-timeouts-and-max_retries0) | Medium | Non-OpenAI LLM adapters omit HTTP timeouts and `max_retries=0` | Code review and client inspection |
| | [AUDIT-028](#audit-028--anonymous-session-cleanup-holds-db-transactions-open-across-redis-calls) | Medium | Anonymous session cleanup holds DB transactions open across Redis calls | Cleanup loop transaction inspection |
| | [AUDIT-021](#audit-021--readiness-has-no-overall-deadline-or-separate-liveness-probe) | Medium | Readiness has no overall deadline or separate liveness probe | Health endpoint and client review |
| | [AUDIT-031](#audit-031--chat-rate-limits-charged-before-completed-replay-or-409-in-progress-checks) | Low | Chat rate limits charged before completed replay or `409` in-progress checks | `ChatService` flow review |
| **Audit Phase 5 — Verification Runners & Acceptance** | [AUDIT-032](#audit-032--phase-14-live-runner-expects-the-previous-schema) | Blocker | Phase 1–4 backend check expects the previous `20261203_03` schema | Runner and migrations compared |
| | [AUDIT-018](#audit-018--bootstrap-has-no-concurrent-postgresql-acceptance-test) | Verification | Bootstrap has no concurrent PostgreSQL acceptance test | Startup code and live runner review |
| | [AUDIT-041](#audit-041--existing-local-postgresql-volume-collation-version-mismatch-241-vs-236) | Low | Existing local PostgreSQL volume has an un-rebuilt collation-version mismatch (`2.41` vs `2.36`) | Live DB readiness check (2026-12-05 / 2026-12-09) |
| | [AUDIT-042](#audit-042--real-ai-provider-connectivity-and-generated-answer-quality-untested) | Verification | Real AI-provider connectivity and generated-answer quality remain untested | Phase 1–4 live verification boundary (2026-12-09) |
| **Audit Phase 6 — Production Deployment & Release** | [AUDIT-023](#audit-023--production-api-container-readiness-and-service-security) | Planned | Production API container, readiness, and service security | Master plan and Compose review |
| | [AUDIT-024](#audit-024--package-root-api-public-release-and-installation-guide) | Planned | Package-root API, public release, and installation guide | Manifest, exports, and master plan |

### Separated — fixed & implemented audits (26 items)

Eleven fixed items (`AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`,
`017`, `027`, `033`, `036`) still have `[ ] Live tests verified` unchecked;
`AUDIT-019`, `AUDIT-020`, `AUDIT-022`, `AUDIT-038`, and `AUDIT-040` are
settings-validation, dead-code, tooling, or documentation resolutions where
a live-stack service run does not apply.

| Area | ID | Severity | Finding | Impl / Verified / Live tests |
|---|---|---|---|---|
| **Auth, Sessions & Middleware** | [AUDIT-003](#audit-003--operator-login-lacks-throttling-and-blocks-during-bcrypt) | High | Operator login lacks throttling and blocks during bcrypt | Done / Done / Done |
| | [AUDIT-025](#audit-025--unthrottled-session-refresh--unbounded-anonymous-lifetime) | High | Unthrottled session refresh & unbounded anonymous lifetime | Done / Done / Done |
| | [AUDIT-011](#audit-011--unexpected-500-responses-lack-cors-headers) | Medium | Unexpected 500 responses lack CORS headers | Done / Done / Pending |
| | [AUDIT-016](#audit-016--openapi-advertises-a-different-validation-error-schema-from-the-api) | Medium | OpenAPI advertises a different validation error schema from the API | Done / Done / Done |
| | [AUDIT-017](#audit-017--conversation-metadata-and-other-json-routes-lack-dedicated-body-limits) | Medium | Conversation metadata and other JSON routes lack dedicated body limits | Done / Done / Pending |
| | [AUDIT-019](#audit-019--cors-settings-accept-wildcard-origins-with-credentials-enabled) | Medium | CORS settings accept wildcard origins with credentials enabled | Done / Done / N/A |
| | [AUDIT-038](#audit-038--settings-accepts-whitespace-only-secrets-required-strings-and-empty-allowed_origins) | Low | `Settings` accepts whitespace-only secrets, required strings, and empty `allowed_origins` | Done / Done / N/A |
| | [AUDIT-040](#audit-040--unused-get_installation_credential-dependency-remains-in-auth-dependencies) | Low | Unused `get_installation_credential` dependency remains in auth dependencies | Done / Done / N/A |
| | [AUDIT-020](#audit-020--fresh-dependency-installs-can-resolve-different-versions) | Medium | Fresh dependency installs can resolve different versions | Done / Done / N/A |
| **Runtime & Logging** | [AUDIT-027](#audit-027--configure_logging-json-formatting-and-credential-redaction-unused-at-runtime) | High | `configure_logging()` JSON formatting and credential redaction unused at runtime | Done / Done / Pending |
| **Chat Persistence & Context** | [AUDIT-005](#audit-005--partial-chat-writes-and-retries-duplicate-messages) | High | Failed chat requests leave partial history; retries duplicate messages | Done / Done / Done |
| | [AUDIT-006](#audit-006--database-connections-stay-held-during-ai-calls) | High | Database connections remain held during AI calls | Done / Done / Done |
| | [AUDIT-007](#audit-007--history-and-model-input-grow-without-bounds) | High | History and model input grow without bounds | Done / Done / Done |
| **Knowledge Base & Quotas** | [AUDIT-001](#audit-001--oversized-faq-entries-can-hang-the-api-worker) | High | Oversized FAQ entries can hang the API worker | Done / Done / Pending |
| | [AUDIT-002](#audit-002--unauthenticated-uploads-consume-resources-before-rejection) | High | Unauthenticated uploads consume resources before rejection | Done / Done / Pending |
| | [AUDIT-004](#audit-004--reindexing-can-overwrite-a-newer-document-update) | High | Reindexing can overwrite a concurrent document update | Done / Done / Done |
| | [AUDIT-009](#audit-009--concurrent-ingestion-can-exceed-knowledge-base-quotas) | Medium | Concurrent ingestion can exceed knowledge-base quotas | Done / Done / Done |
| | [AUDIT-026](#audit-026--concurrent-filename-conflicts-raise-unhandled-integrityerror) | Medium | Concurrent filename conflicts raise unhandled `IntegrityError` (`500`) | Done / Done / Done |
| **SDK & Widget Recovery** | [AUDIT-033](#audit-033--concurrent-apiclient-calls-share-an-unscoped-tokenupdate-slot) | High | Concurrent `ApiClient` calls share an unscoped `tokenUpdate` slot | Done / Done / Pending |
| | [AUDIT-035](#audit-035--demo-host-settings-normalization-route-matching-unused-tls-dep-and-container-node_modules) | Medium | Demo host settings, query/loopback matching, unused TLS dep, and container `node_modules` gaps | Done / Done / Done |
| | [AUDIT-036](#audit-036--chatbot-leaks-typeerror-on-blank-conversation_id-and-ignores-anonymous-scope-apiclient-omits-bot_idtoken-checks) | Medium | `Chatbot` leaks `TypeError` on blank `conversation_id`, ignores anonymous scope; `ApiClient` omits checks | Done / Done / Pending |
| | [AUDIT-010](#audit-010--sdk-token-provider-callbacks-can-wait-indefinitely) | Medium | SDK token-provider callbacks can wait indefinitely | Done / Done / Pending |
| | [AUDIT-013](#audit-013--authenticated-resumption-accepts-a-token-without-a-conversation-binding) | Medium | Authenticated resumption accepts a token without a conversation binding | Done / Done / Pending |
| | [AUDIT-014](#audit-014--end-chat-cannot-retry-after-a-transient-request-failure) | Medium | End chat cannot retry after a transient request failure | Done / Done / Pending |
| **Docs & Acceptance Tooling** | [AUDIT-015](#audit-015--the-live-test-guide-can-continue-after-a-prerequisite-or-check-fails) | Low | Live-test guide can continue after a prerequisite or check fails | Done / Done / Pending |
| | [AUDIT-022](#audit-022--historical-streaming-examples-conflict-with-the-v02-roadmap) | Doc | Historical streaming examples conflict with the v0.2 roadmap | Done / Done / N/A |

### Cross-reference from Technical Documentation Issues Report

The following cross-reference maps remaining items from the
[Technical Documentation Issues Report](../TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md):

| Original finding | Audit entry |
|---|---|
| 6 and 7 — Duplicate sends and partial writes | `AUDIT-005` |
| 10 — Streaming scope and examples | `AUDIT-022` |
| 11 — History and model context limits | `AUDIT-007` |
| 12 — Error contract | `AUDIT-016` |
| 13 — Request and metadata limits | `AUDIT-017` |
| 14 — Concurrent bootstrap verification | `AUDIT-018` |
| 15 — Explicit origins | `AUDIT-019` |
| 17 and 18 — Production startup and service isolation | `AUDIT-023` |
| 19 — Repeatable installs | `AUDIT-020` |
| 20 — Health and readiness | `AUDIT-021` |
| 21 — Package and release instructions | `AUDIT-024` |

Each finding tracks three progressive stages matching
[STATUS.md](../../agent-context/STATUS.md#tracked-work-items) and the
[master implementation plan](../../../MASTER_IMPLEMENTATION_PLAN.md)
(`Implemented` -> `Verified` via automated/focused checks -> `Live verified`
against real services where applicable). Checkboxes summarize recorded status;
[STATUS.md](../../agent-context/STATUS.md) remains the evidence log.

---

## Part 1 — Open & Pending Audits (Audit Phases 1–6)

## Audit Phase 1 — Security, Config & Boundaries

*(All Audit Phase 1 items were implemented and automated-verified on 2026-12-18 and moved to [Part 2](#resolved--auth-sessions--middleware): `AUDIT-016`, `AUDIT-017`, `AUDIT-019`, `AUDIT-038`, and `AUDIT-040`.)*

---

## Audit Phase 2 — SDK Client & Demo Host

*(All Audit Phase 2 items were implemented and automated-verified on 2026-12-18 and moved to [Part 2](#resolved--sdk--widget-recovery): `AUDIT-033`, `AUDIT-035`, and `AUDIT-036`.)*

---

## Audit Phase 3 — Knowledge Base, Embeddings & CLI

### AUDIT-008 — Retrieval can mix incompatible embedding models

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Open.

**Evidence and cause:** Documents store `embedding_model`, but query retrieval
does not verify model compatibility or filter by an active embedding version.
The query vector comes from the current provider settings. Switching models or
partially failing a reindex can leave documents encoded by different models.

**Impact:** Retrieval can silently return irrelevant or missing passages.
Having 1,024 dimensions in every vector is a shape requirement, not proof that
different models produce comparable vector spaces. This is a retrieval-quality
and grounding risk; no cross-bot disclosure was demonstrated.

**Likely solution:** Track an embedding configuration/version fingerprint that
includes the provider/model and relevant preprocessing, dimensions, and revision
where available. Require queries and indexed chunks to use a compatible active
version. At minimum, detect mismatches and return an explicit safe operational
error (or filter to compatible chunks until reindexed atomically). For model
migrations, build a new index version and switch atomically only when ready,
retaining the old working version until then.

**Regression checks:** Switch providers/models with unchanged dimensions;
simulate partial reindex failure; verify incompatible vectors are not silently
mixed; and test activation and rollback of an index version.

**Sources:** [knowledge_service.py](../../../backend/app/services/knowledge_service.py#L496),
[knowledge_repository.py](../../../backend/app/database/repositories/knowledge_repository.py#L177),
[knowledge.py model](../../../backend/app/models/knowledge.py#L56).

---

### AUDIT-012 — Local Qwen models initialize repeatedly during requests

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Open.

**Evidence and cause:** When no provider is supplied, retrieval creates one for
each request. `Qwen3LocalEmbeddingProvider.__init__()` synchronously constructs
`SentenceTransformer`; that initialization is not cached by the application.
Encoding is offloaded to a thread, but model construction is not.

**Impact:** Local-Qwen requests repeatedly perform expensive model construction
and block the event loop during initialization. Concurrent work can create
additional model instances and memory pressure. This follows from the wiring;
the review did not download a model or benchmark CPU/GPU behavior.

**Likely solution:** Manage a reusable model/provider per process and embedding
configuration through application lifecycle management or controlled lazy
initialization. Offload initialization, serialize concurrent first use, bound
inference concurrency, and define shutdown/configuration-change behavior.
Account for each API worker owning its own model when sizing deployments.

**Regression checks:** Substitute a fake encoder and assert repeated queries
reuse one instance, concurrent first requests load it only once, initialization
failure can recover, and lifecycle cleanup works. Keep routine tests offline;
benchmark an actual model only as a separately scoped acceptance activity.

**Sources:** [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py#L250),
[knowledge_service.py](../../../backend/app/services/knowledge_service.py#L512).

---

### AUDIT-029 — Sync `pypdf`/text extraction blocks event loop; embedding HTTP clients lack timeouts

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Open (Tier 2).

**Evidence and cause:** `parse_and_chunk_bytes()` (`pypdf.PdfReader`) executes
synchronously on the FastAPI async event loop, and OpenAI, Gemini, and
OpenAI-compatible embedding clients configure no HTTP request timeout,
`max_retries=0`, or overall ingestion deadline (nor do timeouts normalize
consistently to `502 AI_PROVIDER_ERROR`).

**Likely solution:** Offload parsing and chunking with `asyncio.to_thread()`
and configure explicit provider HTTP timeouts, `max_retries=0` / bounded
retries, overall ingestion deadlines, and timeout normalization to
`502 AI_PROVIDER_ERROR`.

**Sources.** [knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py#L110),
[embedding_provider.py](../../../backend/app/integrations/embedding_provider.py#L99-L248).

---

### AUDIT-030 — Blank `EMBEDDING_MODEL` bypasses fallback in adapters; Windows backslash filenames

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — config and chunker validation)*

**Severity:** Low. **Status:** Open (Tier 2).

**Evidence and cause:** While `_LazyEmbeddingProvider.model_name` now strips
whitespace before default fallback, `Settings.embedding_model`,
`OpenAICompatibleEmbeddingProvider`, and `Qwen3LocalEmbeddingProvider` still
accept whitespace-only strings (`""`), and `detect_source_format()`
(`Path(filename.strip()).name`) does not strip Windows `\` prefixes on Linux.

**Likely solution.** Normalize/strip `embedding_model` in `Settings` and
normalize `\` to `/` before extracting basename in `detect_source_format()`.

**Sources.** [config.py](../../../backend/app/core/config.py#L62),
[embedding_provider.py](../../../backend/app/integrations/embedding_provider.py#L198-L263),
[knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py#L91-L102).

---

### AUDIT-037 — Operator KB CLI (`app.kb`) loads embeddings eagerly, reads unbounded files, and lacks tests

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — CLI mocked/unit suite)*

**Severity:** Medium. **Status:** Open (identified at `761fe12`).

**Evidence and impact.**
1. [kb.py](../../../backend/app/kb.py#L75-L120) calls `create_embedding_provider(settings)`
   eagerly before checking file existence (`is_file()`), size limits
   (`kb_max_document_bytes`), `--metadata` validity, or `has_indexed_chunks`
   for `query` (unnecessarily loading `qwen3_local` models or failing when
   `EMBEDDING_PROVIDER` is unset).
2. Line 78 executes `args.file_path.read_bytes()`, loading arbitrarily large files
   into RAM before `parse_and_chunk_bytes` enforces `kb_max_document_bytes`
   (unlike bounded streaming in [`_read_bounded_upload`](../../../backend/app/api/v1/knowledge.py#L143)).
3. **Test gap:** `backend/app/kb.py` has zero unit or integration tests in
   `backend/tests/`.

**Likely solution.** Reuse a lazy `EmbeddingProvider` wrapper in `kb.py`, enforce
`is_file()` and a `max_bytes + 1` bounded file read plus metadata validation
before provider creation, and add `backend/tests/unit/test_kb.py` covering all
CLI subcommands, exit codes, and error cases.

**Sources.** [kb.py](../../../backend/app/kb.py#L75-L120),
[knowledge.py](../../../backend/app/api/v1/knowledge.py#L143).

---

### AUDIT-039 — UTF-8 BOM (`\ufeff`) breaks `.json` KB uploads and skips first-line Markdown headings

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — unit chunking validation)*

**Severity:** Low. **Status:** Open (identified at `761fe12`).

**Evidence and impact.** A Python chunker check showed
[parse_and_chunk_bytes()](../../../backend/app/services/knowledge_chunking.py#L130-L135)
decodes text uploads with `"utf-8"`, retaining `\ufeff`. Valid UTF-8-with-BOM
`.json` files fail `json.loads()` (`Invalid JSON document.`), and `.md` files
starting with `# Heading` miss `_MARKDOWN_HEADING_RE` (`chunk.metadata == {}`).

**Likely solution.** Decode UTF-8 text uploads with `"utf-8-sig"` and add BOM
unit tests in `test_knowledge_chunking.py`.

**Sources.** [knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py#L130-L135),
[knowledge_chunking.py headings](../../../backend/app/services/knowledge_chunking.py#L367-L370).

---

## Audit Phase 4 — Runtime, Providers, Logging & Cleanup

*(Note: `AUDIT-027` was fixed and verified in unit/integration tests on 2026-12-17 and moved to [Part 2](#resolved--runtime--logging).)*

### AUDIT-034 — Non-OpenAI LLM adapters omit HTTP timeouts and `max_retries=0`

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — mocked/unit client configuration check)*

**Severity:** Medium. **Status:** Open (identified at `761fe12`; separate from `AUDIT-029` embedding clients).

**Evidence and impact.** Unlike [OpenAIProvider](../../../backend/app/integrations/openai_provider.py#L19-L34)
(`timeout=90.0`, `max_retries=0`), [AnthropicProvider](../../../backend/app/integrations/anthropic_provider.py#L32),
[OpenRouterProvider](../../../backend/app/integrations/openrouter_provider.py#L32),
and [GeminiProvider](../../../backend/app/integrations/gemini_provider.py#L28)
configure neither explicit HTTP request timeouts nor `max_retries=0`.
`AsyncAnthropic` and `OpenRouterProvider`'s `AsyncOpenAI` default to
`max_retries=2` and a 600s read/write timeout, risking duplicate billable LLM
requests or exhausting `ChatService`'s 120s deadline instead of failing fast to
`502` and letting callers retry safely with `request_id`.

**Likely solution.** Configure `90.0s` HTTP timeouts and `max_retries=0`
across `AnthropicProvider`, `OpenRouterProvider`, and `GeminiProvider`
(`http_options`), updating constructor assertions in
[test_ai_provider.py](../../../backend/tests/unit/test_ai_provider.py#L100-L195).

**Sources.** [openai_provider.py](../../../backend/app/integrations/openai_provider.py#L19-L34),
[anthropic_provider.py](../../../backend/app/integrations/anthropic_provider.py#L32),
[openrouter_provider.py](../../../backend/app/integrations/openrouter_provider.py#L32),
[gemini_provider.py](../../../backend/app/integrations/gemini_provider.py#L28).

---

### AUDIT-028 — Anonymous session cleanup holds DB transactions open across Redis calls

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Open (Tier 2).

**Evidence and impact.** `cleanup_expired_anonymous_sessions()`
([auth_service.py](../../../backend/app/services/auth_service.py#L342-L402)) keeps
an implicit SQLAlchemy transaction open across `redis.get()` (`is_anonymous_session_active`)
checks during stale fallback loops and zero-row deletions.

**Likely solution.** Scope each DB query/deletion to short explicit
`async with session.begin():` blocks separate from Redis network I/O.

**Sources.** [auth_service.py](../../../backend/app/services/auth_service.py#L342-L402).

---

### AUDIT-021 — Readiness has no overall deadline or separate liveness probe

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Open.

**Evidence and impact.** `/api/v1/health` checks PostgreSQL and Redis in
parallel and returns `200` or `503`. Redis has socket timeouts, but the API does
not set an overall deadline for the two probes or expose a process-only liveness
check. A slow backing service can delay the response, and using this route for
liveness would misreport a backing-service outage as a container process failure.

**Likely solution.** Bound `/api/v1/health` readiness with an overall
`asyncio.timeout`, decide whether a separate `/live` process probe is needed for
Phase 8 hosting, and document probe roles.

**Regression checks.** Simulate a stalled DB/Redis check and assert bounded
`503`; confirm liveness responds during dependency outage if added.

**Sources.** [Health route](../../../backend/app/api/v1/health.py#L27-L61),
[Redis client timeouts](../../../backend/app/integrations/redis_client.py#L14-L18).

---

### AUDIT-031 — Chat rate limits charged before completed replay or `409` in-progress checks

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Low. **Status:** Open (Tier 2).

**Evidence and impact.** `ChatService.send_message()`
([chat_service.py](../../../backend/app/services/chat_service.py#L71-L101)) charges
`enforce_session_request_limits` before inspecting `ChatRequest` for completed
idempotent replays or `MESSAGE_IN_PROGRESS` (`409`) conflicts, counting safe
client retries against session and daily limits.

**Likely solution.** Decide and document retry-quota policy cleanly; if
completed replays / `409` conflicts should bypass quota consumption (or have
separate caps), adjust lookup/reservation ordering and `test_chat_service.py`.

**Sources.** [chat_service.py](../../../backend/app/services/chat_service.py#L71-L101).

---

## Audit Phase 5 — Verification Runners & Acceptance

### AUDIT-032 — Phase 1–4 live runner expects the previous schema

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Blocker for rerunning Phase 1–4 live suite. **Status:** Open.
Identified by source comparison on 2026-12-16. No new live run was performed
during the documentation review.

**Evidence and impact.** The [backend check](../../../backend/tests/live/phase_1_to_4.py#L182)
asserts `20261203_03` and seven public tables. The
[chat request migration](../../../backend/app/migrations/versions/20261211_04_add_chat_requests.py)
adds `chat_requests`, so `upgrade head` reaches `20261211_04` with seven
application tables plus `alembic_version`. Running `check` stops at the revision
assertion before executing headless SDK live tests. Phase 5 and 6 browser tests
use `serve` separately.

**Likely solution.** Compare the installed revision to the Alembic head and
check the expected application tables by name. Verify the revised runner with
disposable data using the [live guide](../../guides/phase-1-to-4-live-tests.md)
(keeping the [December 9 report](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
scoped to `20261203_03`).

**Sources.** [phase_1_to_4.py](../../../backend/tests/live/phase_1_to_4.py#L182-L185),
[20261211_04_add_chat_requests.py](../../../backend/app/migrations/versions/20261211_04_add_chat_requests.py).

---

### AUDIT-018 — Bootstrap has no concurrent PostgreSQL acceptance test

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Verification gap. **Status:** Verification pending.

**Evidence and impact.** `startup_service()` uses stable UUIDs and PostgreSQL
conflict handling for the operator and default bot. The live runner bootstraps
twice in sequence and verifies one user and one bot, establishing repeatability
for that sequence. The outcome of overlapping startup on an empty database
has not been independently verified.

**Verification.** Start multiple bootstrap attempts against a fresh disposable
PostgreSQL database. Check that each succeeds and that exactly one operator
owns exactly one default bot when all attempts finish.

**Sources.** [Startup service](../../../backend/app/services/startup_service.py#L50),
[Live bootstrap check](../../../backend/tests/live/phase_1_to_4.py#L166).

---

### AUDIT-041 — Existing local PostgreSQL volume collation-version mismatch (`2.41` vs `2.36`)

- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Low (local infrastructure maintenance). **Status:** Open (surfaced
in `STATUS.md` on 2026-12-05/12-09 and preserved in
[PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L93-L96)).

**Evidence and impact.** The persistent local Docker `chatbot` PostgreSQL volume
reports stored collation version `2.41` while the active `pgvector/pgvector:pg16`
container OS image provides glibc library version `2.36`. Existing database
collation metadata and text indexes have not been rebuilt or altered (acceptance
runs isolated fresh disposable databases from `template0` so they do not inherit
the mismatch). Running queries or upgrades against the persistent local `chatbot`
volume continues to emit PostgreSQL collation warnings and risks stale index
ordering until refreshed.

**Likely solution.** Rebuild dependent indexes and refresh the collation metadata
on the persistent local database (`REINDEX DATABASE chatbot;` followed by
`ALTER DATABASE chatbot REFRESH COLLATION VERSION;`), or recreate the local
Docker Compose PostgreSQL volume before Phase 7/8 live-stack testing when data
preservation is not needed.

**Sources.** [December 9 verification report](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L93-L96),
[Phase 4.4 database checks](../../agent-context/STATUS.md#p44-sdk-chatbot-client-001--implement-headless-chatbot-client),
[Live acceptance guide](../../guides/phase-1-to-4-live-tests.md#L259-L261).

---

### AUDIT-042 — Real AI-provider connectivity and generated-answer quality untested

- [ ] Implemented *(N/A — external live smoke verification)*
- [ ] Verified (automated / focused checks) *(N/A — routine tests intentionally mock external providers)*
- [ ] Live tests verified

**Severity:** Verification gap. **Status:** Open (recorded in
[PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L12-L13)).

**Evidence and impact.** Consolidated Phase 1–4 acceptance and subsequent Phase
5–6 local live checks replaced LLM and embedding provider boundaries with
deterministic test doubles (or `DEMO_REPLIES=true` sample replies). While
intentional for routine offline/CI test isolation, real external vendor HTTP
connectivity, live SDK wire/response parsing (`OpenAIProvider`,
`GeminiProvider`, `AnthropicProvider`, `OpenRouterProvider`, and configured
embedding providers), and end-to-end grounded answer quality have not yet been
verified against live provider endpoints. *(Distinct from `AUDIT-012`, which
covers local `Qwen3` model caching/benchmarking.)*

**Likely solution.** Prior to Phase 8 production release, perform one explicitly
authorized bounded live smoke run using real provider credentials on disposable
data: ingest sample knowledge chunks, run vector retrieval + chat generation,
verify grounded answers and clean client shutdown (`aclose()`), and confirm
error/no-match behavior.

**Sources.** [December 9 verification report summary](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L12-L13),
[December 9 verification boundaries](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L33-L36),
[WORKFLOW.md](../../agent-context/WORKFLOW.md#L53-L59).

---

## Audit Phase 6 — Production Deployment & Release

### AUDIT-023 — Production API container, readiness, and service security

- [x] Verified the local API image and Compose startup in `LOCAL-API-001` and `LOCAL-DEMO-001`.
- [ ] Implemented for production
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Planned (Master Plan Phase 8.1). **Status:** Local API and demo
images verified (`LOCAL-API-001` / `LOCAL-DEMO-001`); production deployment remains
in Phase 8.

**Details.** The [multi-stage image](../../../backend/Dockerfile) runs non-root,
and [Compose](../../../docker-compose.yml) waits for PostgreSQL and Redis,
runs Alembic migrations, and starts FastAPI with health checks on loopback ports
using development credentials. The optional demo waits for API health.
Production rollout still requires managed PostgreSQL/Redis, secrets-manager
configuration, TLS/network isolation, deploy migrations, and readiness checks in
the target environment.

**Sources.** [backend/Dockerfile](../../../backend/Dockerfile),
[docker-compose.yml](../../../docker-compose.yml),
[Local setup](../../guides/local-development-commands.md),
[Phase 8.1](../../../MASTER_IMPLEMENTATION_PLAN.md#L1042).

---

### AUDIT-024 — Package-root API, public release, and installation guide

- [ ] Implemented for public release *(Phase 8 package configuration and installation guide pending)*
- [x] Verified the [Phase 6.1 exports](../../agent-context/STATUS.md#p61-sdk-exports-001--export-the-public-sdk-api)
  and [Phase 6.2 build](../../agent-context/STATUS.md#p62-sdk-build-001--build-and-verify-the-sdk-package)
  with automated package checks.
- [x] Verified the [Phase 6.3 local demo](../../agent-context/STATUS.md#p63-demo-001--run-the-public-sdk-against-a-local-backend)
  with the private package.
- [ ] Live tests verified *(registry release pending Phase 8)*

**Severity:** Planned (Master Plan Phases 6 and 8). **Status:** Phases 6.1–6.3
locally verified. The [demo](../../../demo/src/main.ts) imports the private
package root. Public release remains in Phase 8.

**Details.** `@chatbot-platform/sdk` exports `Chatbot`, `ApiClient`, and shared
types from `sdk/src/index.ts`. A clean consumer installed the packed SDK and
verified ESM and CommonJS imports, NodeNext declarations, and private deep
imports. Phase 8 covers public package configuration, publishing (`npm publish`),
installation documentation, `v0.1.0` tagging, and registry verification.

**Sources.** [Package manifest](../../../sdk/package.json),
[Package exports](../../../sdk/src/index.ts),
[Phase 6.1](../../../MASTER_IMPLEMENTATION_PLAN.md#61-package-exports-indexts),
[Phase 6.2](../../../MASTER_IMPLEMENTATION_PLAN.md#62-sdk-build),
[Phase 6.3](../../../MASTER_IMPLEMENTATION_PLAN.md#63-demo-application),
[Phase 8.2](../../../MASTER_IMPLEMENTATION_PLAN.md#L1051).

---

## Part 2 — Fixed & Implemented Audits (Separated)

> [!NOTE]
> The items below are already **Implemented** and **Verified** in automated/focused suites across Phases 1–6 / `PRE-DEMO-001` / post-6.3 remediations. Each entry preserves its three checkboxes so any pending live-stack acceptance runs (`AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`, `017`, `027`, `033`) remain visible (`AUDIT-019`, `020`, `022` are `N/A` for separate live-stack runs).

### Resolved — Runtime & Logging

#### AUDIT-027 — `configure_logging()` JSON formatting and credential redaction unused at runtime

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** High. **Status:** Fixed on 2026-12-17.

**Evidence & fix:** Added `configure_runtime_logging()` and optional `stream`
selection in [logging.py](../../../backend/app/core/logging.py), cleared
Uvicorn's non-propagating plain handlers (`uvicorn`, `uvicorn.error`,
`uvicorn.access`) and re-enabled disabled loggers so server access/error logs
flow through `JsonFormatter` with `request_id` correlation and
`redact_sensitive_text()`. Wired `configure_runtime_logging()` into
[main.py](../../../backend/app/main.py) (`create_app()` and FastAPI `"startup"`
hook), [__main__.py](../../../backend/app/__main__.py) (`run_server()`), and
[kb.py](../../../backend/app/kb.py) (`main()` logging to `stderr` + sanitized CLI
errors), while keeping `env.py` `fileConfig(..., disable_existing_loggers=False)`
and preserving pytest `caplog`/`capsys` logger isolation.

**Sources:** [logging.py](../../../backend/app/core/logging.py),
[main.py](../../../backend/app/main.py),
[__main__.py](../../../backend/app/__main__.py),
[kb.py](../../../backend/app/kb.py),
[env.py](../../../backend/app/migrations/env.py#L15-L16),
[test_logging.py](../../../backend/tests/unit/test_logging.py),
[test_main.py](../../../backend/tests/integration/test_main.py).

---

### Resolved — Auth, Sessions & Middleware

#### AUDIT-003 — Operator login lacks throttling and blocks during bcrypt

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(Redis `_LOGIN_SCRIPT` verified against `redis:7` on 2026-12-15)*

**Severity:** High. **Status:** Fixed on 2026-12-15.

**Evidence & fix:** `/auth/login` previously had no login throttling and called
synchronous `verify_password()` directly on the async event loop. Login now
enforces three atomic Redis counters (`_LOGIN_SCRIPT`) before lookup and offloads
bcrypt verification off the event loop via worker threads while preserving
generic error responses and secret-free logs.

**Sources:** [auth.py](../../../backend/app/api/v1/auth.py#L48),
[auth_service.py](../../../backend/app/services/auth_service.py#L145),
[rate_limit_service.py](../../../backend/app/services/rate_limit_service.py#L50),
[security.py](../../../backend/app/core/security.py#L41).

---

#### AUDIT-025 — Unthrottled session refresh & unbounded anonymous lifetime

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(Redis `_REFRESH_SESSION_SCRIPT` verified against `redis:7` on 2026-12-15)*

**Severity:** High. **Status:** Fixed on 2026-12-15 (`PRE-DEMO-001`).

**Evidence & fix:** `POST /api/v1/auth/session_token/refresh` now enforces
`get_rate_limited_session_claims`, and anonymous sessions cap renewals against an
immutable UTC deadline (`ANONYMOUS_MAX_LIFETIME_SECONDS`, default `86400`,
minimum `900`) enforced atomically in Lua `_REFRESH_SESSION_SCRIPT`.

**Sources:** [auth.py](../../../backend/app/api/v1/auth.py#L132),
[auth_service.py](../../../backend/app/services/auth_service.py#L43-L59),
[config.py](../../../backend/app/core/config.py#L48).

---

#### AUDIT-011 — Unexpected 500 responses lack CORS headers

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

**Evidence & fix:** Originally `CORSMiddleware` sat inside FastAPI's outer
exception handler, omitting `Access-Control-Allow-Origin` on unhandled 500s.
Wrapped the full ASGI stack with `RequestIDMiddleware` and `CORSMiddleware` in
`_ChatbotAPI.build_middleware_stack()`, exposing `X-Request-ID` to configured
allowed origins.

**Sources:** [main.py](../../../backend/app/main.py#L22-L38),
[errors.py](../../../backend/app/core/errors.py#L124).

---

#### AUDIT-017 — Conversation metadata and other JSON routes lack dedicated body limits

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed on 2026-12-18 (pre-Phase 7 remediation of Phase 7.5 security scope).

**Evidence & fix:** Generalized `ChatRequestBodySizeLimitMiddleware` into
`RequestBodySizeLimitMiddleware` (`DEFAULT_REQUEST_BODY_LIMIT_BYTES = 64 * 1024`,
retaining backward-compatible aliases) in
[middleware.py](../../../backend/app/core/middleware.py) and registered it in
[main.py](../../../backend/app/main.py). The middleware bounds non-upload HTTP
requests (including `/api/v1/auth/login`, `/api/v1/auth/session_token`,
`POST /api/v1/conversations`, `POST /api/v1/conversations/{id}/messages`, and
`POST /api/v1/bots/{id}/knowledge/reindex`), returning normalized
`413 INVALID_REQUEST` via `_error_response()` with `X-Request-ID` and CORS headers
on oversized `Content-Length` headers and `HTTPException(413)` on
streamed/chunked overflow, while exempting multipart KB uploads
(`POST /api/v1/bots/{bot_id}/knowledge/documents` and
`PUT /api/v1/bots/{bot_id}/knowledge/documents/{document_id}`) so pre-parse
operator auth and bounded upload streaming remain intact. Added iterative depth
(`MAX_CONVERSATION_METADATA_DEPTH = 5`), compact UTF-8 size
(`MAX_CONVERSATION_METADATA_BYTES = 4_096`), string-key, and `allow_nan=False`
validation in [conversation.py](../../../backend/app/schemas/conversation.py).

**Sources:** [middleware.py](../../../backend/app/core/middleware.py),
[main.py](../../../backend/app/main.py),
[conversation.py](../../../backend/app/schemas/conversation.py),
[test_main.py](../../../backend/tests/integration/test_main.py),
[test_conversations_api.py](../../../backend/tests/integration/test_conversations_api.py).

---

#### AUDIT-019 — CORS settings accept wildcard origins with credentials enabled

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — settings validation)*

**Severity:** Medium. **Status:** Fixed on 2026-12-18 (pre-Phase 7 remediation of Phase 7.5 security scope).

**Evidence & fix:** Added `validate_explicit_cors_origins` in
[config.py](../../../backend/app/core/config.py) to trim configured
`Settings.allowed_origins` entries and reject blank strings, wildcards (`*`),
non-`http(s)` schemes, missing host/netloc, userinfo, paths, queries, and
fragments via `urllib.parse.urlsplit`. Empty `allowed_origins` (`[]`) and
general whitespace-only settings fields were subsequently resolved under
`AUDIT-038`.

**Sources:** [config.py](../../../backend/app/core/config.py),
[main.py](../../../backend/app/main.py),
[test_config.py](../../../backend/tests/unit/test_config.py).

---

#### AUDIT-038 — `Settings` accepts whitespace-only secrets, required strings, and empty `allowed_origins`

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — settings validation)*

**Severity:** Low. **Status:** Fixed on 2026-12-18 (pre-Phase 7 Audit Phase 1 remediation).

**Evidence & fix:** Updated [Settings](../../../backend/app/core/config.py) to:
1. Require a non-empty `allowed_origins` list in `validate_explicit_cors_origins`.
2. Reject whitespace-only values, leading/trailing whitespace, and `\r`/`\n` line
   breaks across `SecretStr` secrets/API keys (`jwt_secret`,
   `session_token_secret`, `installation_api_key`,
   `installation_api_key_previous`, `operator_bootstrap_password`,
   `openai_api_key`, `gemini_api_key`, `anthropic_api_key`,
   `openrouter_api_key`, `embedding_api_key`) and connection URLs
   (`database_url`, `redis_url`, `embedding_base_url`), while still allowing
   edge-clean passphrases with internal spaces.
3. Trim outer whitespace and reject whitespace-only values across
   `default_bot_name`, `default_bot_model`, `default_bot_system_prompt`, and
   optional LLM model fields (`openai_model`, `gemini_model`,
   `anthropic_model`, `openrouter_model`), rejecting line breaks everywhere
   except internal newlines inside `default_bot_system_prompt` (`embedding_model`
   remains tracked in `AUDIT-030`).
4. Enable `hide_input_in_errors=True` in `SettingsConfigDict` so Pydantic
   `ValidationError` output never echoes rejected secrets or database URLs.

Added focused unit tests in [test_config.py](../../../backend/tests/unit/test_config.py).

**Sources:** [config.py](../../../backend/app/core/config.py),
[test_config.py](../../../backend/tests/unit/test_config.py).

---

#### AUDIT-040 — Unused `get_installation_credential` dependency remains in auth dependencies

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — dead code / test cleanup)*

**Severity:** Low. **Status:** Fixed on 2026-12-18 (pre-Phase 7 Audit Phase 1 remediation).

**Evidence & fix:** Removed the unused `get_installation_credential` function
from [dependencies.py](../../../backend/app/api/dependencies.py) and its two
isolated unit tests from
[test_auth_dependencies.py](../../../backend/tests/unit/test_auth_dependencies.py),
while extending `test_session_token_caller_accepts_installation_key_or_platform_jwt`
to cover `installation_api_key_previous` rotation and rejected non-ASCII keys.

**Sources:** [dependencies.py](../../../backend/app/api/dependencies.py),
[test_auth_dependencies.py](../../../backend/tests/unit/test_auth_dependencies.py).

---

#### AUDIT-016 — OpenAPI advertises a different validation error schema from the API

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on Docker Compose `sdk-api-1` at `/openapi.json` and live `422`/`401` routes on 2026-12-18)*

**Severity:** Medium. **Status:** Fixed and live-verified on 2026-12-18 (pre-Phase 7 Audit Phase 1 remediation).

**Evidence & fix:**
1. Added `configure_openapi_error_responses()` and
   `_replace_validation_error_refs()` in
   [errors.py](../../../backend/app/core/errors.py), wired from
   `register_exception_handlers()`, so generated OpenAPI schemas emit
   `ErrorResponse` / `ErrorDetail` and point all `422` validation responses
   across endpoints to `#/components/schemas/ErrorResponse` while dropping unused
   `HTTPValidationError` / `ValidationError` schemas.
2. Documented the normalized `ErrorResponse` schema, `X-Request-ID` correlation
   and CORS/preserved headers, HTTP status mappings, and all 13 shared
   `ChatbotErrorCode` values across backend and SDK in
   [api-error-contract.md](../../guides/api-error-contract.md) (linked from
   [README.md](../../../README.md#api-endpoints-overview) and
   [project-structure.md](../../../project-structure.md)).
3. Added regression checks in
   [test_errors.py](../../../backend/tests/integration/test_errors.py) comparing
   generated OpenAPI `422` schemas against runtime validation, authentication,
   conflict, and provider failures and verifying exact parity across all 13
   `ChatbotErrorCode` declarations in Python and `sdk/src/`.

**Sources:** [errors.py](../../../backend/app/core/errors.py),
[common.py](../../../backend/app/schemas/common.py),
[test_errors.py](../../../backend/tests/integration/test_errors.py),
[api-error-contract.md](../../guides/api-error-contract.md),
[types.ts](../../../sdk/src/types.ts).

---

#### AUDIT-020 — Fresh dependency installs can resolve different versions

- [x] Implemented
- [x] Verified (automated / focused checks) *(reproducible clean Linux/Windows/SDK/demo installs passed)*
- [ ] Live tests verified *(N/A — install and CI reproducibility task)*

**Severity:** Medium. **Status:** Resolved on 2026-12-13.

**Resolution:** Added `sdk/package-lock.json`, `demo/package-lock.json`, and
universal `backend/constraints.txt`, consumed by CI across Python 3.12 Linux,
Python 3.13 Windows, and Node 24. Two clean installs matched for each npm
package and backend environment
([Dependency verification](../../agent-context/STATUS.md#audit-020--make-repository-dependency-installs-reproducible)).

**Sources.** [Backend manifest](../../../backend/pyproject.toml#L5),
[SDK manifest](../../../sdk/package.json),
[CI workflow](../../../.github/workflows/ci.yml).

---

### Resolved — Chat Persistence, Concurrency & Context Bounds

#### AUDIT-005 — Partial chat writes and retries duplicate messages

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable PostgreSQL 16 on 2026-12-11 and 2026-12-15)*

**Severity:** High. **Status:** Fixed on 2026-12-11.
**Previously documented debt:** Yes.

**Current behavior:** Conversation-scoped `request_id` leases (`ChatRequest`)
reserve attempts, replay completed message pairs, return
`409 MESSAGE_IN_PROGRESS` or `409 IDEMPOTENCY_CONFLICT` with `Retry-After`,
commit user and assistant messages atomically in one transaction, release failed
leases, and expire stale crashed leases after 180 seconds. Apply migration
`20261211_04` before running the updated backend.

**Sources:** [chat_service.py](../../../backend/app/services/chat_service.py#L67),
[conversation_service.py](../../../backend/app/services/conversation_service.py#L166),
[message.py](../../../backend/app/models/message.py).

---

#### AUDIT-006 — Database connections stay held during AI calls

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(Linux suite on disposable PostgreSQL 16 on 2026-12-12)*

**Severity:** High under load. **Status:** Fixed on 2026-12-12.

**Evidence & fix:** Chat reads history and searches the knowledge base in short
transactions. Query embedding and reply generation run after the relevant
connection is returned to the pool within a 120-second chat budget (30s retrieval
budget, 90s OpenAI HTTP timeout with `max_retries=0`), before rechecking session
activity, conversation access, and the request lease in a short transaction to
save the message pair. *(Other LLM adapters are tracked in `AUDIT-034`.)*

**Sources:** [conversation_service.py](../../../backend/app/services/conversation_service.py#L167),
[chat_service.py](../../../backend/app/services/chat_service.py#L76),
[session.py](../../../backend/app/database/session.py#L19),
[openai_provider.py](../../../backend/app/integrations/openai_provider.py).

---

#### AUDIT-007 — History and model input grow without bounds

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(PostgreSQL `(created_at, id)` cursor SQL verified on 2026-12-15)*

**Severity:** High for long conversations. **Status:** Fixed.
**Previously documented debt:** Yes.

**Evidence & fix:** History browsing uses an exclusive `(created_at, id)` cursor.
Chat generation reads up to 40 recent persisted rows and trims older turns to a
bounded character budget while preserving instructions and retrieved knowledge.

**Sources:** [message_repository.py](../../../backend/app/database/repositories/message_repository.py#L49),
[chat_service.py](../../../backend/app/services/chat_service.py#L35),
[llm_service.py](../../../backend/app/services/llm_service.py).

---

### Resolved — Knowledge Base & Quotas

#### AUDIT-001 — Oversized FAQ entries can hang the API worker

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** High. **Status:** Fixed. Long FAQ answers split with strict forward
progress and zero overlap.

**Evidence & fix:** `_chunk_qa_pairs()` called `_split_oversized_block(..., overlap_chars=0)`,
which previously moved the offset backward (`[0, 0, 0, 0]`). Updated offset step
(`start = max(start + 1, end - max(0, overlap_chars))`) to guarantee strict
forward progress and bounded chunking.

**Sources:** [knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py#L453),
[knowledge_chunking.py splitter](../../../backend/app/services/knowledge_chunking.py#L557-L573).

---

#### AUDIT-002 — Unauthenticated uploads consume resources before rejection

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** High. **Status:** Fixed. Operator authentication precedes parsing.
Both declared and streamed multipart sizes are bounded.

**Evidence & fix:** FastAPI previously spooled multipart uploads before route auth
ran. Upload/replace routes now authenticate via `Depends(get_operator_user)`
first and parse via `_read_bounded_upload()`, bounding declared and streamed
bytes (`kb_max_document_bytes + 64 KiB`), `max_files=1`, `max_fields=1`, and
`max_part_size`.

**Sources:** [knowledge.py](../../../backend/app/api/v1/knowledge.py#L112-L150).

---

#### AUDIT-004 — Reindexing can overwrite a newer document update

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified against live PostgreSQL `pgvector` races on 2026-12-15)*

**Severity:** High. **Status:** Fixed on 2026-12-15. Reindex skips changed and
deleted snapshots under the bot lock; verified against concurrent PostgreSQL
updates and deletions.

**Evidence & fix:** `reindex_bot()` now locks the bot row (`_lock_bot()`) in
independent per-document write transactions and verifies
`target.updated_at == version` and `target.content_sha256 == sha256`, skipping
changed or deleted documents.

**Source:** [knowledge_service.py](../../../backend/app/services/knowledge_service.py#L473-L505).

---

#### AUDIT-009 — Concurrent ingestion can exceed knowledge-base quotas

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified against live PostgreSQL `FOR UPDATE` quota races on 2026-12-15)*

**Severity:** Medium. **Status:** Fixed on 2026-12-15.

**Evidence & fix:** Embeddings run outside DB transactions, and all knowledge
write paths acquire `_lock_bot()` (`SELECT ... FOR UPDATE`) before rechecking
document and chunk limits and committing atomically.

**Source:** [knowledge_service.py](../../../backend/app/services/knowledge_service.py#L73-L80).

---

#### AUDIT-026 — Concurrent filename conflicts raise unhandled `IntegrityError`

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified against live PostgreSQL on 2026-12-15)*

**Severity:** Medium. **Status:** Fixed on 2026-12-15 (`PRE-DEMO-001`).

**Evidence & fix:** Locked duplicate create/rename filename checks under
`_lock_bot()` and translated `uq_knowledge_documents_bot_filename`
`IntegrityError` into `KnowledgeDocumentConflictError` (`409`).

**Sources:** [knowledge_service.py](../../../backend/app/services/knowledge_service.py#L82-L85),
[knowledge_service.py conflict handling](../../../backend/app/services/knowledge_service.py#L271-L289).

---

### Resolved — SDK & Widget Recovery

#### AUDIT-033 — Concurrent `ApiClient` calls share an unscoped `tokenUpdate` slot

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(covered by mocked Vitest concurrency harness; live stack re-check pending)*

**Severity:** High. **Status:** Fixed on 2026-12-17.

**Evidence & fix:** Removed the unused write-only `this.conversationId` field
from `ApiClient` and replaced the unscoped `tokenUpdate` promise with a typed
`TokenUpdateTask` tracking `{ kind: "refresh" | "replace", targetConversationId, promise }`.
`ensureFreshToken()` and `replaceAuthenticatedToken()` return the resolved token
string directly to callers, only coalesce updates with identical `kind` and
`targetConversationId`, wait cleanly before re-evaluating incompatible in-flight
updates, and check `tokenScopeMatches()` so concurrent `getMessages("conv-A")` /
`createConversation()` / `renewAuthenticatedSession("conv-A")` calls and `401`
retries isolate conversation-bound tokens from unbound tokens.

**Sources:** [transport.ts](../../../sdk/src/transport.ts),
[transport.test.ts](../../../sdk/tests/transport.test.ts),
[index.ts](../../../sdk/src/index.ts#L2).

---

#### AUDIT-036 — `Chatbot` leaks `TypeError` on blank `conversation_id` and ignores anonymous scope; `ApiClient` omits `bot_id`/`token` checks

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(covered in Phase 7 browser checks)*

**Severity:** Medium. **Status:** Fixed and automated-verified on 2026-12-18 (pre-Phase 7 Audit Phase 2 remediation).

**Evidence & fix:**
1. Updated [Chatbot](../../../sdk/src/client.ts) to trim and validate
   `endpoint`, `bot_id`, `token`, and `conversation_id` upfront, throwing
   typed `ChatbotError("INVALID_REQUEST")` on blank `conversation_id` or when
   `conversation_id` is passed with an anonymous SDK token, trimming padded
   IDs before token-scope comparison, and trimming `token_provider` responses.
2. Updated [ApiClient](../../../sdk/src/transport.ts) to trim and reject
   blank `bot_id` and `token` in the constructor with `INVALID_REQUEST`, and to
   trim replacement tokens in `obtainReplacementToken()`.
3. Added Vitest coverage in [client.test.ts](../../../sdk/tests/client.test.ts)
   and [transport.test.ts](../../../sdk/tests/transport.test.ts).

**Sources:** [client.ts](../../../sdk/src/client.ts),
[transport.ts](../../../sdk/src/transport.ts),
[client.test.ts](../../../sdk/tests/client.test.ts),
[transport.test.ts](../../../sdk/tests/transport.test.ts).

---

#### AUDIT-035 — Demo host settings normalization, route matching, unused TLS dep, and container `node_modules`

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified via Docker Compose `demo` build, runtime container filesystem check, `/demo/session?v=1`, and headless Chrome on both loopback origins on 2026-12-18)*

**Severity:** Medium. **Status:** Fixed and live-verified on 2026-12-18 (`LOCAL-DEMO-001` Compose rebuild & Audit Phase 2).

**Evidence & fix:**
1. Added `firstNonEmptySetting()` and `resolveSessionConfig()` in
   [vite.config.mjs](../../../demo/vite.config.mjs) and `nonEmptyTrimmed()` in
   [session.mjs](../../../demo/server/session.mjs) to trim configured values,
   coerce blank/whitespace overrides (`DEMO_BOT_ID=""`, `DEMO_API_ENDPOINT=""`,
   `" " * 32`, newline-terminated secrets) cleanly to unset/defaults or `503`,
   and validate `DEMO_BOT_ID` as a UUID.
2. Updated [session.mjs](../../../demo/server/session.mjs) pathname matching via
   `new URL(..., "http://localhost").pathname` (`/demo/session` including query
   strings) and aligned loopback `hosts`/`origin` checks for `localhost`,
   `127.0.0.1`, `[::1]`, `http:`, and `https:`.
3. Removed unused `@vitejs/plugin-basic-ssl` from
   [demo/package.json](../../../demo/package.json) and
   [demo/package-lock.json](../../../demo/package-lock.json), placed `vite` in
   `dependencies` for `vite preview`, and updated
   [demo/Dockerfile](../../../demo/Dockerfile) to run
   `npm --prefix demo prune --omit=dev` and remove the build-only
   `/workspace/demo/node_modules/@chatbot-platform/sdk` symlink before copying
   `node_modules` to the runtime stage.
4. Added unit and Compose-packaging tests in
   [session.test.mjs](../../../demo/tests/session.test.mjs) and
   [test_local_compose.py](../../../backend/tests/integration/test_local_compose.py).

**Sources:** [vite.config.mjs](../../../demo/vite.config.mjs),
[session.mjs](../../../demo/server/session.mjs),
[demo/package.json](../../../demo/package.json),
[demo/package-lock.json](../../../demo/package-lock.json),
[demo/Dockerfile](../../../demo/Dockerfile),
[session.test.mjs](../../../demo/tests/session.test.mjs),
[test_local_compose.py](../../../backend/tests/integration/test_local_compose.py).

---

#### AUDIT-010 — SDK token-provider callbacks can wait indefinitely

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

**Evidence & fix:** The SDK now applies `request_timeout_ms` to each host
`token_provider()` acquisition as well as each HTTP request. Timed-out callbacks
convert to typed errors, release the shared renewal state, and discard late
results from abandoned attempts.

**Source:** [transport.ts](../../../sdk/src/transport.ts#L310-L337).

---

#### AUDIT-013 — Authenticated resumption accepts a token without a conversation binding

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

**Evidence & fix:** Replacement tokens for a resumed conversation must carry the
matching `conversation_id` claim
(`(replacementClaims.conversation_id ?? undefined) !== targetConversationId`),
while creating or resetting conversations retains the unbound flow.

**Sources.** [transport.ts](../../../sdk/src/transport.ts#L172-L174),
[client.ts](../../../sdk/src/client.ts#L46),
[authenticated resumption contract](../../../MASTER_IMPLEMENTATION_PLAN.md#L290).

---

#### AUDIT-014 — End chat cannot retry after a transient request failure

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed in Phase 5.4 on 2026-12-12.

**Evidence & fix:** `end_session()` now shares an in-flight `DELETE` request
and retains its successful result, clearing the cached promise on rejection so
the widget can retry revocation with the same SDK token while keeping local
state ended ([Phase 5.4 verification](../../agent-context/STATUS.md#p54-sdk-widget-feedback-001--add-loading-error-retry-and-end-chat-controls)).

**Sources.** [client.ts](../../../sdk/src/client.ts#L192),
[anonymous session lifecycle](../../../MASTER_IMPLEMENTATION_PLAN.md#L262).

---

### Resolved — Docs & Acceptance Tooling

#### AUDIT-015 — The live-test guide can continue after a prerequisite or check fails

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(stubbed failure checks passed; full live guide run not repeated since edit)*

**Severity:** Low. **Status:** Resolved on 2026-12-13.

**Resolution.** Each PowerShell 7.4+ block now stops on a failed native
command (`$PSNativeCommandUseErrorActionPreference = $true` and explicit exit
checks with `finally` cleanup). Failure injection verified execution stops at
failing setup, backend, SDK, and browser commands.

**Sources.** [Live-test guide](../../guides/phase-1-to-4-live-tests.md#L57),
[README status](../../../README.md#L10),
[Phase 4 checklist](../../../MASTER_IMPLEMENTATION_PLAN.md#L651).

---

#### AUDIT-022 — Historical streaming examples conflict with the v0.2 roadmap

- [x] Marked the historical route and example as v0.2 proposals.
- [x] Verified against the current API contract and roadmap. No runtime change.

**Status:** Resolved in documentation on 2026-12-16 (`DOC-SYNC-001`).

**Resolution:** Historical [route list](../../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md#9-api-design)
and [example](../../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md#stream-a-response)
now mark streaming as future work. The
[current contract](../../../MASTER_IMPLEMENTATION_PLAN.md#api-contract) returns a
complete pair, and SSE remains on the
[v0.2 roadmap](../../../MASTER_IMPLEMENTATION_PLAN.md#future-roadmap).

---

## Historical Verification & Suggested Sequence

### Verification recorded during the original audit (`c4b8eed`) & Dec 9 follow-up

These results came from the original review commit (`c4b8eed`) and the follow-up
verification passes (`5a321cb` / `92e62d4`). Creating or updating this note did
not rerun the application test suites.

| Check | Observed result |
|---|---|
| SDK `vitest run` (`c4b8eed`) | 23 tests passed across 2 files |
| SDK `tsc --noEmit` | Passed |
| SDK `tsup` | ESM, CJS, source maps, and declaration output built successfully |
| Backend `python -m pytest -q` (Windows) | 212 passed; 1 failed because Windows Application Control blocked the PostgreSQL driver DLL |
| Focused Windows retry outside sandbox | Same Psycopg DLL restriction; elevated Windows retry also hit two pytest temporary-directory permission errors ([Dec 9 report](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L87-L91)) |
| Backend `python -m ruff check app tests` | Passed |
| Backend `python -m mypy app` (Windows) | Could not start because Application Control blocked a required DLL |
| `git diff --check` | Passed; source worktree remained clean |

The original audit predates the consolidated Phase 1–4 run. The follow-up
review checked the historical report against `5a321cb`, reran 70 focused
backend tests cleanly across two runs, and inspected runtime validation,
generated OpenAPI, and CORS settings. The
[Phase 1–4 live verification report](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
records the separate December 9 acceptance run at `20261203_03`, including the
runner assertion fix distinguishing local `end_session()` (`UNAUTHORIZED`) from
server-revoked sessions (`SESSION_INACTIVE`), the local PostgreSQL volume
collation mismatch (`AUDIT-041`), and the unverified live AI-provider
connectivity/answer-quality boundary (`AUDIT-042`).

### Original suggested remediation sequence

This historical sequence reflects the original 2026-12-08 audit priorities; see
[PRE_PHASE_7_AND_8_AUDITS.md](PRE_PHASE_7_AND_8_AUDITS.md) and the open phase
sections above for the current remediation order.

1. Fix `AUDIT-001`, then close the pre-authentication resource and login gaps in
   `AUDIT-002` and `AUDIT-003`.
2. Protect document updates with `AUDIT-004` and coordinate quota locking in
   `AUDIT-009` with the same transaction design.
3. Design `AUDIT-005` and `AUDIT-006` together so safe retries do not require
   holding database connections throughout provider calls.
4. Bound long-conversation processing and enforce embedding compatibility through
   `AUDIT-007` and `AUDIT-008`.
5. Complete SDK timeout handling, outer CORS coverage, and local-model lifecycle
   work in `AUDIT-010` through `AUDIT-012`.
6. Address SDK resumption and End chat behavior in `AUDIT-013` and `AUDIT-014`;
   correct the guide's exit checks and reconcile documentation in `AUDIT-015`.
7. Align the error contract, request limits, and CORS policy in `AUDIT-016`,
   `AUDIT-017`, and `AUDIT-019`; cover bootstrap concurrency (`AUDIT-018`) and
   address reproducibility/readiness (`AUDIT-020`, `AUDIT-021`).
8. Reconcile streaming documentation (`AUDIT-022`) and follow the master plan
   for deployment and package delivery in `AUDIT-023` and `AUDIT-024`.
