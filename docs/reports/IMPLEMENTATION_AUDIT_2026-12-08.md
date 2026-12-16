# Implementation audit and follow-ups

Original review: 2026-12-08 (IST), commit `c4b8eed3062620f160fc9d3d4a828e462c88f102`,
covering the implemented backend and SDK through Phases 4.1 and 4.2.

Follow-up review: 2026-12-10 (IST), commit `5a321cb191cb440939a4192d80fb73a7617c2acb`,
covering the Phase 1–4 implementation, live-test guide, and remaining items from
the technical documentation review.

Documentation review on 2026-12-16 at `9184211` updated AUDIT-022–024
and recorded AUDIT-032. Findings below describe the issues as originally
observed. Use the [remediation checklist](#remediation-checklist) for current
disposition. See the
[status record](../agent-context/STATUS.md#tracked-work-items) for verification
of AUDIT-001–007, AUDIT-009–011, AUDIT-013–015, AUDIT-020, and PRE-DEMO-001.

This note records the findings from the implementation review, their observed
or likely impact, and possible solutions. The solutions are proposals, not
approved changes to implementation scope or phase order. The
[master implementation plan](../../MASTER_IMPLEMENTATION_PLAN.md) remains the
implementation authority.

Source line references use the original review commit for AUDIT-001 through
AUDIT-012 and the follow-up commit for AUDIT-013 through AUDIT-024.
Reproductions were isolated checks during the review, not committed regression
tests. A finding marked **code review** has an identified implementation path
but has not necessarily been reproduced under production conditions. Mocked concurrency checks do not
replace PostgreSQL concurrency verification. This audit cannot establish the
absence of other defects.

## Findings at a glance

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| AUDIT-001 | High | Oversized FAQ entries can hang the API worker | Guarded reproduction |
| AUDIT-002 | High | Unauthenticated uploads consume resources before rejection | In-process HTTP reproduction |
| AUDIT-003 | High | Operator login lacks throttling and blocks the event loop during bcrypt | Code review |
| AUDIT-004 | High | Reindexing can overwrite a concurrent document update | Mocked concurrency reproduction |
| AUDIT-005 | High | Failed chat requests leave partial history; retries duplicate messages | Isolated SQLite reproduction |
| AUDIT-006 | High under load | Database connections remain held during AI calls | Open transaction reproduced; load impact inferred |
| AUDIT-007 | High for long conversations | History and model input grow without bounds | Code review; previously documented debt |
| AUDIT-008 | Medium | Retrieval can mix incompatible embedding models | Code review |
| AUDIT-009 | Medium | Concurrent ingestion can exceed knowledge-base quotas | Mocked concurrency reproduction |
| AUDIT-010 | Medium | SDK token-provider callbacks can wait indefinitely | SDK reproduction |
| AUDIT-011 | Medium | Unexpected 500 responses lack CORS headers | In-process HTTP reproduction |
| AUDIT-012 | Medium | Local Qwen models initialize repeatedly during requests | Code review; no model benchmark |
| AUDIT-013 | Medium | Authenticated resumption accepts a token without a conversation binding | Mocked SDK reproduction |
| AUDIT-014 | Medium | End chat cannot retry after a transient request failure | Mocked SDK reproduction |
| AUDIT-015 | Low | The live-test guide can continue after a prerequisite or check fails | Guide review |
| AUDIT-016 | Medium | OpenAPI advertises a different validation error schema from the API | Generated OpenAPI and in-process HTTP check |
| AUDIT-017 | Medium | Conversation metadata and other JSON routes lack dedicated body limits | Schema and middleware review |
| AUDIT-018 | Verification gap | Bootstrap has no concurrent PostgreSQL acceptance test | Startup code and live runner review |
| AUDIT-019 | Medium | CORS settings accept wildcard origins with credentials enabled | Settings check and middleware review |
| AUDIT-020 | Medium | Fresh dependency installs can resolve different versions | Manifest and CI review |
| AUDIT-021 | Medium | Readiness has no overall deadline or separate liveness probe | Health endpoint and client review |
| AUDIT-022 | Documentation (resolved) | Historical streaming examples conflict with the v0.2 roadmap | Plan and guide review |
| AUDIT-023 | Planned, Phase 8 | Production API container, readiness, and service security | Master plan and Compose review |
| AUDIT-024 | Planned, Phases 6 and 8 | Package-root API, public release, and installation guide | Manifest, exports, and master plan review |
| AUDIT-025 | High (Fixed, PRE-DEMO-001) | Unthrottled session refresh & unbounded anonymous lifetime | Repro & code review; verified against live Redis on 2026-12-15 |
| AUDIT-026 | Medium (Fixed, PRE-DEMO-001) | Concurrent filename conflicts raise unhandled IntegrityError (500) | Verified against live PostgreSQL on 2026-12-15 |
| AUDIT-027 | High (Open, Tier 2) | configure_logging() JSON formatting & credential redaction unused at runtime | App init inspection |
| AUDIT-028 | Medium (Open, Tier 2) | Anonymous session cleanup holds DB transactions open across Redis calls | Cleanup loop transaction inspection |
| AUDIT-029 | Medium (Open, Tier 2) | Sync pypdf/text extraction blocks event loop; embedding HTTP clients lack timeouts | Code review |
| AUDIT-030 | Low (Open, Tier 2) | Blank EMBEDDING_MODEL bypasses fallback in adapters; Windows path separators in names | Config/chunker reproduction |
| AUDIT-031 | Low (Open, Tier 2) | Chat rate limits charged before completed replay or 409 in-progress checks | ChatService flow review |
| AUDIT-032 | Verification blocker | Phase 1–4 backend check expects the old schema | Runner and migrations compared on 2026-12-16 |

The following cross-reference covers the remaining items from the
[Technical Documentation Issues Report](TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md).

| Original finding | Audit entry |
|---|---|
| 6 and 7 — Duplicate sends and partial writes | AUDIT-005 |
| 10 — Streaming scope and examples | AUDIT-022 |
| 11 — History and model context limits | AUDIT-007 |
| 12 — Error contract | AUDIT-016 |
| 13 — Request and metadata limits | AUDIT-017 |
| 14 — Concurrent bootstrap verification | AUDIT-018 |
| 15 — Explicit origins | AUDIT-019 |
| 17 and 18 — Production startup and service isolation | AUDIT-023 |
| 19 — Repeatable installs | AUDIT-020 |
| 20 — Health and readiness | AUDIT-021 |
| 21 — Package and release instructions | AUDIT-024 |

## Remediation checklist

Each finding tracks three progressive stages matching [STATUS.md](../agent-context/STATUS.md#tracked-work-items) and the [master implementation plan](../../MASTER_IMPLEMENTATION_PLAN.md) (`Implemented` -> `Verified` via automated/focused checks -> `Live verified` against real services where applicable). Checkboxes summarize recorded status; [STATUS.md](../agent-context/STATUS.md) remains the evidence log.

- **AUDIT-001** — Oversized FAQ entries can hang the API worker *(High)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified
- **AUDIT-002** — Unauthenticated uploads consume resources before rejection *(High)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified
- **AUDIT-003** — Operator login lacks throttling and blocks the event loop during bcrypt *(High)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(Redis `_LOGIN_SCRIPT` verified against `redis:7` on 2026-12-15)*
- **AUDIT-004** — Reindexing can overwrite a concurrent document update *(High)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(verified against live PostgreSQL `pgvector` races on 2026-12-15)*
- **AUDIT-005** — Failed chat requests leave partial history; retries duplicate messages *(High)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(verified on disposable PostgreSQL 16 on 2026-12-11 and 2026-12-15)*
- **AUDIT-006** — Database connections remain held during AI calls *(High under load)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(Linux suite on disposable PostgreSQL 16 on 2026-12-12)*
- **AUDIT-007** — History and model input grow without bounds *(High for long conversations)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(PostgreSQL `(created_at, id)` cursor SQL verified on 2026-12-15)*
- **AUDIT-008** — Retrieval can mix incompatible embedding models *(Medium)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-009** — Concurrent ingestion can exceed knowledge-base quotas *(Medium)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(verified against live PostgreSQL `FOR UPDATE` quota races on 2026-12-15)*
- **AUDIT-010** — SDK token-provider callbacks can wait indefinitely *(Medium)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified
- **AUDIT-011** — Unexpected 500 responses lack CORS headers *(Medium)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified
- **AUDIT-012** — Local Qwen models initialize repeatedly during requests *(Medium)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-013** — Authenticated resumption accepts a token without a conversation binding *(Medium)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified
- **AUDIT-014** — End chat cannot retry after a transient request failure *(Medium)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified
- **AUDIT-015** — The live-test guide can continue after a prerequisite or check fails *(Low)*
  - [x] Implemented
  - [x] Verified
  - [ ] Live verified *(stubbed guide failure checks passed; full live guide run not repeated since edit)*
- **AUDIT-016** — OpenAPI advertises a different validation error schema from the API *(Medium)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-017** — Conversation metadata and other JSON routes lack dedicated body limits *(Medium, Phase 7.5)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-018** — Bootstrap has no concurrent PostgreSQL acceptance test *(Verification gap)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-019** — CORS settings accept wildcard origins with credentials enabled *(Medium, Phase 7.5)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-020** — Fresh dependency installs can resolve different versions *(Medium)*
  - [x] Implemented
  - [x] Verified *(reproducible clean Linux/Windows/SDK/demo installs passed)*
  - [ ] Live verified *(N/A — install and CI reproducibility task)*
- **AUDIT-021** — Readiness has no overall deadline or separate liveness probe *(Medium)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-022** — Historical streaming examples conflict with the v0.2 roadmap *(Documentation)*
  - [x] Marked the historical route and example as v0.2 proposals.
  - [x] Verified against the current API contract and roadmap. No runtime change.
- **AUDIT-023** — Production API container, readiness, and service security *(Planned, Phase 8)*
  - [x] Verified the local API image and Compose startup in `LOCAL-API-001`.
  - [ ] Implemented for production
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-024** — Package-root API, public release, and installation guide *(Phases 6.1–6.2 complete; Phase 8 planned)*
  - [ ] Implemented *(Phases 6.1–6.2 exported; Phase 8 publishing remaining)*
  - [x] Verified *(Phases 6.1–6.2 ESM/CJS/NodeNext and clean consumer tarball checks passed)*
  - [x] Verified the local demo with the private package in Phase 6.3.
  - [ ] Live verified *(registry release pending Phase 8)*
- **AUDIT-025** — Unthrottled session refresh & unbounded anonymous lifetime *(High)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(Redis `_REFRESH_SESSION_SCRIPT` verified against `redis:7` on 2026-12-15)*
- **AUDIT-026** — Concurrent filename conflicts raise unhandled IntegrityError *(Medium)*
  - [x] Implemented
  - [x] Verified
  - [x] Live verified *(verified against live PostgreSQL on 2026-12-15)*
- **AUDIT-027** — `configure_logging()` JSON formatting & credential redaction unused at runtime *(High, Tier 2)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-028** — Anonymous session cleanup holds DB transactions open across Redis calls *(Medium, Tier 2)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-029** — Sync `pypdf`/text extraction blocks event loop; embedding HTTP clients lack timeouts *(Medium, Tier 2)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-030** — Blank `EMBEDDING_MODEL` bypasses fallback in adapters; Windows path separators in names *(Low, Tier 2)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-031** — Chat rate limits charged before completed replay or `409` in-progress checks *(Low, Tier 2)*
  - [ ] Implemented
  - [ ] Verified
  - [ ] Live verified
- **AUDIT-032** — Phase 1–4 backend runner schema assertions *(Verification blocker)*
  - [ ] Align the assertions with the current migration and table set.
  - [ ] Verify the backend and headless SDK flow on a fresh disposable stack.

## AUDIT-001 — Oversized FAQ entries can hang the API worker

**Severity:** High. **Status:** Fixed. Long FAQ answers split with strict forward progress and zero overlap.

**Evidence and cause:** `_chunk_qa_pairs()` splits a question/answer block larger
than 1,800 characters using `_split_oversized_block(..., overlap_chars=0)`.
After advancing to `end`, the splitter's final adjustment moves the offset
backward. For a valid FAQ with a 2,000-character answer, a guarded reproduction
observed successive offsets `[0, 0, 0, 0]` and stopped execution safely.

**Impact:** An ordinary operator upload or reindex can enter an unbounded loop.
Because chunking runs synchronously in the request path, it can block the API
worker and accumulate memory. This is an authorized-upload failure, not evidence
that an unauthenticated caller can invoke chunking.

**Likely solution:** Make every iteration advance strictly beyond the prior
offset. For zero overlap, use `start = end` without moving it backward. Validate
chunk parameters and retain a progress invariant for other overlap values.
Moving expensive parsing off the event loop is additional protection, but does
not fix this algorithmic defect.

**Regression checks:** Cover FAQ blocks below, at, and above the chunk limit;
long text without spaces; Unicode; and zero/nonzero overlap. Assert termination,
chunk-size bounds, and preservation of source content. Use a guard or bounded
subprocess for the failing case so a regression cannot hang the test suite.

**Source:** [knowledge_chunking.py](../../backend/app/services/knowledge_chunking.py#L573),
`_split_oversized_block()`; its FAQ call site is at line 453.

## AUDIT-002 — Unauthenticated uploads consume resources before rejection

**Severity:** High. **Status:** Fixed. Operator authentication precedes parsing. Both declared and streamed multipart sizes are bounded.

**Evidence and cause:** FastAPI parses the multipart body before resolving the
route's authentication dependencies. `_read_bounded_upload()` runs after that
parsing. An in-process request without credentials spooled **6,291,456 bytes
(6 MiB)** before returning 401, although the default document limit is 5 MiB.
The existing body-size middleware applies only to chat-message POST requests.

**Impact:** The document limit protects later processing, but does not bound
the resources consumed while receiving an unauthenticated upload. Large or
concurrent requests can consume temporary storage, memory, and worker capacity.
The reproduction did not persist an unauthorized knowledge document.

**Likely solution:** Add a route-aware ASGI request-body limit before multipart
parsing. Enforce both declared and actually received sizes, including requests
without `Content-Length`. Set a total request allowance that accounts for the
file, bounded metadata, and multipart overhead; also constrain file/part counts.
Where practical, reject invalid authentication from headers before parsing the
body. Merely rearranging FastAPI dependency arguments will not achieve this.
An ingress/proxy limit can provide an additional boundary when deployed.

**Regression checks:** Exercise missing/invalid credentials, oversized declared
length, streamed bodies, multiple files, and oversized metadata. Instrument
received/spooled bytes to prove rejection happens before the complete oversized
body is buffered. Preserve valid uploads and normalized error/CORS responses.

**Sources:** [knowledge.py](../../backend/app/api/v1/knowledge.py#L44),
`_read_bounded_upload()` and upload routes;
[middleware.py](../../backend/app/core/middleware.py#L24).

## AUDIT-003 — Operator login lacks throttling and blocks during bcrypt

**Severity:** High. **Status:** Fixed on 2026-12-15. Login checks three atomic Redis counters before lookup and runs bcrypt off the event loop; `_LOGIN_SCRIPT` verified against live `redis:7`.

**Evidence and cause:** `/auth/login` does not use a request limiter. The existing
session-based limiter cannot protect unauthenticated login attempts.
`login_user()` calls synchronous `verify_password()` directly from an async
handler; that function performs bcrypt verification.

**Impact:** Repeated attempts against the operator account are not throttled by
the application. Password checks also occupy the worker's event-loop thread,
delaying unrelated requests. External gateway protections, if any, were not
verified by this review.

**Likely solution:** Apply atomic login-specific limits before bcrypt, using a
combination of trusted client-address information, normalized account identity,
and an installation-wide bound. Use bounded temporary penalties rather than an
easy-to-trigger permanent account lockout. Offload bcrypt to bounded worker
threads. Keep generic authentication errors and exclude credentials from logs.

**Regression checks:** Mock Redis and password verification; verify repeated
failures reach 429 before another bcrypt call, shared limits work across workers,
expiry/backoff behaves correctly, and forged proxy headers cannot bypass limits.
Check that concurrent password verification does not block the event loop.

**Sources:** [auth.py](../../backend/app/api/v1/auth.py#L44), `login()`;
[auth_service.py](../../backend/app/services/auth_service.py#L138), `login_user()`;
[security.py](../../backend/app/core/security.py#L41), `verify_password()`.

## AUDIT-004 — Reindexing can overwrite a newer document update

**Severity:** High. **Status:** Fixed on 2026-12-15. Reindex skips changed and deleted snapshots under the bot lock; verified against concurrent PostgreSQL updates and deletions.

**Evidence and cause:** `reindex_bot()` snapshots document content and metadata,
computes embeddings, then passes that old snapshot to
`replace_document_with_chunks()`. It does not verify that the document version
still matches. A mocked concurrency reproduction saved a newer policy while
embedding was underway; reindex subsequently restored the old policy and
reported success.

**Impact:** An operator update can be silently lost. Preventing only the raw-text
overwrite would be insufficient if stale embeddings were still attached to the
newer document.

**Likely solution:** Capture a document version/content fingerprint with the
snapshot. Before replacing chunks, acquire an appropriate short-lived database
lock or perform an atomic version-checked update. If the version changed, skip
with a conflict result or retry from a fresh snapshot. Commit chunk replacement
and version changes together. Reindex should normally update index data without
rewriting unchanged document content or metadata.

**Regression checks:** Interleave reindex with update, deletion, and another
reindex. Assert newer content and its matching embeddings survive and conflicts
are reported accurately. Add real PostgreSQL concurrency verification to the
consolidated acceptance flow for the approved remediation scope.

**Source:** [knowledge_service.py](../../backend/app/services/knowledge_service.py#L392),
snapshot creation and the replacement call at line 432.

## AUDIT-005 — Partial chat writes and retries duplicate messages

**Severity:** High. **Status:** Fixed on 2026-12-11.
**Previously documented debt:** Yes.

**Current behavior.** The SDK generates a request UUID for each send. Use
`send_message(content, request_id)` to reuse a UUID for an explicit retry, or
send it as `request_id` in a direct API call. A completed request replays the
saved message pair. An active duplicate returns `MESSAGE_IN_PROGRESS` with
`Retry-After`. Reusing the ID for different content returns `IDEMPOTENCY_CONFLICT`.
The backend saves both messages in one transaction. A failed attempt releases
its lease and a crashed attempt becomes retryable after 180 seconds. Recovery
after a crash can repeat provider work before the pair is committed. Apply
migration `20261211_04` before running the updated backend.

**Evidence and cause:** The user message commits before knowledge retrieval and
LLM generation. Failure afterward leaves the message stored, with no pending,
completed, or failed request state. The message contract has no idempotency key.
An isolated SQLite reproduction using the real message-persistence path and a
failing provider left two identical user messages after two attempts.

**Impact:** Provider failures leave unanswered history entries. Retrying after
a failure or an ambiguous timeout can create duplicate user messages, duplicate
generation, and additional provider charges. A lost HTTP response does not prove
that server processing failed.

**Likely solution:** Introduce a client-generated request ID, reused for retries
of the same logical message and uniquely constrained within the authorized
conversation. Persist a request lifecycle and its result. Replays of completed
requests should return the saved result; concurrent duplicates should share or
observe the same in-progress operation. Reject reuse with different content.
Define retry behavior for failed requests and crash recovery explicitly. Use
short transactions; do not hold a database transaction throughout generation.

Database idempotency alone cannot guarantee exactly one external provider call
across every crash or ambiguous provider response. Use provider idempotency when
available and document the remaining recovery semantics.

**Regression checks:** Cover retrieval failure, generation failure, assistant
write failure, response loss after commit, concurrent duplicate requests,
repeated request IDs with different content, and recovery of abandoned work.

**Sources:** [chat_service.py](../../backend/app/services/chat_service.py#L67);
[conversation_service.py](../../backend/app/services/conversation_service.py#L166);
[message.py](../../backend/app/models/message.py).

## AUDIT-006 — Database connections stay held during AI calls

**Severity:** High under load. **Status:** Fixed on 2026-12-12.

Chat reads history and searches the knowledge base in short transactions.
Query embedding and reply generation run after the relevant connection is
returned to the pool. Before saving the message pair, chat rechecks session
activity, conversation access, and the request lease.

After reserving a request, chat has a 120-second budget for loading context and
generating the reply. Knowledge retrieval has a 30-second limit within that
budget. The OpenAI generation adapter sets a 90-second HTTP timeout and zero
SDK retries. Any retries inside other adapters count toward the chat deadline.
The application makes one generation attempt per lease, so a client that times
out can retry using the same request ID. A local Qwen operation already running
in a worker thread may finish after the request times out, with no database
connection held.

**Evidence and cause:** After committing the user message, `session.refresh()`
and history reads start another transaction. Embedding and LLM calls run before
that transaction ends. An isolated SQLAlchemy/SQLite reproduction confirmed an
open transaction during the provider call. The engine uses default pool sizing;
the installed SQLAlchemy pool defaults were five connections plus ten overflow.

The installed OpenAI client defaults observed during the review were a
600-second read timeout and two retries. The adapter does not override them;
the browser SDK defaults to a 30-second request timeout. These are observations
of the reviewed environment, not guarantees for every dependency version.

**Impact:** Slow external services can occupy the pool and delay authentication,
health checks, and other database operations. Browser requests may time out
while backend processing continues. Pool exhaustion under load was inferred
from the code and defaults, not demonstrated by a load test.

**Likely solution:** Read and authorize in short transactions, copy required
values into plain typed objects, and release the database connection before
external calls. Open a short transaction to finalize the result, with suitable
checks for intervening deletion or session changes. Define bounded provider
timeouts and retries within a documented end-to-end deadline. Increasing pool
size alone does not resolve the resource-lifetime problem.

**Regression checks:** With a paused fake provider, verify no database
connection remains checked out. Exercise concurrent slow requests, timeout and
cancellation paths, and session end/deletion during generation. Verify pool
behavior against PostgreSQL in the consolidated acceptance flow.

**Sources:** [conversation_service.py](../../backend/app/services/conversation_service.py#L167);
[chat_service.py](../../backend/app/services/chat_service.py#L76);
[session.py](../../backend/app/database/session.py#L19);
[openai_provider.py](../../backend/app/integrations/openai_provider.py).

## AUDIT-007 — History and model input grow without bounds

**Severity:** High for long conversations. **Status:** Fixed. History uses an exclusive message ID cursor. Generation reads up to 40 rows and trims older turns to a character budget.
**Previously documented debt:** Yes.

**Evidence and cause:** `list_for_conversation()` selects every message without
pagination. Chat generation loads that entire history and passes it to the LLM.
The retrieved-knowledge character cap does not limit conversation history.

**Impact:** Long conversations increase database work, HTTP response size,
provider input cost, and latency. Once a provider's context limit is exceeded,
later requests can continue failing because the stored history keeps growing.

**Likely solution:** Separate paginated history browsing from generation-context
selection. Add stable cursor pagination and maximum page sizes. Build model
input within an explicit budget that reserves space for system instructions,
retrieved context, and output; select recent relevant turns or introduce a
defined summarization policy. Exclude failed/pending turns according to the
message lifecycle. Keep provider-specific budgeting behind backend contracts.

**Regression checks:** Use long histories to check pagination ordering,
boundary duplicates, bounded generation context, preservation of system
instructions and recent turns, and continued operation after truncation.

**Sources:** [message_repository.py](../../backend/app/database/repositories/message_repository.py#L41);
[chat_service.py](../../backend/app/services/chat_service.py#L35);
[llm_service.py](../../backend/app/services/llm_service.py).

## AUDIT-008 — Retrieval can mix incompatible embedding models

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
error. For model migrations, build a new index version and switch atomically
only when ready, retaining the old working version until then.

**Regression checks:** Switch providers/models with unchanged dimensions;
simulate partial reindex failure; verify incompatible vectors are not silently
mixed; and test activation and rollback of an index version.

**Sources:** [knowledge_service.py](../../backend/app/services/knowledge_service.py#L496);
[knowledge_repository.py](../../backend/app/database/repositories/knowledge_repository.py#L177);
[knowledge.py model](../../backend/app/models/knowledge.py#L56).

## AUDIT-009 — Concurrent ingestion can exceed knowledge-base quotas

**Severity:** Medium. **Status:** Fixed on 2026-12-15. All knowledge writes lock the bot and recheck relevant quotas before mutation; verified against live PostgreSQL `pgvector` concurrency races.

**Evidence and cause:** Document/chunk counts are checked before embedding.
The read transaction is then rolled back, and writes proceed without reserving
capacity or rechecking under a shared lock. A mocked concurrency reproduction
saved two documents and two chunks for the same bot when both limits were one.

**Impact:** Parallel operator uploads can exceed configured storage/index bounds.
Update and reindex operations also need coordinated quota handling; fixing only
document creation would leave other races.

**Likely solution:** Compute embeddings outside database transactions, then take
a consistent per-bot database lock in a short write transaction. Recheck document
and chunk totals immediately before mutation and commit all changes atomically.
An atomic quota reservation/counter is another option, but needs reliable
release/recovery on failure. Process-local locks alone do not coordinate multiple
workers or the CLI.

**Regression checks:** Interleave creates, replacements, deletes, and reindexes
at quota boundaries. Assert totals never exceed limits and rejected operations
leave existing data intact. Verify locking with PostgreSQL during consolidated
acceptance; the audit's mocked reproduction did not test database locks.

**Source:** [knowledge_service.py](../../backend/app/services/knowledge_service.py#L224),
pre-embedding count checks and the later write path.

## AUDIT-010 — SDK token-provider callbacks can wait indefinitely

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

The SDK applies `request_timeout_ms` to each host token acquisition as well as
each HTTP request. Timed-out callbacks release the shared renewal state and
their late results are discarded.

**Evidence and cause:** `obtainReplacementToken()` directly awaits the host's
`token_provider()` callback. The request timeout is created inside `request()`,
after token acquisition. With `request_timeout_ms=10`, a never-resolving callback
left the operation pending after 100 ms, with zero HTTP fetch calls.

**Impact:** A stalled host callback can leave the chat loading indefinitely.
Other requests awaiting the shared token-update promise also remain blocked.
The configured timeout currently bounds HTTP requests, not token acquisition.

**Likely solution:** Define a bounded token-acquisition timeout or an overall
operation deadline. Convert expiry into a typed SDK error, release the shared
renewal state, and ignore late results from abandoned attempts. If cancellation
is added to the callback contract, treat it as cooperative rather than assuming
every callback will honor it. Preserve the rules against reviving anonymous or
inactive sessions.

**Regression checks:** Use fake timers for callbacks that never settle, resolve
late, or reject late. Check all concurrent waiters receive a bounded outcome,
late results do not replace the token, and later permitted attempts can recover.

**Source:** [transport.ts](../../sdk/src/transport.ts#L275),
`obtainReplacementToken()` and the timeout inside `request()`.

## AUDIT-011 — Unexpected 500 responses lack CORS headers

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

The full ASGI stack now applies configured CORS to unexpected errors and
exposes the request ID to allowed browser origins.

**Evidence and cause:** CORS is installed inside the framework's outer
unhandled-error middleware. Responses generated by that outer handler do not
pass back through CORS. An in-process request from an allowed origin to a
synthetic failing route returned 500 with `SERVER_ERROR` but no
`Access-Control-Allow-Origin` header.

**Impact:** A browser on the allowed host origin cannot read the intended error
payload and instead reports a CORS/network failure. This hides actionable
server errors from the SDK. The reproduced defect concerns unexpected 500s,
not a demonstrated failure of the normal 413 path.

**Likely solution:** Ensure CORS wraps the complete ASGI application, including
responses produced by unhandled-error middleware. Preserve access to the inner
FastAPI application for routing, dependency overrides, and lifecycle handling.
Keep the explicit origin allowlist and generic error payloads; do not solve this
by broadly permitting every origin.

**Regression checks:** Exercise unexpected 500s through the complete application
stack for allowed, disallowed, and absent origins. Also check normalized errors,
preflight behavior, request IDs, and absence of sensitive exception details.

**Sources:** [main.py](../../backend/app/main.py#L38), middleware registration;
[errors.py](../../backend/app/core/errors.py), `unhandled_exception_handler()`.

## AUDIT-012 — Local Qwen models initialize repeatedly during requests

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

**Sources:** [embedding_provider.py](../../backend/app/integrations/embedding_provider.py#L250);
[knowledge_service.py](../../backend/app/services/knowledge_service.py#L512).

## AUDIT-013 — Authenticated resumption accepts a token without a conversation binding

**Severity:** Medium. **Status:** Fixed on 2026-12-11.

A fresh host token must carry the requested conversation ID to resume a saved
chat. New conversations still accept an unbound host token.

**Evidence and cause.** The master plan calls for a fresh token bound to the
saved conversation. `Chatbot` asks the host token provider for that conversation,
but rejects a mismatched `conversation_id` claim only when the claim is present.
In a mocked SDK check, the provider returned a fresh token for the same bot and
actor with no `conversation_id` claim. The SDK accepted it and sent the history
request using that token.

**Impact.** A host integration that omits the binding can resume history with
an actor-scoped token even though the plan calls for a conversation-scoped one.
The backend still checks the token and conversation ownership.

**Likely solution.** When the provider is asked for a specific conversation,
require the replacement token's `conversation_id` to match it. Keep the
unbound token path for creating a new conversation. The backend continues to
enforce authorization.

**Regression checks.** Reject missing and mismatched conversation bindings
before the history request. Verify that a correctly bound token restores history
and that an unbound token can still be used to create or reset a conversation.

**Sources.** [client.ts](../../sdk/src/client.ts#L46),
[authenticated resumption contract](../../MASTER_IMPLEMENTATION_PLAN.md#L290).

## AUDIT-014 — End chat cannot retry after a transient request failure

**Severity:** Medium. **Status:** Fixed in Phase 5.4 on 2026-12-12.

`end_session()` now shares an in-flight request and keeps its successful
result. It clears the cached promise after rejection so the widget can retry
revocation with the same SDK token and keep the visit ended locally.
[Phase 5.4 verification](../agent-context/STATUS.md#p54-sdk-widget-feedback-001--add-loading-error-retry-and-end-chat-controls)
covers both the headless and browser flows.

**Evidence and cause.** The original `end_session()` cleared local state and
cached the promise for the server `DELETE`, including a rejected promise.
In a mocked SDK check, the first request failed with a network error. A second
call returned the same error and made no new HTTP request.

**Impact.** If the first request never reached the server, a visitor cannot
retry explicit revocation and deletion from that client. Anonymous data then
depends on the existing expiry cleanup. Local chat state stays cleared.

**Likely solution.** Share any pending End chat request and retain its successful
result. Release the cached promise after a failure so a later call can retry
the `DELETE`, while keeping the chat closed and using the current token without
renewal.

**Regression checks.** Simulate a failed `DELETE` followed by a successful retry.
Verify that concurrent calls share one in-flight request, repeated calls after
success remain idempotent, and retries never reopen the chat or renew the token.

**Sources.** [client.ts](../../sdk/src/client.ts#L192),
[anonymous session lifecycle](../../MASTER_IMPLEMENTATION_PLAN.md#L262).

## AUDIT-015 — The live-test guide can continue after a prerequisite or check fails

**Severity:** Low. **Status:** Resolved on 2026-12-13.

**Original evidence.** The PowerShell guide checked `$LASTEXITCODE` after the
final SDK runner. Earlier native commands could fail while installing
dependencies, running pytest and backend acceptance, or checking and building
the SDK. Under default PowerShell behavior, a later command could overwrite
the earlier nonzero exit code.

**Impact.** Following the guide can produce a successful final SDK result even
if an earlier acceptance step failed. The README also still describes Phase 2,
and the master plan leaves the implemented Phase 4 items unchecked, which makes
it harder to tell what has already been verified.

**Likely solution.** Check the exit code immediately after every required
native command and stop on failure. Keep environment and location restoration
in `finally`. Reconcile the README and the relevant plan checkboxes with the
recorded implementation and acceptance evidence.

**Regression checks.** Exercise the PowerShell sequence with an earlier command
that exits nonzero. Confirm that later acceptance commands do not run and that
cleanup can still remove the disposable resources. Confirm the normal sequence
reports pass only after all required commands succeed.

**Resolution.** Each PowerShell 7.4+ block now stops on a failed native command.
Failure injection verified that execution stops at failing setup, backend, SDK,
and browser commands, and that environment, directory, and cleanup handling
work after partial failures. [Live acceptance guide](../guides/phase-1-to-4-live-tests.md)

**Sources.** [Live-test guide](../guides/phase-1-to-4-live-tests.md#L57),
[README status](../../README.md#L10),
[Phase 4 checklist](../../MASTER_IMPLEMENTATION_PLAN.md#L651).

## AUDIT-016 — OpenAPI advertises a different validation error schema from the API

**Severity:** Medium. **Status:** Open.

**Evidence and impact.** All 11 error codes match between the backend and SDK.
The API returns the shared `ErrorResponse` envelope and carries the request ID
in `X-Request-ID`. Generated OpenAPI for chat POST still advertises FastAPI's
`HTTPValidationError` for 422, while an in-process validation request to login
returned the shared envelope with `INVALID_REQUEST`. A client generated from
the schema can expect a different response shape from the one it receives.

**Likely solution.** Document the normalized error schema and the implemented
HTTP status and code mappings. Document correlation through the response header.

**Regression checks.** Compare generated OpenAPI with representative runtime
validation and authentication errors. Verify that the backend and SDK code
declarations stay aligned.

**Sources.** [Error handlers](../../backend/app/core/errors.py#L39),
[chat route](../../backend/app/api/v1/chat.py#L63), [SDK error types](../../sdk/src/types.ts#L43).

## AUDIT-017 — Conversation metadata and other JSON routes lack dedicated body limits

**Severity:** Medium. **Status:** Open, with broader JSON limiting planned in Phase 7.5.

**Evidence and impact.** Chat enforces 4,000 characters and a 64 KiB request
body limit. The body limiter applies to message POSTs. Conversation creation
accepts a metadata dictionary without a dedicated size or depth limit. Other
JSON routes also lack the planned application-level limit. Large payloads can
consume memory during parsing or increase stored metadata size. The multipart
upload issue is tracked under AUDIT-002.

**Likely solution.** Apply the Phase 7.5 limit to the appropriate JSON routes
and decide what additional metadata limits the conversation contract needs.
Keep upload ceilings appropriate for multipart requests.

**Regression checks.** Cover valid metadata, the configured size and depth
boundaries, chunked request bodies, and normalized 413 responses. Reuse the
verified chat boundary cases when testing the generalized limiter.

**Sources.** [Conversation schema](../../backend/app/schemas/conversation.py#L7),
[Limiter route match](../../backend/app/core/middleware.py#L58),
[Phase 7.5](../../MASTER_IMPLEMENTATION_PLAN.md#L838).

## AUDIT-018 — Bootstrap has no concurrent PostgreSQL acceptance test

**Status:** Verification pending.

**Evidence and impact.** Startup uses stable IDs and PostgreSQL conflict
handling for the operator and default bot. The live runner bootstraps twice
in sequence and verifies one user and one bot. This establishes repeatability
for that sequence. The outcome of overlapping startup on an empty database
has not been independently verified.

**Verification.** Start multiple bootstrap attempts against a fresh disposable
PostgreSQL database. Check that each succeeds and that exactly one operator
owns exactly one default bot when all attempts finish.

**Sources.** [Startup service](../../backend/app/services/startup_service.py#L50),
[Live bootstrap check](../../backend/tests/live/phase_1_to_4.py#L166).

## AUDIT-019 — CORS settings accept wildcard origins with credentials enabled

**Severity:** Medium. **Status:** Open, tracked under Phase 7.5 hardening.

**Evidence and impact.** `allowed_origins` now parses as a list. Explicit
origins passed live acceptance. A settings check confirmed that `['*']` is
also accepted, and the app passes it to `CORSMiddleware` with credentials
enabled. This allows a configuration that fails the plan's explicit-origin
requirement. AUDIT-011 covers the separate issue of missing CORS headers on
unexpected errors.

**Likely solution.** Validate configured origins during settings loading and
require explicit origins for the credentialed API.

**Regression checks.** Verify that `['*']` is rejected and that configured
origins still receive the expected preflight and response headers.

**Sources.** [Settings](../../backend/app/core/config.py#L43),
[CORS middleware](../../backend/app/main.py#L37),
[Phase 7.5](../../MASTER_IMPLEMENTATION_PLAN.md#L838).

## AUDIT-020 — Fresh dependency installs can resolve different versions

**Severity:** Medium. **Status:** Resolved on 2026-12-13.

**Evidence and impact.** The backend and SDK have authoritative manifests,
compatible version ranges, documented working directories, and CI runtime
versions. The repository has no tracked dependency lockfile, and CI resolves
dependencies during installation. A fresh install can use different direct or
transitive versions without any source change.

**Likely solution.** Define a reproducible install policy for CI and releases,
such as locked dependencies or generated constraints. Retain the supported
package ranges in the published manifests.

**Verification.** Install twice in clean environments with the same runtime
versions and compare resolved dependency versions. Run the existing checks
using the documented install procedure.

**Resolution.** The SDK and demo have npm lockfiles, and the backend has
universal runtime and development constraints. CI consumes all three. Two
clean installs matched for each npm package and for the backend on Python 3.12
Linux and Python 3.13 Windows. See the status record for test outcomes.
[Dependency verification](../agent-context/STATUS.md#audit-020--make-repository-dependency-installs-reproducible)

**Sources.** [Backend manifest](../../backend/pyproject.toml#L5),
[SDK manifest](../../sdk/package.json), [CI workflow](../../.github/workflows/ci.yml).

## AUDIT-021 — Readiness has no overall deadline or separate liveness probe

**Severity:** Medium. **Status:** Open.

**Evidence and impact.** `/api/v1/health` checks PostgreSQL and Redis in
parallel and returns 200 or 503. Redis has socket timeouts. The API does not
set an overall deadline for the two probes or expose a process-only liveness
check. A slow backing service can delay the response, and using this route
for liveness would make a dependency outage look like a process failure.

**Likely solution.** Give the readiness check an explicit deadline. Decide
whether deployment needs a separate lightweight liveness endpoint and document
which probe serves each purpose.

**Regression checks.** Simulate a stalled probe and verify a bounded response.
If a liveness probe is added, confirm it can respond during a dependency outage.

**Sources.** [Health route](../../backend/app/api/v1/health.py#L23),
[Redis client timeouts](../../backend/app/integrations/redis_client.py#L14).

## AUDIT-022 — Historical streaming examples conflict with the v0.2 roadmap

**Status** — Resolved in documentation on 2026-12-16. The historical
[route list](../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md#9-api-design)
and [example](../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md#stream-a-response)
now mark streaming as future work. The [current contract](../../MASTER_IMPLEMENTATION_PLAN.md#api-contract)
returns a complete pair. SSE remains on the [v0.2 roadmap](../../MASTER_IMPLEMENTATION_PLAN.md#future-roadmap).

## AUDIT-023 — Production API container, readiness, and service security

**Status** — Local API and demo verified. Production work remains in Phase 8.

The [multi-stage image](../../backend/Dockerfile) runs as a non-root user.
[Compose](../../docker-compose.yml) waits for PostgreSQL and Redis, migrates
the database and starts FastAPI. The optional demo waits for API health.
All published ports bind to loopback. [Local setup](../guides/local-development-commands.md)
uses development credentials for the data services. Production deployment
still requires secret management, network and service isolation, migration
and readiness checks in the target environment. See [Phase 8.1](../../MASTER_IMPLEMENTATION_PLAN.md#81-backend-deployment).

## AUDIT-024 — Package-root API, public release, and installation guide

**Status** — Phases 6.1–6.3 locally verified. The [demo](../../demo/src/main.ts)
imports the private package root. Public release remains in Phase 8.

`@chatbot-platform/sdk` exports `Chatbot`, `ApiClient`, and the shared types
from its package root. A clean consumer installed the packed SDK and verified
ESM and CommonJS imports, NodeNext declarations, and private deep imports.
Phase 8 covers publishing, installation guidance, and registry verification.
[Package manifest](../../sdk/package.json), [Package exports](../../sdk/src/index.ts),
[Phase 6.1](../../MASTER_IMPLEMENTATION_PLAN.md#61-package-exports-indexts),
[Phase 8.2](../../MASTER_IMPLEMENTATION_PLAN.md#82-sdk-publishing).

## AUDIT-032 — Phase 1–4 live runner expects the previous schema

**Status** — Open. Identified by source comparison on 2026-12-16. No new
live run was performed during the documentation review.

The [backend check](../../backend/tests/live/phase_1_to_4.py#L182) asserts
`20261203_03` and seven public tables. The [chat request migration](../../backend/app/migrations/versions/20261211_04_add_chat_requests.py)
adds `chat_requests`. A fresh migration now produces seven application tables
plus `alembic_version`. Running `check` after `upgrade head` stops at the
revision assertion before reaching the headless SDK checks. Phase 5 and 6
browser tests use `serve` separately.

Compare the installed revision to the Alembic head and check the expected
application tables by name. Verify the revised runner with disposable data
using the [live guide](../guides/phase-1-to-4-live-tests.md). Keep the
[December 9 result](PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md) scoped to
its original revision.

## Verification recorded during the original audit

These results came from the preceding implementation review on the reviewed
commit. Creating this note did not rerun the application test suites.

| Check | Observed result |
|---|---|
| SDK `vitest run` | 23 tests passed across 2 files |
| SDK `tsc --noEmit` | Passed |
| SDK `tsup` | ESM, CJS, source maps, and declaration output built successfully |
| Backend `python -m pytest -q` | 212 passed; 1 failed because Windows Application Control blocked the PostgreSQL driver DLL |
| Focused database-test retry outside the sandbox | Same PostgreSQL driver restriction |
| Backend `python -m ruff check app tests` | Passed |
| Backend `python -m mypy app` | Could not start successfully because Application Control blocked a required DLL |
| `git diff --check` after the review | Passed; source worktree remained clean |

The original review's SDK commands used the installed Node executable directly
with the package entry points for Vitest, TypeScript, and tsup. No live AI-provider
calls or consolidated PostgreSQL/Redis acceptance flow were performed. The backend test
failure and mypy startup failure are environment limitations, not confirmed
application-code defects.

The original audit predates the consolidated Phase 1–4 run. The follow-up
review checked the historical report against `5a321cb`, reran 70 focused
backend tests successfully across two runs, and inspected runtime validation,
generated OpenAPI, and CORS settings. The remaining items are cross-referenced
above. The [Phase 1–4 live verification report](PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
records the separate local acceptance run.

## Original suggested remediation sequence

This sequence records the original recommendations. See the [checklist](#remediation-checklist) for later progress.

1. Fix AUDIT-001, then close the pre-authentication resource and login gaps in
   AUDIT-002 and AUDIT-003.
2. Protect document updates with AUDIT-004 and coordinate the quota locking in
   AUDIT-009 with the same transaction design.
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

Address findings 1–5 before public exposure, and resolve the remaining findings
before claiming production readiness. This ordering is a recommendation, not
authorization to start remediation or alter the master-plan sequence. For each
approved increment, add focused mocked regression tests. Schedule one
consolidated live-stack acceptance flow after the approved implementation scope
is complete, including the PostgreSQL concurrency cases that mocks cannot prove.

---

## Follow-up gaps identified in pre-Phase 6.3 review (updated 2026-12-15)

A pre-Phase 6.3 pass (`PRE-DEMO-001`) fixed the local Tier 1 code/SDK defects (`AUDIT-001`, `AUDIT-002`, `AUDIT-007`, lazy embedding setup, widget lifecycle, and `destroy()` cancellation) and verified the Redis/PostgreSQL-backed Tier 1 items below against live containers. Within that review, the five Tier 2 items below remain open. The [full checklist](#remediation-checklist) also covers findings from other reviews.

### Verified Tier 1 Live-Service Checks (Completed 2026-12-15)

Live verification against disposable `redis:7` and migrated `pgvector/pgvector:pg16` (`chatbot_live_test_*`) containers completed all previously pending Tier 1 checks:
- **AUDIT-025 (Gap 1 — Unthrottled session refresh & anonymous lifetime):** *(High — Fixed on 2026-12-15)* — `_REFRESH_SESSION_SCRIPT` (`TIME`, `EXPIREAT`, ZSET deadline cap, legacy `"active"` non-renewal, and expired deadline rejection) verified against live `redis:7`.
- **AUDIT-026 (Gap 4 — Concurrent filename `IntegrityError` handling):** *(Medium — Fixed on 2026-12-15)* — Duplicate create, locked rename conflict, and `uq_knowledge_documents_bot_filename` `IntegrityError` translation verified against live PostgreSQL.
- **Existing Tier 1 live checks:** `_LOGIN_SCRIPT` (`AUDIT-003`), PostgreSQL `SELECT ... FOR UPDATE` concurrent quota/update/reindex races (`AUDIT-004`, `AUDIT-009`), PostgreSQL `(created_at, id)` cursor pagination (`AUDIT-007`), and `tests/unit/test_chat_service.py` (`20 passed`, `0` skips, including `test_simultaneous_first_attempts_choose_one_postgresql_lease`). No Tier 1 items remain open or unverified.

### Tier 2 Hardening Gaps (Open — Planned for Phase 7 Before Phase 8)

- **AUDIT-027 (Gap 2) — Structured logging & credential redaction unused at runtime** *(High — Status: Open):* `configure_logging()` (`backend/app/core/logging.py`) emits JSON logs with `request_id` correlation and `_redact_sensitive_text()`, but neither `create_app()` (`main.py`), `run_server()` (`__main__.py`), nor `kb.py` calls it. **Likely fix:** Wire `configure_logging()` into application/CLI entrypoints (keeping unit-test isolation).
- **AUDIT-028 (Gap 5) — Cleanup holds database transactions across Redis calls** *(Medium — Status: Open):* `cleanup_expired_anonymous_sessions()` (`backend/app/services/auth_service.py`) keeps an implicit SQLAlchemy transaction open across `redis.get()` checks during stale fallback loops and zero-row deletions. **Likely fix:** Scope each DB query/deletion to short explicit `async with session.begin():` blocks separate from Redis I/O.
- **AUDIT-029 (Gap 6) — Synchronous PDF parsing & unconfigured embedding HTTP timeouts** *(Medium — Status: Open):* `parse_and_chunk_bytes()` (`pypdf.PdfReader`) runs on the async event loop, and OpenAI/Gemini/OpenAI-compatible embedding clients configure no HTTP request timeout, `max_retries=0`, or overall ingestion deadline. **Likely fix:** Offload parsing/chunking with `asyncio.to_thread()` and add explicit provider HTTP timeouts, bounded retries, and ingestion deadlines.
- **AUDIT-030 (Gap 9) — Whitespace `EMBEDDING_MODEL` in adapters & Windows backslash filenames** *(Low — Status: Open):* While `_LazyEmbeddingProvider.model_name` now strips whitespace before default fallback, `Settings.embedding_model`, `OpenAICompatibleEmbeddingProvider`, and `Qwen3LocalEmbeddingProvider` still accept whitespace-only strings (`""`), and `detect_source_format()` (`Path(filename.strip()).name`) does not strip Windows `\` prefixes on Linux. **Likely fix:** Normalize/strip `embedding_model` in `Settings` and normalize `\` to `/` before extracting basename.
- **AUDIT-031 (Gap 10c) — Rate limits charged on idempotent chat replays** *(Low — Status: Open):* `ChatService.send_message()` (`backend/app/services/chat_service.py`) charges `enforce_session_request_limits` before checking `ChatRequest` for completed idempotent replays or `MESSAGE_IN_PROGRESS` (`409`). **Likely fix:** Decide and document whether completed replays bypass session quota before writing `ChatService` policy updates.
