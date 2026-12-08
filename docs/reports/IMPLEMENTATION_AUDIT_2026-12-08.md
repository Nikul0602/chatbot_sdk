# Implementation audit: 12 findings and proposed solutions

Date: 2026-12-08 (IST)  
Reviewed commit: `c4b8eed3062620f160fc9d3d4a828e462c88f102`  
Scope: Implemented backend and SDK through Phases 4.1 and 4.2  
Remediation status: All 12 findings remain open; no fixes were implemented by this audit.

This note records the findings from the implementation review, their observed
or likely impact, and possible solutions. The solutions are proposals, not
approved changes to implementation scope or phase order. The
[master implementation plan](../../MASTER_IMPLEMENTATION_PLAN.md) remains the
implementation authority.

Source line references refer to the reviewed commit. Reproductions were isolated
checks during the review, not committed regression tests. A finding marked
**code review** has an identified implementation path but has not necessarily
been reproduced under production conditions. Mocked concurrency checks do not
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

## AUDIT-001 — Oversized FAQ entries can hang the API worker

**Severity:** High. **Status:** Open.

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

**Severity:** High. **Status:** Open.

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

**Severity:** High. **Status:** Open.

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

**Severity:** High. **Status:** Open.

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

**Severity:** High. **Status:** Open. **Previously documented debt:** Yes.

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

**Severity:** High under load. **Status:** Open.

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

**Severity:** High for long conversations. **Status:** Open.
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

**Severity:** Medium. **Status:** Open.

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

**Severity:** Medium. **Status:** Open.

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

**Severity:** Medium. **Status:** Open.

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

## Verification recorded during the audit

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

The SDK commands used the installed Node executable directly with the package
entry points for Vitest, TypeScript, and tsup. No live AI-provider calls or
consolidated PostgreSQL/Redis acceptance flow were performed. The backend test
failure and mypy startup failure are environment limitations, not confirmed
application-code defects.

The historical [technical documentation issue report](TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md)
predates the implementation. Its concerns about message retries, partial writes,
and unbounded history remain relevant, but its other claims need individual
reassessment. At review time, `STATUS.md` still described SDK checks as pending;
the passing local SDK results above are newer evidence. This note does not claim
a newer hosted CI run passed.

## Suggested remediation sequence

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

Address findings 1–5 before public exposure, and resolve the remaining findings
before claiming production readiness. This ordering is a recommendation, not
authorization to start remediation or alter the master-plan sequence. For each
approved increment, add focused mocked regression tests. Schedule one
consolidated live-stack acceptance flow after the approved implementation scope
is complete, including the PostgreSQL concurrency cases that mocks cannot prove.
