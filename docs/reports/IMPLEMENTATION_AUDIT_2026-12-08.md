# Implementation audit and follow-ups

Original review: 2026-12-08 (IST), commit `c4b8eed3062620f160fc9d3d4a828e462c88f102`,
covering the implemented backend and SDK through Phases 4.1 and 4.2.

Follow-up review: 2026-12-10 (IST), commit `5a321cb191cb440939a4192d80fb73a7617c2acb`,
covering the Phase 1–4 implementation, live-test guide, and remaining items from
the technical documentation review.

Documentation review on 2026-12-16 at `9184211` updated AUDIT-022–024
and recorded AUDIT-032. A post-Phase 6.3 codebase review on 2026-12-16 at
`761fe12` recorded AUDIT-033 through AUDIT-040. Findings below describe the
issues as observed; [STATUS.md](../agent-context/STATUS.md#tracked-work-items)
records live execution evidence for completed items.

This document separates **Open & Pending Audits** (organized into sequential audit
remediation phases) from **Fixed & Implemented Audits** (separated at the end),
with three progressive checkboxes under each item: **Implemented**, **Verified**
(automated/focused checks), and **Live tests verified**.

This note records findings, their observed or likely impact, and proposed
solutions. Proposed solutions do not authorize scope or phase-order changes; the
[master implementation plan](../../MASTER_IMPLEMENTATION_PLAN.md) remains the
implementation authority.

Source line references reflect the original review commit for `AUDIT-001`–`012`,
the follow-up commit for `AUDIT-013`–`024`, `9184211` for `AUDIT-032`, and
`761fe12` for `AUDIT-033`–`040`. Reproductions were isolated checks, not
committed tests unless listed in `STATUS.md`. Findings marked **code review**
have an identified code path but were not stress-tested under production load.

---

## Findings at a glance

### Open & pending audits by remediation phase (23 items)

| Audit Phase | ID | Severity | Finding | Evidence |
|---|---|---|---|---|
| **Audit Phase 1 — Security, Config & Boundaries** | [AUDIT-017](#audit-017--conversation-metadata-and-other-json-routes-lack-dedicated-body-limits) | Medium | Conversation metadata and other JSON routes lack dedicated body limits | Schema and middleware review |
| | [AUDIT-019](#audit-019--cors-settings-accept-wildcard-origins-with-credentials-enabled) | Medium | CORS settings accept wildcard origins with credentials enabled | Settings check and middleware review |
| | [AUDIT-038](#audit-038--settings-accepts-whitespace-only-secrets-required-strings-and-empty-allowed_origins) | Low | `Settings` accepts whitespace-only secrets, required strings, and empty `allowed_origins` | Pydantic reproduction and config review |
| | [AUDIT-040](#audit-040--unused-get_installation_credential-dependency-remains-in-auth-dependencies) | Low | Unused `get_installation_credential` dependency remains in auth dependencies | Code review and repository search |
| | [AUDIT-016](#audit-016--openapi-advertises-a-different-validation-error-schema-from-the-api) | Medium | OpenAPI advertises a different validation error schema from the API | Generated OpenAPI and HTTP check |
| **Audit Phase 2 — SDK Client & Demo Host** | [AUDIT-033](#audit-033--concurrent-apiclient-calls-share-an-unscoped-tokenupdate-slot) | High | Concurrent `ApiClient` calls share an unscoped `tokenUpdate` slot | Node probe on built SDK (`761fe12`) |
| | [AUDIT-036](#audit-036--chatbot-leaks-typeerror-on-blank-conversation_id-and-ignores-anonymous-scope-apiclient-omits-bot_idtoken-checks) | Medium | `Chatbot` leaks `TypeError` on blank `conversation_id`, ignores anonymous scope; `ApiClient` omits checks | Node probe on built SDK |
| | [AUDIT-035](#audit-035--demo-host-settings-normalization-route-matching-unused-tls-dep-and-container-node_modules) | Medium | Demo host settings, query/loopback matching, unused TLS dep, and container `node_modules` gaps | Code review and Node middleware probe |
| **Audit Phase 3 — Knowledge Base, Embeddings & CLI** | [AUDIT-008](#audit-008--retrieval-can-mix-incompatible-embedding-models) | Medium | Retrieval can mix incompatible embedding models | Code review |
| | [AUDIT-012](#audit-012--local-qwen-models-initialize-repeatedly-during-requests) | Medium | Local Qwen models initialize repeatedly during requests | Code review; no model benchmark |
| | [AUDIT-029](#audit-029--sync-pypdftext-extraction-blocks-event-loop-embedding-http-clients-lack-timeouts) | Medium | Sync `pypdf`/text extraction blocks event loop; embedding HTTP clients lack timeouts | Code review |
| | [AUDIT-030](#audit-030--blank-embedding_model-bypasses-fallback-in-adapters-windows-backslash-filenames) | Low | Blank `EMBEDDING_MODEL` bypasses fallback in adapters; Windows backslashes in names | Config/chunker reproduction |
| | [AUDIT-037](#audit-037--operator-kb-cli-appkb-loads-embeddings-eagerly-reads-unbounded-files-and-lacks-tests) | Medium | Operator KB CLI (`app.kb`) loads embeddings eagerly, reads unbounded files, and has zero tests | Code review and test inspection |
| | [AUDIT-039](#audit-039--utf-8-bom-ufeff-breaks-json-kb-uploads-and-skips-first-line-markdown-headings) | Low | UTF-8 BOM breaks `.json` KB uploads and skips first-line Markdown headings | Python chunker reproduction |
| **Audit Phase 4 — Runtime, Providers, Logging & Cleanup** | [AUDIT-027](#audit-027--configure_logging-json-formatting-and-credential-redaction-unused-at-runtime) | High | `configure_logging()` JSON formatting and credential redaction unused at runtime | App init inspection |
| | [AUDIT-034](#audit-034--non-openai-llm-adapters-omit-http-timeouts-and-max_retries0) | Medium | Non-OpenAI LLM adapters omit HTTP timeouts and `max_retries=0` | Code review and client inspection |
| | [AUDIT-028](#audit-028--anonymous-session-cleanup-holds-db-transactions-open-across-redis-calls) | Medium | Anonymous session cleanup holds DB transactions open across Redis calls | Cleanup loop transaction inspection |
| | [AUDIT-021](#audit-021--readiness-has-no-overall-deadline-or-separate-liveness-probe) | Medium | Readiness has no overall deadline or separate liveness probe | Health endpoint and client review |
| | [AUDIT-031](#audit-031--chat-rate-limits-charged-before-completed-replay-or-409-in-progress-checks) | Low | Chat rate limits charged before completed replay or `409` in-progress checks | `ChatService` flow review |
| **Audit Phase 5 — Verification Runners & Acceptance** | [AUDIT-032](#audit-032--phase-14-live-runner-expects-the-previous-schema) | Blocker | Phase 1–4 backend check expects the previous `20261203_03` schema | Runner and migrations compared |
| | [AUDIT-018](#audit-018--bootstrap-has-no-concurrent-postgresql-acceptance-test) | Verification | Bootstrap has no concurrent PostgreSQL acceptance test | Startup code and live runner review |
| **Audit Phase 6 — Production Deployment & Release** | [AUDIT-023](#audit-023--production-api-container-readiness-and-service-security) | Planned | Production API container, readiness, and service security | Master plan and Compose review |
| | [AUDIT-024](#audit-024--package-root-api-public-release-and-installation-guide) | Planned | Package-root API, public release, and installation guide | Manifest, exports, and master plan |

### Separated — fixed & implemented audits (17 items)

Seven fixed items (`AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`) still
have `[ ] Live tests verified` unchecked; `AUDIT-020` and `AUDIT-022` are
tooling/documentation resolutions where a live-stack service run does not apply.

| Area | ID | Severity | Finding | Impl / Verified / Live tests |
|---|---|---|---|---|
| **Auth, Sessions & Middleware** | [AUDIT-003](#audit-003--operator-login-lacks-throttling-and-blocks-during-bcrypt) | High | Operator login lacks throttling and blocks during bcrypt | Done / Done / Done |
| | [AUDIT-025](#audit-025--unthrottled-session-refresh--unbounded-anonymous-lifetime) | High | Unthrottled session refresh & unbounded anonymous lifetime | Done / Done / Done |
| | [AUDIT-011](#audit-011--unexpected-500-responses-lack-cors-headers) | Medium | Unexpected 500 responses lack CORS headers | Done / Done / Pending |
| | [AUDIT-020](#audit-020--fresh-dependency-installs-can-resolve-different-versions) | Medium | Fresh dependency installs can resolve different versions | Done / Done / N/A |
| **Chat Persistence & Context** | [AUDIT-005](#audit-005--partial-chat-writes-and-retries-duplicate-messages) | High | Failed chat requests leave partial history; retries duplicate messages | Done / Done / Done |
| | [AUDIT-006](#audit-006--database-connections-stay-held-during-ai-calls) | High | Database connections remain held during AI calls | Done / Done / Done |
| | [AUDIT-007](#audit-007--history-and-model-input-grow-without-bounds) | High | History and model input grow without bounds | Done / Done / Done |
| **Knowledge Base & Quotas** | [AUDIT-001](#audit-001--oversized-faq-entries-can-hang-the-api-worker) | High | Oversized FAQ entries can hang the API worker | Done / Done / Pending |
| | [AUDIT-002](#audit-002--unauthenticated-uploads-consume-resources-before-rejection) | High | Unauthenticated uploads consume resources before rejection | Done / Done / Pending |
| | [AUDIT-004](#audit-004--reindexing-can-overwrite-a-newer-document-update) | High | Reindexing can overwrite a concurrent document update | Done / Done / Done |
| | [AUDIT-009](#audit-009--concurrent-ingestion-can-exceed-knowledge-base-quotas) | Medium | Concurrent ingestion can exceed knowledge-base quotas | Done / Done / Done |
| | [AUDIT-026](#audit-026--concurrent-filename-conflicts-raise-unhandled-integrityerror) | Medium | Concurrent filename conflicts raise unhandled `IntegrityError` (`500`) | Done / Done / Done |
| **SDK & Widget Recovery** | [AUDIT-010](#audit-010--sdk-token-provider-callbacks-can-wait-indefinitely) | Medium | SDK token-provider callbacks can wait indefinitely | Done / Done / Pending |
| | [AUDIT-013](#audit-013--authenticated-resumption-accepts-a-token-without-a-conversation-binding) | Medium | Authenticated resumption accepts a token without a conversation binding | Done / Done / Pending |
| | [AUDIT-014](#audit-014--end-chat-cannot-retry-after-a-transient-request-failure) | Medium | End chat cannot retry after a transient request failure | Done / Done / Pending |
| **Docs & Acceptance Tooling** | [AUDIT-015](#audit-015--the-live-test-guide-can-continue-after-a-prerequisite-or-check-fails) | Low | Live-test guide can continue after a prerequisite or check fails | Done / Done / Pending |
| | [AUDIT-022](#audit-022--historical-streaming-examples-conflict-with-the-v02-roadmap) | Doc | Historical streaming examples conflict with the v0.2 roadmap | Done / Done / N/A |

### Cross-reference from Technical Documentation Issues Report

The following cross-reference maps remaining items from the
[Technical Documentation Issues Report](TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md):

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


Each finding tracks three progressive stages matching [STATUS.md](../agent-context/STATUS.md#tracked-work-items) and the [master implementation plan](../../MASTER_IMPLEMENTATION_PLAN.md) (`Implemented` -> `Verified` via automated/focused checks -> `Live verified` against real services where applicable). Checkboxes summarize recorded status; [STATUS.md](../agent-context/STATUS.md) remains the evidence log.

- **AUDIT-001** — Oversized FAQ entries can hang the API worker *(High)*

## AUDIT-001 — Oversized FAQ entries can hang the API worker

**Severity:** High. **Status:** Fixed. Long FAQ answers split with strict forward progress and zero overlap.
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Evidence and cause:** `_chunk_qa_pairs()` splits a question/answer block larger

**Impact:** An ordinary operator upload or reindex can enter an unbounded loop.
body limit. The body limiter currently applies only to chat-message POSTs.
Conversation creation accepts a metadata dictionary without a dedicated size or
depth limit, and other JSON routes (`/api/v1/auth/*`, `POST /api/v1/conversations`)
lack an application-level ceiling. Large payloads can consume memory during
parsing or inflate stored metadata. *(Multipart uploads are bounded separately
under `AUDIT-002`.)*

**Likely solution:** Make every iteration advance strictly beyond the prior
path-aware JSON request body limiter with a 64 KiB default while preserving
pre-parse operator auth and the separate multipart ceiling on knowledge routes;
add size/depth validation on conversation metadata.

**Regression checks:** Cover FAQ blocks below, at, and above the chunk limit;
boundaries, chunked request bodies, and normalized `413` responses across
`test_main.py` and route tests.

**Source:** [knowledge_chunking.py](../../backend/app/services/knowledge_chunking.py#L573),
[Limiter route match](../../backend/app/core/middleware.py#L58),
[Phase 7.5](../../MASTER_IMPLEMENTATION_PLAN.md#L1028).

## AUDIT-002 — Unauthenticated uploads consume resources before rejection

**Severity:** High. **Status:** Fixed. Operator authentication precedes parsing. Both declared and streamed multipart sizes are bounded.

**Evidence and cause:** FastAPI parses the multipart body before resolving the
concurrent requests can consume temporary storage, memory, and worker capacity.
The reproduction did not persist an unauthorized knowledge document.
**Severity:** Medium. **Status:** Open (tracked under Master Plan Phase 7.5).

Where practical, reject invalid authentication from headers before parsing the
body. Merely rearranging FastAPI dependency arguments will not achieve this.
length, streamed bodies, multiple files, and oversized metadata. Instrument
received/spooled bytes to prove rejection happens before the complete oversized
body is buffered. Preserve valid uploads and normalized error/CORS responses.
**Likely solution.** Validate configured origins during settings loading and
reject wildcards for the credentialed API.
**Sources.** [Settings](../../backend/app/core/config.py#L45),
[CORS middleware](../../backend/app/main.py#L30-L37),
[Phase 7.5](../../MASTER_IMPLEMENTATION_PLAN.md#L1026).
delaying unrelated requests. External gateway protections, if any, were not
verified by this review.
- [ ] Implemented
- [ ] Live tests verified *(N/A — settings validation)*

**Likely solution:** Apply atomic login-specific limits before bcrypt, using a
combination of trusted client-address information, normalized account identity,
easy-to-trigger permanent account lockout. Offload bcrypt to bounded worker
threads. Keep generic authentication errors and exclude credentials from logs.
expiry/backoff behaves correctly, and forged proxy headers cannot bypass limits.
Check that concurrent password verification does not block the event loop.
rather than stripped characters. Whitespace-only values also pass for
`operator_bootstrap_password`, `installation_api_key_previous`, `default_bot_*`,
`database_url`, and `redis_url`, and `allowed_origins` permits `[]`.

newlines on secrets/keys), and requiring a non-empty `allowed_origins` list.

**Severity:** High. **Status:** Fixed on 2026-12-15. Reindex skips changed and deleted snapshots under the bot lock; verified against concurrent PostgreSQL updates and deletions.
**Sources.** [config.py](../../backend/app/core/config.py#L29-L65).

**Evidence and cause:** `reindex_bot()` snapshots document content and metadata,
computes embeddings, then passes that old snapshot to
`replace_document_with_chunks()`. It does not verify that the document version
still matches. A mocked concurrency reproduction saved a newer policy while
embedding was underway; reindex subsequently restored the old policy and
**Impact:** An operator update can be silently lost. Preventing only the raw-text
overwrite would be insufficient if stale embeddings were still attached to the
newer document.
### AUDIT-040 — Unused `get_installation_credential` dependency remains in auth dependencies
**Likely solution:** Capture a document version/content fingerprint with the
snapshot. Before replacing chunks, acquire an appropriate short-lived database
lock or perform an atomic version-checked update. If the version changed, skip
and version changes together. Reindex should normally update index data without
rewriting unchanged document content or metadata.
are reported accurately. Add real PostgreSQL concurrency verification to the
consolidated acceptance flow for the approved remediation scope.
snapshot creation and the replacement call at line 432.
**Evidence and impact.** Repository search showed [`get_installation_credential`](../../backend/app/api/dependencies.py#L81-L95)
an upcoming endpoint requires installation-key-only authentication.

**Severity:** High. **Status:** Fixed on 2026-12-11.
**Previously documented debt:** Yes.
`send_message(content, request_id)` to reuse a UUID for an explicit retry, or
send it as `request_id` in a direct API call. A completed request replays the
completed, or failed request state. The message contract has no idempotency key.
An isolated SQLite reproduction using the real message-persistence path and a
failing provider left two identical user messages after two attempts.
### AUDIT-016 — OpenAPI advertises a different validation error schema from the API

- [ ] Live tests verified

**Likely solution:** Introduce a client-generated request ID, reused for retries
**Severity:** Medium. **Status:** Open.

Database idempotency alone cannot guarantee exactly one external provider call
and history reads start another transaction. Embedding and LLM calls run before
that transaction ends. An isolated SQLAlchemy/SQLite reproduction confirmed an
open transaction during the provider call. The engine uses default pool sizing;
the installed SQLAlchemy pool defaults were five connections plus ten overflow.
`renewAuthenticatedSession("conv-A")` during an unbound `refreshCurrentToken()`
also triggers a false scope mismatch error. Additionally, `this.conversationId`
([line 82](../../sdk/src/transport.ts#L82)) is write-only and never read.

**Likely solution:** Read and authorize in short transactions, copy required
values into plain typed objects, and release the database connection before
[chat_service.py](../../backend/app/services/chat_service.py#L76);
[session.py](../../backend/app/database/session.py#L19);
[openai_provider.py](../../backend/app/integrations/openai_provider.py).
**Sources.** [transport.ts](../../sdk/src/transport.ts#L82-L278),
[index.ts](../../sdk/src/index.ts#L2).

**Severity:** High for long conversations. **Status:** Fixed. History uses an exclusive message ID cursor. Generation reads up to 40 rows and trims older turns to a character budget.
**Previously documented debt:** Yes.
### AUDIT-036 — `Chatbot` leaks `TypeError` on blank `conversation_id` and ignores anonymous scope; `ApiClient` omits `bot_id`/`token` checks
input within an explicit budget that reserves space for system instructions,
retrieved context, and output; select recent relevant turns or introduce a
defined summarization policy. Exclude failed/pending turns according to the
2. Passing `conversation_id` alongside an anonymous token succeeds and silently
   drops `conversation_id` (`store.conversationId === undefined`) instead of
   rejecting invalid anonymous resumption.
3. [ApiClient](../../sdk/src/transport.ts#L85-L107) validates `endpoint` and

**Regression checks:** Use long histories to check pagination ordering,

**Severity:** Medium. **Status:** Open (identified at `761fe12`).
Having 1,024 dimensions in every vector is a shape requirement, not proof that
different models produce comparable vector spaces. This is a retrieval-quality
and grounding risk; no cross-bot disclosure was demonstrated.
**Likely solution.** Track an active embedding configuration/version fingerprint
and fail closed (or filter to compatible chunks) if query and indexed chunk
models diverge until reindexed atomically.
### AUDIT-012 — Local Qwen models initialize repeatedly during requests

**Evidence and cause:** Document/chunk counts are checked before embedding.
The read transaction is then rolled back, and writes proceed without reserving
capacity or rechecking under a shared lock. A mocked concurrency reproduction
saved two documents and two chunks for the same bot when both limits were one.
- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Impact:** Parallel operator uploads can exceed configured storage/index bounds.
Update and reindex operations also need coordinated quota handling; fixing only
document creation would leave other races.
**Severity:** Medium. **Status:** Open.

**Likely solution:** Compute embeddings outside database transactions, then take
**Evidence and cause:** `obtainReplacementToken()` directly awaits the host's
`token_provider()` callback. The request timeout is created inside `request()`,
after token acquisition. With `request_timeout_ms=10`, a never-resolving callback
left the operation pending after 100 ms, with zero HTTP fetch calls.
- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Impact:** A stalled host callback can leave the chat loading indefinitely.
client timeout/retry kwargs and timeout normalization to `502 AI_PROVIDER_ERROR`.

## AUDIT-011 — Unexpected 500 responses lack CORS headers
**Sources.** [knowledge_chunking.py](../../backend/app/services/knowledge_chunking.py#L110),
[embedding_provider.py](../../backend/app/integrations/embedding_provider.py#L99-L248).
`Access-Control-Allow-Origin` header.
- [ ] Implemented
**Regression checks:** Exercise unexpected 500s through the complete application
stack for allowed, disallowed, and absent origins. Also check normalized errors,
preflight behavior, request IDs, and absence of sensitive exception details.
**Likely solution.** Normalize/strip `embedding_model` in `Settings` and normalize
`\` to `/` before extracting basename in `detect_source_format()`.

**Sources.** [config.py](../../backend/app/core/config.py#L62),
[embedding_provider.py](../../backend/app/integrations/embedding_provider.py#L198-L263),
[knowledge_chunking.py](../../backend/app/services/knowledge_chunking.py#L91-L102).

**Severity:** Medium. **Status:** Open.
---

**Evidence and cause:** When no provider is supplied, retrieval creates one for
each request. `Qwen3LocalEmbeddingProvider.__init__()` synchronously constructs
`SentenceTransformer`; that initialization is not cached by the application.
Encoding is offloaded to a thread, but model construction is not.
### AUDIT-037 — Operator KB CLI (`app.kb`) loads embeddings eagerly, reads unbounded files, and lacks tests
additional model instances and memory pressure. This follows from the wiring;
the review did not download a model or benchmark CPU/GPU behavior.
- [ ] Implemented
- [ ] Verified (automated / focused checks)
configuration through application lifecycle management or controlled lazy
initialization. Offload initialization, serialize concurrent first use, bound
inference concurrency, and define shutdown/configuration-change behavior.
**Severity:** Medium. **Status:** Open (identified at `761fe12`).

**Regression checks:** Substitute a fake encoder and assert repeated queries
reuse one instance, concurrent first requests load it only once, initialization
failure can recover, and lifecycle cleanup works. Keep routine tests offline;
benchmark an actual model only as a separately scoped acceptance activity.
**Evidence and impact.**
1. [kb.py](../../backend/app/kb.py#L75-L120) calls `create_embedding_provider(settings)`
   eagerly before checking file existence (`is_file()`), size limits
   (`kb_max_document_bytes`), `--metadata` validity, or `has_indexed_chunks`
   for `query` (unnecessarily loading `qwen3_local` models or failing when
   `EMBEDDING_PROVIDER` is unset).
2. Line 78 executes `args.file_path.read_bytes()`, loading arbitrarily large files
   into RAM before `parse_and_chunk_bytes` enforces `kb_max_document_bytes`
   (unlike bounded streaming in [`_read_bounded_upload`](../../backend/app/api/v1/knowledge.py#L143)).
3. **Test gap:** `backend/app/kb.py` has zero unit or integration tests in
   `backend/tests/`.

**Sources:** [embedding_provider.py](../../backend/app/integrations/embedding_provider.py#L250);
[knowledge_service.py](../../backend/app/services/knowledge_service.py#L512).
**Likely solution.** Reuse a lazy `EmbeddingProvider` wrapper in `kb.py`, enforce
`is_file()` and a `max_bytes + 1` bounded file read plus metadata validation
before provider creation, and add `backend/tests/unit/test_kb.py` covering all
CLI subcommands, exit codes, and error cases.

## AUDIT-013 — Authenticated resumption accepts a token without a conversation binding
**Sources.** [kb.py](../../backend/app/kb.py#L75-L120),
[knowledge.py](../../backend/app/api/v1/knowledge.py#L143).

**Severity:** Medium. **Status:** Fixed on 2026-12-11.
---

A fresh host token must carry the requested conversation ID to resume a saved
chat. New conversations still accept an unbound host token.
### AUDIT-039 — UTF-8 BOM (`\ufeff`) breaks `.json` KB uploads and skips first-line Markdown headings

**Evidence and cause.** The master plan calls for a fresh token bound to the
saved conversation. `Chatbot` asks the host token provider for that conversation,
but rejects a mismatched `conversation_id` claim only when the claim is present.
In a mocked SDK check, the provider returned a fresh token for the same bot and
actor with no `conversation_id` claim. The SDK accepted it and sent the history
request using that token.
- [ ] Implemented
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — unit chunking validation)*

**Impact.** A host integration that omits the binding can resume history with
an actor-scoped token even though the plan calls for a conversation-scoped one.
The backend still checks the token and conversation ownership.
**Severity:** Low. **Status:** Open (identified at `761fe12`).

**Likely solution.** When the provider is asked for a specific conversation,
require the replacement token's `conversation_id` to match it. Keep the
unbound token path for creating a new conversation. The backend continues to
enforce authorization.
**Evidence and impact.** A Python chunker check showed
[parse_and_chunk_bytes()](../../backend/app/services/knowledge_chunking.py#L130-L135)
decodes text uploads with `"utf-8"`, retaining `\ufeff`. Valid UTF-8-with-BOM
`.json` files fail `json.loads()` (`Invalid JSON document.`), and `.md` files
(`chunk.metadata == {}`).

and that an unbound token can still be used to create or reset a conversation.
**Likely solution.** Decode UTF-8 text uploads with `"utf-8-sig"` and add BOM
unit tests in `test_knowledge_chunking.py`.


## AUDIT-014 — End chat cannot retry after a transient request failure
---

[Phase 5.4 verification](../agent-context/STATUS.md#p54-sdk-widget-feedback-001--add-loading-error-retry-and-end-chat-controls)
covers both the headless and browser flows.
### AUDIT-027 — `configure_logging()` JSON formatting and credential redaction unused at runtime
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Impact.** If the first request never reached the server, a visitor cannot
depends on the existing expiry cleanup. Local chat state stays cleared.
**Severity:** High. **Status:** Open (Tier 2).
**Likely solution.** Share any pending End chat request and retain its successful
result. Release the cached promise after a failure so a later call can retry
but neither `create_app()` ([main.py](../../backend/app/main.py)),
`run_server()` ([__main__.py](../../backend/app/__main__.py)), nor
[kb.py](../../backend/app/kb.py) invokes it at runtime. Default Uvicorn/root
formatting therefore runs without request ID correlation or credential redaction.
success remain idempotent, and retries never reopen the chat or renew the token.
**Likely solution.** Wire `configure_logging()` into application startup and
[main.py](../../backend/app/main.py#L49),
[__main__.py](../../backend/app/__main__.py#L43).

## AUDIT-015 — The live-test guide can continue after a prerequisite or check fails
---

final SDK runner. Earlier native commands could fail while installing
dependencies, running pytest and backend acceptance, or checking and building
the SDK. Under default PowerShell behavior, a later command could overwrite
the earlier nonzero exit code.
- [ ] Live tests verified *(N/A — mocked/unit client configuration check)*

**Impact.** Following the guide can produce a successful final SDK result even
and the master plan leaves the implemented Phase 4 items unchecked, which makes
it harder to tell what has already been verified.
**Severity:** Medium. **Status:** Open (identified at `761fe12`; separate from `AUDIT-029` embedding clients).
**Likely solution.** Check the exit code immediately after every required
native command and stop on failure. Keep environment and location restoration
(`timeout=90.0`, `max_retries=0`), [AnthropicProvider](../../backend/app/integrations/anthropic_provider.py#L32),
[OpenRouterProvider](../../backend/app/integrations/openrouter_provider.py#L32),
`ChatService`'s 120s deadline instead of failing fast to `502`.

**Regression checks.** Exercise the PowerShell sequence with an earlier command
that exits nonzero. Confirm that later acceptance commands do not run and that
across `AnthropicProvider`, `OpenRouterProvider`, and `GeminiProvider`
(`http_options`), updating constructor assertions in [test_ai_provider.py](../../backend/tests/unit/test_ai_provider.py#L100-L195).
[openrouter_provider.py](../../backend/app/integrations/openrouter_provider.py#L32),
[gemini_provider.py](../../backend/app/integrations/gemini_provider.py#L28).

**Sources.** [Live-test guide](../guides/phase-1-to-4-live-tests.md#L57),
[README status](../../README.md#L10),
## AUDIT-016 — OpenAPI advertises a different validation error schema from the API
### AUDIT-028 — Anonymous session cleanup holds DB transactions open across Redis calls

- [ ] Live tests verified

**Severity:** Medium. **Status:** Open (Tier 2).
**Evidence and impact.** `cleanup_expired_anonymous_sessions()`
([auth_service.py](../../backend/app/services/auth_service.py#L342-L402)) keeps
an implicit SQLAlchemy transaction open across `redis.get()` (`is_anonymous_session_active`)

**Likely solution.** Scope each DB query/deletion to short explicit
**Sources.** [auth_service.py](../../backend/app/services/auth_service.py#L342-L402).

- [ ] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Open.
`HTTPValidationError` for 422, while an in-process validation request to login
returned the shared envelope with `INVALID_REQUEST`. A client generated from
backing-service outage as a container process failure.

**Likely solution.** Document the normalized error schema and the implemented
HTTP status and code mappings. Document correlation through the response header.
**Likely solution.** Bound `/api/v1/health` readiness with an overall `asyncio.timeout`,
decide whether a separate `/live` process probe is needed for Phase 8 hosting,
and document probe roles.
declarations stay aligned.
**Regression checks.** Simulate a stalled DB/Redis check and assert bounded `503`;
confirm liveness responds during dependency outage if added.
[chat route](../../backend/app/api/v1/chat.py#L63), [SDK error types](../../sdk/src/types.ts#L43).
**Sources.** [Health route](../../backend/app/api/v1/health.py#L27-L61),
[Redis client timeouts](../../backend/app/integrations/redis_client.py#L14-L18).
## AUDIT-017 — Conversation metadata and other JSON routes lack dedicated body limits
---

**Severity:** Medium. **Status:** Open, with broader JSON limiting planned in Phase 7.5.

**Evidence and impact.** Chat enforces 4,000 characters and a 64 KiB request
upload issue is tracked under AUDIT-002.
- [ ] Implemented
and decide what additional metadata limits the conversation contract needs.
Keep upload ceilings appropriate for multipart requests.
**Severity:** Low. **Status:** Open (Tier 2).

`enforce_session_request_limits` before inspecting `ChatRequest` for completed
idempotent replays or `MESSAGE_IN_PROGRESS` (`409`) conflicts, counting safe
[Phase 7.5](../../MASTER_IMPLEMENTATION_PLAN.md#L838).
**Likely solution.** Decide and document retry-quota policy cleanly; if completed
replays / `409` conflicts should bypass quota consumption (or have separate
caps), adjust lookup/reservation ordering and `test_chat_service.py`.

## AUDIT-018 — Bootstrap has no concurrent PostgreSQL acceptance test
**Sources.** [chat_service.py](../../backend/app/services/chat_service.py#L71-L101).

**Status:** Verification pending.
---

**Evidence and impact.** Startup uses stable IDs and PostgreSQL conflict
for that sequence. The outcome of overlapping startup on an empty database
has not been independently verified.
## Audit Phase 5 — Verification Runners & Live Acceptance Checks

**Verification.** Start multiple bootstrap attempts against a fresh disposable
owns exactly one default bot when all attempts finish.
### AUDIT-032 — Phase 1–4 live runner expects the previous schema

[Live bootstrap check](../../backend/tests/live/phase_1_to_4.py#L166).
- [ ] Implemented

## AUDIT-019 — CORS settings accept wildcard origins with credentials enabled
adds `chat_requests`, so `upgrade head` reaches `20261211_04` with seven
application tables plus `alembic_version`. Running `check` stops at the
revision assertion before executing headless SDK live tests.

enabled. This allows a configuration that fails the plan's explicit-origin
requirement. AUDIT-011 covers the separate issue of missing CORS headers on
(keeping the [December 9 report](PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
scoped to `20261203_03`).

**Likely solution.** Validate configured origins during settings loading and
require explicit origins for the credentialed API.
**Sources.** [phase_1_to_4.py](../../backend/tests/live/phase_1_to_4.py#L182-L185),
[20261211_04_add_chat_requests.py](../../backend/app/migrations/versions/20261211_04_add_chat_requests.py).
---

**Sources.** [Settings](../../backend/app/core/config.py#L43),
### AUDIT-018 — Bootstrap has no concurrent PostgreSQL acceptance test

## AUDIT-020 — Fresh dependency installs can resolve different versions
- [ ] Verified (automated / focused checks)
- [ ] Live tests verified
**Severity:** Medium. **Status:** Resolved on 2026-12-13.
**Severity:** Verification gap. **Status:** Verification pending.
transitive versions without any source change.
**Evidence and impact.** `startup_service()` uses stable UUIDs and PostgreSQL

**Likely solution.** Define a reproducible install policy for CI and releases,
such as locked dependencies or generated constraints. Retain the supported
package ranges in the published manifests.

**Verification.** Install twice in clean environments with the same runtime

**Resolution.** The SDK and demo have npm lockfiles, and the backend has
universal runtime and development constraints. CI consumes all three. Two
clean installs matched for each npm package and for the backend on Python 3.12
Linux and Python 3.13 Windows. See the status record for test outcomes.
[Dependency verification](../agent-context/STATUS.md#audit-020--make-repository-dependency-installs-reproducible)
---
### AUDIT-023 — Production API container, readiness, and service security

- [ ] Implemented
- [ ] Verified (automated / focused checks)
**Severity:** Planned (Master Plan Phase 8.1). **Status:** Local API and demo images verified (`LOCAL-API-001` / `LOCAL-DEMO-001`); production deployment remains in Phase 8.

**Details.** The [multi-stage image](../../backend/Dockerfile) runs non-root,
[Compose](../../docker-compose.yml) runs migrations and FastAPI health checks on
dev credentials. Production rollout still requires managed PostgreSQL/Redis,
secrets-manager configuration, TLS/network isolation, deploy migrations, and

**Sources.** [backend/Dockerfile](../../backend/Dockerfile),
### AUDIT-024 — Package-root API, public release, and installation guide

- [ ] Implemented *(Phases 6.1–6.2 root exports complete; Phase 8 manifest/docs remaining)*
- [ ] Verified (automated / focused checks) *(Phases 6.1–6.3 ESM/CJS/NodeNext, clean tarball, and demo checks passed)*
**Details.** `@chatbot-platform/sdk` exports `Chatbot`, `ApiClient`, and shared
types from `sdk/src/index.ts`, verified by ESM/CJS/NodeNext smoke tests and the
[Package exports](../../sdk/src/index.ts),
[Phase 8.2](../../MASTER_IMPLEMENTATION_PLAN.md#L1051).

---

## Part 2 — Fixed & Implemented Audits (Separated)

> [!NOTE]
> The items below are already **Implemented** and **Verified** in automated/focused suites across Phases 1–6 / `PRE-DEMO-001`. Each entry preserves its three checkboxes so any pending live-stack acceptance runs (`AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`) remain visible.

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(Redis `_LOGIN_SCRIPT` verified against `redis:7` on 2026-12-15)*

**Sources:** [auth.py](../../backend/app/api/v1/auth.py#L48),
[auth_service.py](../../backend/app/services/auth_service.py#L145),
[rate_limit_service.py](../../backend/app/services/rate_limit_service.py#L50),

#### AUDIT-025 — Unthrottled session refresh & unbounded anonymous lifetime
- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(Redis `_REFRESH_SESSION_SCRIPT` verified against `redis:7` on 2026-12-15)*

**Severity:** High. **Status:** Fixed on 2026-12-15 (`PRE-DEMO-001`).

**Evidence & fix:** `POST /api/v1/auth/session_token/refresh` now enforces `get_rate_limited_session_claims`, and anonymous sessions cap renewals against an immutable UTC deadline (`ANONYMOUS_MAX_LIFETIME_SECONDS`, default `86400`, minimum `900`) enforced atomically in Lua `_REFRESH_SESSION_SCRIPT`.

**Sources:** [auth.py](../../backend/app/api/v1/auth.py#L132),
[auth_service.py](../../backend/app/services/auth_service.py#L43-L59),
[config.py](../../backend/app/core/config.py#L48).

---

#### AUDIT-011 — Unexpected 500 responses lack CORS headers

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

**Evidence & fix:** Originally `CORSMiddleware` sat inside FastAPI's outer exception handler, omitting `Access-Control-Allow-Origin` on unhandled 500s. Wrapped the full ASGI stack with `RequestIDMiddleware` and `CORSMiddleware` in `_ChatbotAPI.build_middleware_stack()`.

**Sources:** [main.py](../../backend/app/main.py#L22-L38),
[errors.py](../../backend/app/core/errors.py#L124).

---

**Severity:** Medium. **Status:** Resolved on 2026-12-13.

**Resolution:** Added `sdk/package-lock.json`, `demo/package-lock.json`, and universal `backend/constraints.txt`, consumed by CI across Python 3.12 Linux, Python 3.13 Windows, and Node 24 (`STATUS.md#audit-020--make-repository-dependency-installs-reproducible`).

**Sources.** [Backend manifest](../../backend/pyproject.toml#L5),
[SDK manifest](../../sdk/package.json),
[CI workflow](../../.github/workflows/ci.yml).

## AUDIT-021 — Readiness has no overall deadline or separate liveness probe
### Resolved — Chat Persistence, Concurrency & Context Bounds

**Evidence and impact.** `/api/v1/health` checks PostgreSQL and Redis in
check. A slow backing service can delay the response, and using this route
for liveness would make a dependency outage look like a process failure.
#### AUDIT-005 — Partial chat writes and retries duplicate messages
**Likely solution.** Give the readiness check an explicit deadline. Decide
whether deployment needs a separate lightweight liveness endpoint and document
- [x] Implemented
- [x] Verified (automated / focused checks)
**Sources.** [Health route](../../backend/app/api/v1/health.py#L23),
[Redis client timeouts](../../backend/app/integrations/redis_client.py#L14).
**Current behavior:** Conversation-scoped `request_id` leases (`ChatRequest`) reserve attempts, replay completed message pairs, return `409 MESSAGE_IN_PROGRESS` or `409 IDEMPOTENCY_CONFLICT` with `Retry-After`, commit user and assistant messages atomically in one transaction, release failed leases, and expire stale crashed leases after 180 seconds.

[conversation_service.py](../../backend/app/services/conversation_service.py).

now mark streaming as future work. The [current contract](../../MASTER_IMPLEMENTATION_PLAN.md#api-contract)
returns a complete pair. SSE remains on the [v0.2 roadmap](../../MASTER_IMPLEMENTATION_PLAN.md#future-roadmap).
---

## AUDIT-023 — Production API container, readiness, and service security
#### AUDIT-006 — Database connections stay held during AI calls
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(Linux suite on disposable PostgreSQL 16 on 2026-12-12)*

The [multi-stage image](../../backend/Dockerfile) runs as a non-root user.
the database and starts FastAPI. The optional demo waits for API health.
All published ports bind to loopback. [Local setup](../guides/local-development-commands.md)
still requires secret management, network and service isolation, migration
and readiness checks in the target environment. See [Phase 8.1](../../MASTER_IMPLEMENTATION_PLAN.md#81-backend-deployment).
**Status** — Phases 6.1–6.3 locally verified. The [demo](../../demo/src/main.ts)
imports the private package root. Public release remains in Phase 8.

`@chatbot-platform/sdk` exports `Chatbot`, `ApiClient`, and the shared types
Phase 8 covers publishing, installation guidance, and registry verification.
[Package manifest](../../sdk/package.json), [Package exports](../../sdk/src/index.ts),
[Phase 6.1](../../MASTER_IMPLEMENTATION_PLAN.md#61-package-exports-indexts),
[Phase 8.2](../../MASTER_IMPLEMENTATION_PLAN.md#82-sdk-publishing).

## AUDIT-032 — Phase 1–4 live runner expects the previous schema

**Status** — Open. Identified by source comparison on 2026-12-16. No new
live run was performed during the documentation review.
- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(PostgreSQL `(created_at, id)` cursor SQL verified on 2026-12-15)*

**Severity:** High for long conversations. **Status:** Fixed. **Previously documented debt:** Yes.

Compare the installed revision to the Alembic head and check the expected
application tables by name. Verify the revised runner with disposable data
using the [live guide](../guides/phase-1-to-4-live-tests.md). Keep the
[December 9 result](PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md) scoped to

## Verification recorded during the original audit
**Sources:** [message_repository.py](../../backend/app/database/repositories/message_repository.py#L49),

These results came from the preceding implementation review on the reviewed
| Check | Observed result |
|---|---|
| SDK `tsc --noEmit` | Passed |
| SDK `tsup` | ESM, CJS, source maps, and declaration output built successfully |
| Backend `python -m pytest -q` | 212 passed; 1 failed because Windows Application Control blocked the PostgreSQL driver DLL |
| Focused database-test retry outside the sandbox | Same PostgreSQL driver restriction |
| Backend `python -m mypy app` | Could not start successfully because Application Control blocked a required DLL |
| `git diff --check` after the review | Passed; source worktree remained clean |
failure and mypy startup failure are environment limitations, not confirmed
application-code defects.
#### AUDIT-001 — Oversized FAQ entries can hang the API worker

The original audit predates the consolidated Phase 1–4 run. The follow-up
review checked the historical report against `5a321cb`, reran 70 focused
records the separate local acceptance run.
- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

This sequence records the original recommendations. See the [checklist](#remediation-checklist) for later progress.
**Evidence & fix:** `_chunk_qa_pairs()` called `_split_oversized_block(..., overlap_chars=0)` which moved offset backward on overlap calculation. Updated offset step (`start = max(start + 1, end - max(0, overlap_chars))`) to guarantee strict forward progress.
3. Design AUDIT-005 and AUDIT-006 together so safe retries do not require holding
   database connections throughout provider calls.
4. Bound long-conversation processing and enforce embedding compatibility through
   AUDIT-007 and AUDIT-008.
5. Complete SDK timeout handling, outer CORS coverage, and local-model lifecycle
   work in AUDIT-010 through AUDIT-012.
6. Address the SDK resumption and End chat behavior in AUDIT-013 and AUDIT-014.
   Correct the guide's exit checks and reconcile the documentation in AUDIT-015.
7. Align the error contract, request limits, and CORS policy in AUDIT-016,
   AUDIT-017, and AUDIT-019. Cover bootstrap concurrency in AUDIT-018 and
   address reproducibility and readiness in AUDIT-020 and AUDIT-021.
8. Reconcile streaming documentation in AUDIT-022. Follow the existing master
   plan for deployment and package delivery in AUDIT-023 and AUDIT-024.
**Source:** [knowledge_chunking.py](../../backend/app/services/knowledge_chunking.py#L453),
[knowledge_chunking.py](../../backend/app/services/knowledge_chunking.py#L557-L573).

Address findings 1–5 before public exposure, and resolve the remaining findings
before claiming production readiness. This ordering is a recommendation, not
authorization to start remediation or alter the master-plan sequence. For each
approved increment, add focused mocked regression tests. Schedule one
consolidated live-stack acceptance flow after the approved implementation scope
is complete, including the PostgreSQL concurrency cases that mocks cannot prove.
---

#### AUDIT-002 — Unauthenticated uploads consume resources before rejection

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified

**Severity:** High. **Status:** Fixed.

**Evidence & fix:** FastAPI previously spooled multipart uploads before route auth ran. Upload/replace routes now authenticate via `Depends(get_operator_user)` first and parse via `_read_bounded_upload()`, bounding declared and streamed bytes (`kb_max_document_bytes + 64 KiB`), `max_files=1`, `max_fields=1`, and `max_part_size`.

**Sources:** [knowledge.py](../../backend/app/api/v1/knowledge.py#L112-L150).

---

## Follow-up gaps identified in pre-Phase 6.3 review (updated 2026-12-15)
#### AUDIT-004 — Reindexing can overwrite a newer document update

A pre-Phase 6.3 pass (`PRE-DEMO-001`) fixed the local Tier 1 code/SDK defects (`AUDIT-001`, `AUDIT-002`, `AUDIT-007`, lazy embedding setup, widget lifecycle, and `destroy()` cancellation) and verified the Redis/PostgreSQL-backed Tier 1 items below against live containers. Within that review, the five Tier 2 items below remain open. The [full checklist](#remediation-checklist) also covers findings from other reviews.
- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified against live PostgreSQL `pgvector` races on 2026-12-15)*

### Verified Tier 1 Live-Service Checks (Completed 2026-12-15)
**Severity:** High. **Status:** Fixed on 2026-12-15.

Live verification against disposable `redis:7` and migrated `pgvector/pgvector:pg16` (`chatbot_live_test_*`) containers completed all previously pending Tier 1 checks:
- **AUDIT-025 (Gap 1 — Unthrottled session refresh & anonymous lifetime):** *(High — Fixed on 2026-12-15)* — `_REFRESH_SESSION_SCRIPT` (`TIME`, `EXPIREAT`, ZSET deadline cap, legacy `"active"` non-renewal, and expired deadline rejection) verified against live `redis:7`.
- **AUDIT-026 (Gap 4 — Concurrent filename `IntegrityError` handling):** *(Medium — Fixed on 2026-12-15)* — Duplicate create, locked rename conflict, and `uq_knowledge_documents_bot_filename` `IntegrityError` translation verified against live PostgreSQL.
- **Existing Tier 1 live checks:** `_LOGIN_SCRIPT` (`AUDIT-003`), PostgreSQL `SELECT ... FOR UPDATE` concurrent quota/update/reindex races (`AUDIT-004`, `AUDIT-009`), PostgreSQL `(created_at, id)` cursor pagination (`AUDIT-007`), and `tests/unit/test_chat_service.py` (`20 passed`, `0` skips, including `test_simultaneous_first_attempts_choose_one_postgresql_lease`). No Tier 1 items remain open or unverified.
**Evidence & fix:** `reindex_bot()` now locks the bot row (`_lock_bot()`) in independent per-document write transactions and verifies `target.updated_at == version` and `target.content_sha256 == sha256`, skipping changed or deleted documents.

### Tier 2 Hardening Gaps (Open — Planned for Phase 7 Before Phase 8)
**Source:** [knowledge_service.py](../../backend/app/services/knowledge_service.py#L473-L505).

- **AUDIT-027 (Gap 2) — Structured logging & credential redaction unused at runtime** *(High — Status: Open):* `configure_logging()` (`backend/app/core/logging.py`) emits JSON logs with `request_id` correlation and `_redact_sensitive_text()`, but neither `create_app()` (`main.py`), `run_server()` (`__main__.py`), nor `kb.py` calls it. **Likely fix:** Wire `configure_logging()` into application/CLI entrypoints (keeping unit-test isolation).
- **AUDIT-028 (Gap 5) — Cleanup holds database transactions across Redis calls** *(Medium — Status: Open):* `cleanup_expired_anonymous_sessions()` (`backend/app/services/auth_service.py`) keeps an implicit SQLAlchemy transaction open across `redis.get()` checks during stale fallback loops and zero-row deletions. **Likely fix:** Scope each DB query/deletion to short explicit `async with session.begin():` blocks separate from Redis I/O.
- **AUDIT-029 (Gap 6) — Synchronous PDF parsing & unconfigured embedding HTTP timeouts** *(Medium — Status: Open):* `parse_and_chunk_bytes()` (`pypdf.PdfReader`) runs on the async event loop, and OpenAI/Gemini/OpenAI-compatible embedding clients configure no HTTP request timeout, `max_retries=0`, or overall ingestion deadline. **Likely fix:** Offload parsing/chunking with `asyncio.to_thread()` and add explicit provider HTTP timeouts, bounded retries, and ingestion deadlines.
- **AUDIT-030 (Gap 9) — Whitespace `EMBEDDING_MODEL` in adapters & Windows backslash filenames** *(Low — Status: Open):* While `_LazyEmbeddingProvider.model_name` now strips whitespace before default fallback, `Settings.embedding_model`, `OpenAICompatibleEmbeddingProvider`, and `Qwen3LocalEmbeddingProvider` still accept whitespace-only strings (`""`), and `detect_source_format()` (`Path(filename.strip()).name`) does not strip Windows `\` prefixes on Linux. **Likely fix:** Normalize/strip `embedding_model` in `Settings` and normalize `\` to `/` before extracting basename.
- **AUDIT-031 (Gap 10c) — Rate limits charged on idempotent chat replays** *(Low — Status: Open):* `ChatService.send_message()` (`backend/app/services/chat_service.py`) charges `enforce_session_request_limits` before checking `ChatRequest` for completed idempotent replays or `MESSAGE_IN_PROGRESS` (`409`). **Likely fix:** Decide and document whether completed replays bypass session quota before writing `ChatService` policy updates.
---

#### AUDIT-009 — Concurrent ingestion can exceed knowledge-base quotas

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified against live PostgreSQL `FOR UPDATE` quota races on 2026-12-15)*

**Severity:** Medium. **Status:** Fixed on 2026-12-15.

**Evidence & fix:** Embeddings run outside DB transactions, and all knowledge write paths acquire `_lock_bot()` (`SELECT ... FOR UPDATE`) before rechecking document and chunk limits and writing atomically.

**Source:** [knowledge_service.py](../../backend/app/services/knowledge_service.py#L73-L80).

---

## Follow-up gaps identified in post-Phase 6.3 codebase review (2026-12-16)
#### AUDIT-026 — Concurrent filename conflicts raise unhandled `IntegrityError`

A post-Phase 6.3 codebase audit at commit `761fe12` identified eight additional unrecorded gaps (`AUDIT-033` through `AUDIT-040`) across the newly exported SDK root, LLM adapters, local demo host/container, KB CLI, settings validation, and BOM handling.
- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified against live PostgreSQL on 2026-12-15)*

- **AUDIT-033 — Concurrent `ApiClient` calls share an unscoped `tokenUpdate` slot** *(High — Status: Open):* [ApiClient](../../sdk/src/transport.ts#L83) is now exported from the [package root](../../sdk/src/index.ts#L2) for direct use without `Chatbot`'s serial queue, but [ensureFreshToken()](../../sdk/src/transport.ts#L204-L232) and [replaceAuthenticatedToken()](../../sdk/src/transport.ts#L259-L278) coalesce onto one unscoped `this.tokenUpdate` promise without recording `targetConversationId` or update kind. Running `Promise.all([client.getMessages("conv-A"), client.createConversation()])` on an expired authenticated token sends `POST /api/v1/conversations` with the `conv-A`-scoped token (`403 FORBIDDEN`), and an overlapping `renewAuthenticatedSession("conv-A")` during an unbound `refreshCurrentToken()` throws a false scope mismatch. Additionally, `this.conversationId` in [ApiClient](../../sdk/src/transport.ts#L82) is write-only and never read. **Likely fix:** Track the requested scope and update kind alongside `this.tokenUpdate` (or serialize incompatible token updates), add mismatched-scope concurrency tests, and remove the unused `this.conversationId` field.
- **AUDIT-034 — Non-OpenAI LLM adapters omit HTTP timeouts and `max_retries=0`** *(Medium — Status: Open):* Unlike [OpenAIProvider](../../backend/app/integrations/openai_provider.py#L19-L34) (`timeout=90.0`, `max_retries=0`), [AnthropicProvider](../../backend/app/integrations/anthropic_provider.py#L32), [OpenRouterProvider](../../backend/app/integrations/openrouter_provider.py#L32), and [GeminiProvider](../../backend/app/integrations/gemini_provider.py#L28) configure neither explicit HTTP request timeouts nor `max_retries=0`. `AsyncAnthropic` and `OpenRouterProvider`'s `AsyncOpenAI` default to `max_retries=2` and a 600s read/write timeout, risking duplicate billable LLM requests or exhausting `ChatService`'s 120s generation deadline instead of failing fast to `502` and letting callers retry safely with `request_id`. *(Separate from `AUDIT-029`, which tracks embedding clients only.)* **Likely fix:** Configure `90.0s` HTTP timeouts and `max_retries=0` across `AnthropicProvider`, `OpenRouterProvider`, and `GeminiProvider` (`http_options`), updating constructor assertions in [test_ai_provider.py](../../backend/tests/unit/test_ai_provider.py#L186-L189).
- **AUDIT-035 — Demo host settings normalization, route/loopback matching, unused TLS dependency, and container `node_modules` gaps** *(Medium — Status: Open):*
  - [vite.config.mjs](../../demo/vite.config.mjs#L12-L24) passes `process.env.* ?? settings.*` without trimming or coercing empty strings: blank `DEMO_BOT_ID=` overrides `defaultBot` in [sessionMiddleware](../../demo/server/session.mjs#L14) (`{"bot_id":""}` -> `502`), blank `DEMO_API_ENDPOINT=` throws `TypeError: Invalid URL` at startup, and reading `/run/secrets/installation_api_key` or `key` without `.trim()` causes trailing `\n`/`\r` to fail `fetch` header validation (`502`) and lets `" " * 32` pass `key.length < 32`.
  - [sessionMiddleware](../../demo/server/session.mjs#L23) checks `req.url !== "/demo/session"` (missing query strings such as `/demo/session?v=1`) and omits `[::1]:${port}` and `https:` from `hosts`/`origin` even though `localEndpoint()` allows both.
  - [demo/package.json](../../demo/package.json#L16) includes unused `@vitejs/plugin-basic-ssl`, and [demo/Dockerfile](../../demo/Dockerfile#L18-L24) copies all build `node_modules` (including `devDependencies` and the dangling `@chatbot-platform/sdk -> ../../sdk` symlink without `/workspace/sdk`) into the runtime stage.
  **Likely fix:** Trim and normalize non-empty `key`/`endpoint`/`botId` (validating `botId` UUID and trimmed `key`), match pathname cleanly, align loopback `hosts`/scheme checks, remove unused `@vitejs/plugin-basic-ssl`, and ship only runtime preview dependencies without dangling workspace symlinks in `demo/Dockerfile`.
- **AUDIT-036 — `Chatbot` leaks `TypeError` on blank `conversation_id` and silently ignores anonymous scope; `ApiClient` omits `bot_id`/`token` checks** *(Medium — Status: Open):* In [Chatbot](../../sdk/src/client.ts#L43-L57), passing whitespace/empty `options.conversation_id` reaches [ConversationStore](../../sdk/src/conversation_store.ts#L172-L178) and throws an untyped `TypeError` instead of `ChatbotError("INVALID_REQUEST", ...)`, padded `conversation_id` triggers a false mismatch before trimming, and passing `conversation_id` with an anonymous token is silently ignored instead of rejected. Meanwhile, [ApiClient](../../sdk/src/transport.ts#L85-L107) accepts blank `bot_id` and `token`. **Likely fix:** Trim and validate `options.conversation_id` (and reject it on anonymous sessions) with `INVALID_REQUEST` upfront in `Chatbot`, and reject empty trimmed `bot_id`/`token` in `ApiClient`.
- **AUDIT-037 — Operator KB CLI (`app.kb`) loads embeddings eagerly before validation, reads unbounded files, and lacks tests** *(Medium — Status: Open):* [kb.py](../../backend/app/kb.py#L75-L120) initializes `create_embedding_provider(settings)` before checking whether the file exists, checking `kb_max_document_bytes`, parsing `--metadata`, or checking `has_indexed_chunks` for `query` (causing missing/invalid arguments or empty-bot queries to instantiate/load `qwen3_local` models unnecessarily), reads entire files with `args.file_path.read_bytes()` before size limits are enforced (unlike [_read_bounded_upload](../../backend/app/api/v1/knowledge.py#L143)), and has zero unit or integration tests in `backend/tests/`. **Likely fix:** Reuse a lazy `EmbeddingProvider` wrapper in `kb.py`, enforce `is_file()` and a `max_bytes + 1` bounded read plus metadata validation prior to embedding initialization, and add focused CLI tests in `backend/tests/unit/test_kb.py`.
- **AUDIT-038 — `Settings` accepts whitespace-only secrets, required strings, and empty `allowed_origins`** *(Low — Status: Open):* Beyond `embedding_model` in `AUDIT-030`, [Settings](../../backend/app/core/config.py#L29-L65) accepts `" " * 32` for `jwt_secret`, `session_token_secret`, and `installation_api_key`, spaces for `operator_bootstrap_password` and `default_bot_*`/`database_url`/`redis_url`, and empty `allowed_origins: []` (wildcards remain tracked in `AUDIT-019`). **Likely fix:** Add Pydantic validators rejecting whitespace-only strings (enforcing minimum length after trimming) and empty `allowed_origins`.
- **AUDIT-039 — UTF-8 BOM (`\ufeff`) breaks `.json` KB uploads and skips first-line Markdown headings** *(Low — Status: Open):* [parse_and_chunk_bytes()](../../backend/app/services/knowledge_chunking.py#L130-L135) decodes text uploads with `"utf-8"`, retaining `\ufeff` so valid UTF-8-with-BOM `.json` files fail `json.loads()` (`Invalid JSON document.`) and first-line `# Heading` lines in `.md` files miss [`_MARKDOWN_HEADING_RE`](../../backend/app/services/knowledge_chunking.py#L367-L370). **Likely fix:** Decode UTF-8 text uploads with `"utf-8-sig"` and add BOM unit tests to `test_knowledge_chunking.py`.
- **AUDIT-040 — Unused `get_installation_credential` dependency remains in auth dependencies** *(Low — Status: Open):* [`get_installation_credential`](../../backend/app/api/dependencies.py#L81-L95) is no longer referenced by any route (`/auth/session_token` uses `get_session_token_caller`) and is exercised only by [test_auth_dependencies.py](../../backend/tests/unit/test_auth_dependencies.py#L61-L103). **Likely fix:** Remove the unused dependency and its isolated tests unless a dedicated installation-key-only endpoint is planned.
**Severity:** Medium. **Status:** Fixed on 2026-12-15 (`PRE-DEMO-001`).

**Evidence & fix:** Locked duplicate create/rename filename checks under `_lock_bot()` and translated `uq_knowledge_documents_bot_filename` `IntegrityError` into `KnowledgeDocumentConflictError` (`409`).

**Sources:** [knowledge_service.py](../../backend/app/services/knowledge_service.py#L82-L85),
[knowledge_service.py](../../backend/app/services/knowledge_service.py#L271-L289).

---

### Resolved — SDK Resilience & Widget Error Recovery


- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified
**Severity:** Medium. **Status:** Fixed on 2026-12-11.


**Source:** [transport.ts](../../sdk/src/transport.ts#L310-L337).
- [x] Implemented
- [x] Verified (automated / focused checks)

**Evidence & fix:** Replacement tokens for a resumed conversation must carry the matching `conversation_id` claim (`(replacementClaims.conversation_id ?? undefined) !== targetConversationId`), while creating/resetting conversations uses the unbound flow.

**Sources.** [transport.ts](../../sdk/src/transport.ts#L172-L174),

---

- [x] Implemented
- [ ] Live tests verified

**Severity:** Medium. **Status:** Fixed in Phase 5.4 on 2026-12-12.

---


#### AUDIT-015 — The live-test guide can continue after a prerequisite or check fails
- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(stubbed failure checks passed; full live guide run not repeated since edit)*

---


- [x] Implemented

**Status:** Resolved in documentation on 2026-12-16 (`DOC-SYNC-001`).

**Resolution:** Historical [route list](../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md#9-api-design) and [example](../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md#stream-a-response) mark streaming as future work aligned with the v0.2 roadmap.

| Check | Observed result |
| SDK `vitest run` | 23 tests passed across 2 files |
| SDK `tsc --noEmit` | Passed |
| Focused database-test retry outside the sandbox | Same PostgreSQL driver restriction |
| Backend `python -m ruff check app tests` | Passed |
| Backend `python -m mypy app` | Could not start successfully because Application Control blocked a required DLL |
| `git diff --check` after the review | Passed; source worktree remained clean |

This historical sequence reflects the original 2026-12-08 audit priorities; use
4. Bound long-conversation processing and enforce embedding compatibility through `AUDIT-007` and `AUDIT-008`.
5. Complete SDK timeout handling, outer CORS coverage, and local-model lifecycle work in `AUDIT-010` through `AUDIT-012`.
7. Align error contract, request limits, and CORS policy in `AUDIT-016`, `AUDIT-017`, and `AUDIT-019`; cover bootstrap concurrency (`AUDIT-018`) and address reproducibility/readiness (`AUDIT-020`, `AUDIT-021`).
8. Reconcile streaming documentation (`AUDIT-022`) and follow the master plan for deployment and publishing (`AUDIT-023`, `AUDIT-024`).
