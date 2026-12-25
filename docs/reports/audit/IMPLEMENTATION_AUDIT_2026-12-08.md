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

### Open & pending audits by remediation phase (3 items)

| Audit Phase | ID | Severity | Finding | Evidence |
|---|---|---|---|---|
| **Audit Phase 5 — Verification Runners & Acceptance** | [AUDIT-042](#audit-042--real-ai-provider-connectivity-and-generated-answer-quality-untested) | Verification | Real AI-provider connectivity and generated-answer quality remain untested | Blocked on missing real provider credentials in `.env` (checked 2026-12-20) |
| **Audit Phase 6 — Public GitHub Release** | [AUDIT-023](#audit-023--production-api-container-readiness-and-service-security) | Out of scope | Production API container, readiness, and service security (cloud deploy dropped 2026-12-25) | Local Docker images verified; cloud rollout dropped |
| | [AUDIT-024](#audit-024--package-root-api-public-release-and-installation-guide) | Partial | Package-root API, `sdk/README.md`, and optional `v0.1.0` tag (npm publish dropped 2026-12-25) | Phase 6 package/demo & `sdk/README.md` verified; optional tag open |

### Separated — fixed & implemented audits (39 items)

One fixed item (`AUDIT-012`) still has `[ ] Live tests verified` unchecked
for its optional real `[local-embeddings]` Qwen3 model download check (its
stubbed Linux container + live PostgreSQL check passed on 2026-12-20);
`AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`, `017`, `033`, and `036`
were live-verified during Phase 7 on 2026-12-22;
`AUDIT-019`, `AUDIT-020`, `AUDIT-022`, `AUDIT-030`, `AUDIT-034`, `AUDIT-037`,
`AUDIT-038`, `AUDIT-039`, and `AUDIT-040` are settings-validation,
client-configuration, chunker/adapter validation, CLI mocked/unit, dead-code,
tooling, or documentation resolutions where a live-stack service run does not
apply.

| Area | ID | Severity | Finding | Impl / Verified / Live tests |
|---|---|---|---|---|
| **Auth, Sessions & Middleware** | [AUDIT-003](#audit-003--operator-login-lacks-throttling-and-blocks-during-bcrypt) | High | Operator login lacks throttling and blocks during bcrypt | Done / Done / Done |
| | [AUDIT-025](#audit-025--unthrottled-session-refresh--unbounded-anonymous-lifetime) | High | Unthrottled session refresh & unbounded anonymous lifetime | Done / Done / Done |
| | [AUDIT-011](#audit-011--unexpected-500-responses-lack-cors-headers) | Medium | Unexpected 500 responses lack CORS headers | Done / Done / Done |
| | [AUDIT-016](#audit-016--openapi-advertises-a-different-validation-error-schema-from-the-api) | Medium | OpenAPI advertises a different validation error schema from the API | Done / Done / Done |
| | [AUDIT-017](#audit-017--conversation-metadata-and-other-json-routes-lack-dedicated-body-limits) | Medium | Conversation metadata and other JSON routes lack dedicated body limits | Done / Done / Done |
| | [AUDIT-019](#audit-019--cors-settings-accept-wildcard-origins-with-credentials-enabled) | Medium | CORS settings accept wildcard origins with credentials enabled | Done / Done / N/A |
| | [AUDIT-038](#audit-038--settings-accepts-whitespace-only-secrets-required-strings-and-empty-allowed_origins) | Low | `Settings` accepts whitespace-only secrets, required strings, and empty `allowed_origins` | Done / Done / N/A |
| | [AUDIT-040](#audit-040--unused-get_installation_credential-dependency-remains-in-auth-dependencies) | Low | Unused `get_installation_credential` dependency remains in auth dependencies | Done / Done / N/A |
| | [AUDIT-020](#audit-020--fresh-dependency-installs-can-resolve-different-versions) | Medium | Fresh dependency installs can resolve different versions | Done / Done / N/A |
| **Runtime & Logging** | [AUDIT-021](#audit-021--readiness-has-no-overall-deadline-or-separate-liveness-probe) | Medium | Readiness has no overall deadline or separate liveness probe | Done / Done / Done |
| | [AUDIT-027](#audit-027--configure_logging-json-formatting-and-credential-redaction-unused-at-runtime) | High | `configure_logging()` JSON formatting and credential redaction unused at runtime | Done / Done / Done |
| | [AUDIT-028](#audit-028--anonymous-session-cleanup-holds-db-transactions-open-across-redis-calls) | Medium | Anonymous session cleanup holds DB transactions open across Redis calls | Done / Done / Done |
| | [AUDIT-034](#audit-034--non-openai-llm-adapters-omit-http-timeouts-and-max_retries0) | Medium | Non-OpenAI LLM adapters omit HTTP timeouts and `max_retries=0` | Done / Done / N/A |
| **Chat Persistence & Context** | [AUDIT-005](#audit-005--partial-chat-writes-and-retries-duplicate-messages) | High | Failed chat requests leave partial history; retries duplicate messages | Done / Done / Done |
| | [AUDIT-006](#audit-006--database-connections-stay-held-during-ai-calls) | High | Database connections remain held during AI calls | Done / Done / Done |
| | [AUDIT-007](#audit-007--history-and-model-input-grow-without-bounds) | High | History and model input grow without bounds | Done / Done / Done |
| | [AUDIT-031](#audit-031--chat-rate-limits-charged-before-completed-replay-or-409-in-progress-checks) | Low | Chat rate limits charged before completed replay or `409` in-progress checks | Done / Done / Done |
| **Knowledge Base & Quotas** | [AUDIT-001](#audit-001--oversized-faq-entries-can-hang-the-api-worker) | High | Oversized FAQ entries can hang the API worker | Done / Done / Done |
| | [AUDIT-002](#audit-002--unauthenticated-uploads-consume-resources-before-rejection) | High | Unauthenticated uploads consume resources before rejection | Done / Done / Done |
| | [AUDIT-004](#audit-004--reindexing-can-overwrite-a-newer-document-update) | High | Reindexing can overwrite a concurrent document update | Done / Done / Done |
| | [AUDIT-008](#audit-008--retrieval-can-mix-incompatible-embedding-models) | Medium | Retrieval can mix incompatible embedding models | Done / Done / Done |
| | [AUDIT-009](#audit-009--concurrent-ingestion-can-exceed-knowledge-base-quotas) | Medium | Concurrent ingestion can exceed knowledge-base quotas | Done / Done / Done |
| | [AUDIT-012](#audit-012--local-qwen-models-initialize-repeatedly-during-requests) | Medium | Local Qwen models initialize repeatedly during requests | Done / Done / Pending |
| | [AUDIT-026](#audit-026--concurrent-filename-conflicts-raise-unhandled-integrityerror) | Medium | Concurrent filename conflicts raise unhandled `IntegrityError` (`500`) | Done / Done / Done |
| | [AUDIT-029](#audit-029--sync-pypdftext-extraction-blocks-event-loop-embedding-http-clients-lack-timeouts) | Medium | Sync `pypdf`/text extraction blocks event loop; embedding HTTP clients lack timeouts | Done / Done / Done |
| | [AUDIT-030](#audit-030--blank-embedding_model-bypasses-fallback-in-adapters-windows-backslash-filenames) | Low | Blank `EMBEDDING_MODEL` bypasses fallback in adapters; Windows backslashes in names | Done / Done / N/A |
| | [AUDIT-037](#audit-037--operator-kb-cli-appkb-loads-embeddings-eagerly-reads-unbounded-files-and-lacks-tests) | Medium | Operator KB CLI (`app.kb`) loads embeddings eagerly, reads unbounded files, and has zero tests | Done / Done / N/A |
| | [AUDIT-039](#audit-039--utf-8-bom-ufeff-breaks-json-kb-uploads-and-skips-first-line-markdown-headings) | Low | UTF-8 BOM breaks `.json` KB uploads and skips first-line Markdown headings | Done / Done / N/A |
| **SDK & Widget Recovery** | [AUDIT-033](#audit-033--concurrent-apiclient-calls-share-an-unscoped-tokenupdate-slot) | High | Concurrent `ApiClient` calls share an unscoped `tokenUpdate` slot | Done / Done / Done |
| | [AUDIT-035](#audit-035--demo-host-settings-normalization-route-matching-unused-tls-dep-and-container-node_modules) | Medium | Demo host settings, query/loopback matching, unused TLS dep, and container `node_modules` gaps | Done / Done / Done |
| | [AUDIT-036](#audit-036--chatbot-leaks-typeerror-on-blank-conversation_id-and-ignores-anonymous-scope-apiclient-omits-bot_idtoken-checks) | Medium | `Chatbot` leaks `TypeError` on blank `conversation_id`, ignores anonymous scope; `ApiClient` omits checks | Done / Done / Done |
| | [AUDIT-010](#audit-010--sdk-token-provider-callbacks-can-wait-indefinitely) | Medium | SDK token-provider callbacks can wait indefinitely | Done / Done / Done |
| | [AUDIT-013](#audit-013--authenticated-resumption-accepts-a-token-without-a-conversation-binding) | Medium | Authenticated resumption accepts a token without a conversation binding | Done / Done / Done |
| | [AUDIT-014](#audit-014--end-chat-cannot-retry-after-a-transient-request-failure) | Medium | End chat cannot retry after a transient request failure | Done / Done / Done |
| **Docs & Acceptance Tooling** | [AUDIT-015](#audit-015--the-live-test-guide-can-continue-after-a-prerequisite-or-check-fails) | Low | Live-test guide can continue after a prerequisite or check fails | Done / Done / Done |
| | [AUDIT-018](#audit-018--bootstrap-has-no-concurrent-postgresql-acceptance-test) | Verification | Bootstrap has no concurrent PostgreSQL acceptance test | N/A / Done / Done |
| | [AUDIT-022](#audit-022--historical-streaming-examples-conflict-with-the-v02-roadmap) | Doc | Historical streaming examples conflict with the v0.2 roadmap | Done / Done / N/A |
| | [AUDIT-032](#audit-032--phase-14-live-runner-expects-the-previous-schema) | Blocker | Phase 1–4 backend check expects the previous `20261203_03` schema | Done / Done / Done |
| | [AUDIT-041](#audit-041--existing-local-postgresql-volume-collation-version-mismatch-241-vs-236) | Low | Existing local PostgreSQL volume collation-version mismatch (`2.41` vs `2.36`) | N/A / Done / Done |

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

*(All Audit Phase 3 items were implemented and unit-verified on 2026-12-20 and moved to [Part 2](#resolved--knowledge-base--quotas): `AUDIT-008`, `AUDIT-012`, `AUDIT-029`, `AUDIT-030`, `AUDIT-037`, and `AUDIT-039`.)*

---

## Audit Phase 4 — Runtime, Providers, Logging & Cleanup

*(All Audit Phase 4 items were implemented and unit-verified — `AUDIT-027` on 2026-12-17; `AUDIT-021`, `AUDIT-028`, `AUDIT-031`, and `AUDIT-034` on 2026-12-20 — and moved to [Part 2 — Runtime & Logging](#resolved--runtime--logging) and [Chat Persistence, Concurrency & Context Bounds](#resolved--chat-persistence-concurrency--context-bounds).)*

---

## Audit Phase 5 — Verification Runners & Acceptance

*(Note: `AUDIT-032`, `AUDIT-018`, and `AUDIT-041` were resolved/verified on 2026-12-20 and moved to [Part 2 — Docs & Acceptance Tooling](#resolved--docs--acceptance-tooling).)*

### AUDIT-042 — Real AI-provider connectivity and generated-answer quality untested

- [ ] Implemented *(N/A — external live smoke verification)*
- [ ] Verified (automated / focused checks) *(N/A — routine tests intentionally mock external providers)*
- [ ] Live tests verified

**Severity:** Verification gap. **Status:** Open / Blocked on credentials
(checked 2026-12-20: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`,
`OPENROUTER_API_KEY`, and `EMBEDDING_API_KEY` are unset, all `*_MODEL` entries
are `replace-me`, `EMBEDDING_PROVIDER` is unset, `DEMO_REPLIES=true` in `.env`,
and `backend/.env` does not exist).

**Evidence and impact.** Consolidated Phase 1–4 acceptance and subsequent Phase
5–6 local live checks replaced LLM and embedding provider boundaries with
deterministic test doubles (or `DEMO_REPLIES=true` sample replies). While
intentional for routine offline/CI test isolation, real external vendor HTTP
connectivity, live SDK wire/response parsing (`OpenAIProvider`,
`GeminiProvider`, `AnthropicProvider`, `OpenRouterProvider`, and configured
embedding providers), and end-to-end grounded answer quality have not yet been
verified against live provider endpoints. *(Distinct from `AUDIT-012`, which
covers local `Qwen3` model caching/benchmarking.)*

**Likely solution.** Before running against real production traffic, perform
one explicitly authorized bounded live smoke run using real provider credentials
on disposable data: ingest sample knowledge chunks, run vector retrieval + chat
generation, verify grounded answers and clean client shutdown (`aclose()`), and
confirm error/no-match behavior. Not required solely to publish source code on
GitHub (provided docs note that tests use doubles or `DEMO_REPLIES=true`).

**Sources.** [December 9 verification report summary](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L12-L13),
[December 9 verification boundaries](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L33-L36),
[WORKFLOW.md](../../agent-context/WORKFLOW.md#L53-L59).

---

## Audit Phase 6 — Public GitHub Release

### AUDIT-023 — Production API container, readiness, and service security

- [x] Verified the local API image and Compose startup in `LOCAL-API-001` and `LOCAL-DEMO-001`.
- [ ] Implemented for production *(Out of scope — dropped 2026-12-25)*
- [ ] Verified (automated / focused checks) *(Out of scope — dropped 2026-12-25)*
- [ ] Live tests verified *(Out of scope — dropped 2026-12-25)*

**Severity:** Out of scope. **Status:** Local API and demo images verified
(`LOCAL-API-001` / `LOCAL-DEMO-001`); cloud production deployment was removed
from scope on 2026-12-25 (public GitHub repository release only).

**Details.** The [multi-stage image](../../../backend/Dockerfile) runs non-root,
and [Compose](../../../docker-compose.yml) waits for PostgreSQL and Redis,
runs Alembic migrations, and starts FastAPI with health checks on loopback ports
using development credentials. The optional demo waits for API health. Managed
cloud PostgreSQL/Redis, secrets-manager rollout, and production TLS deployment
are intentionally out of scope unless a future deployment is authorized.

**Sources.** [backend/Dockerfile](../../../backend/Dockerfile),
[docker-compose.yml](../../../docker-compose.yml),
[Local setup](../../guides/local-development-commands.md),
[Phase 8.1](../../../MASTER_IMPLEMENTATION_PLAN.md#81-local-container-packaging).

---

### AUDIT-024 — Package-root API, public release, and installation guide

- [ ] Implemented for GitHub release *(`sdk/README.md` complete 2026-12-25; optional `v0.1.0` Git tag pending; npm publish dropped 2026-12-25)*
- [x] Verified the [Phase 6.1 exports](../../archive/STATUS_HISTORY_2026-12.md#p61-sdk-exports-001--export-the-public-sdk-api)
  and [Phase 6.2 build](../../archive/STATUS_HISTORY_2026-12.md#p62-sdk-build-001--build-and-verify-the-sdk-package)
  with automated package checks.
- [x] Verified the [Phase 6.3 local demo](../../archive/STATUS_HISTORY_2026-12.md#p63-demo-001--run-the-public-sdk-against-a-local-backend)
  with the private package.
- [ ] Live tests verified *(N/A — npm registry release dropped 2026-12-25)*

**Severity:** Planned (Master Plan Phases 6 and 8.2 / 8.4). **Status:** Phases
6.1–6.3 locally verified. The [demo](../../../demo/src/main.ts) imports the
private package root. Public npm publishing was removed from scope on
2026-12-25; `sdk/package.json` remains `"private": true`.

**Details.** `@chatbot-platform/sdk` exports `Chatbot`, `ApiClient`, and shared
types from `sdk/src/index.ts`. A clean consumer installed the packed SDK and
verified ESM and CommonJS imports, NodeNext declarations, and private deep
imports. `sdk/README.md` documents local installation, quick-start, and API
reference (2026-12-25); only an optional `v0.1.0` Git tag remains.

**Sources.** [Package manifest](../../../sdk/package.json),
[Package exports](../../../sdk/src/index.ts),
[Phase 6.1](../../../MASTER_IMPLEMENTATION_PLAN.md#61-package-exports-indexts),
[Phase 6.2](../../../MASTER_IMPLEMENTATION_PLAN.md#62-sdk-build),
[Phase 6.3](../../../MASTER_IMPLEMENTATION_PLAN.md#63-demo-application),
[Phase 8.2](../../../MASTER_IMPLEMENTATION_PLAN.md#82-github-release-tag).

---

## Part 2 — Fixed & Implemented Audits (Separated)

> [!NOTE]
> The items below are already **Implemented** and **Verified** in automated/focused suites across Phases 1–6 / `PRE-DEMO-001` / post-6.3 remediations. Each entry preserves its three checkboxes so any pending live-stack acceptance runs (`AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`, `017`, `027`, `033`) remain visible (`AUDIT-019`, `020`, `022` are `N/A` for separate live-stack runs).

### Resolved — Runtime & Logging

#### AUDIT-021 — Readiness has no overall deadline or separate liveness probe

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable Docker FastAPI + PostgreSQL 16/pgvector + Redis 7 on 2026-12-20 with `docker pause`: Redis stall → `/live` `200` in `0.035s`, `/health` `503` in `2.009s`; PG stall → `/live` `200` in `0.02s`, `/health` `503` in `5.004s` and fast-fail retry `503` in `0.002s`; unpaused recovery → `200`)*

**Severity:** Medium. **Status:** Fixed and live-verified on 2026-12-20 (pre-Phase 7 Audit Phase 4 remediation).

**Evidence & fix:**
1. Bounded `/api/v1/health` parallel PostgreSQL/Redis readiness checks with
   `HEALTH_CHECK_TIMEOUT_SECONDS = 5.0` in
   [health.py](../../../backend/app/api/v1/health.py), switching from
   `asyncio.timeout()` to `asyncio.wait(..., timeout=...)` plus per-loop
   in-flight probe tracking (`WeakKeyDictionary` + `functools.partial`) after
   live `docker pause` testing revealed `psycopg` query cancellation blocking
   for an extra `5s` (`10s` total) on stalled TCP sockets. Pending probes are
   cancelled and drained in the background without blocking the `503` response
   or piling up duplicate connections.
2. Added a process-only liveness probe at `GET /api/v1/live` returning
   `200 {"status": "ok"}` without querying PostgreSQL or Redis.
3. Added stalled-DB/Redis timeout cancellation, slow-cleanup non-blocking
   retry, and dependency-free `/live` coverage in
   [test_health.py](../../../backend/tests/integration/test_health.py).

**Sources:** [health.py](../../../backend/app/api/v1/health.py),
[test_health.py](../../../backend/tests/integration/test_health.py).

---

#### AUDIT-027 — `configure_logging()` JSON formatting and credential redaction unused at runtime

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable Docker FastAPI + PostgreSQL 16 + Redis 7 on 2026-12-20: all Uvicorn/app log lines structured JSON with `request_id` correlation, zero tracebacks or leaked secrets, and `app.kb` stderr redacted `SuperSecretPass123` on failed connection)*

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

#### AUDIT-028 — Anonymous session cleanup holds DB transactions open across Redis calls

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable Docker PostgreSQL 16 + Redis 7 on 2026-12-20: `deleted_conversations=2`, `redis_calls_checked=7`, `max_idle_in_tx=0` via both SQLAlchemy `in_transaction()` and PostgreSQL `pg_stat_activity`, expired & zero-row ZSET entries removed, active session preserved)*

**Severity:** Medium. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 4 remediation).

**Evidence & fix:**
1. Added keyword-only `commit: bool = True` to
   `delete_anonymous_session_conversations()` in
   [conversation_service.py](../../../backend/app/services/conversation_service.py),
   closing the implicit read transaction via `await session.rollback()` on
   zero-row exits when `commit=True`.
2. Wrapped every database delete and `list_stale_anonymous_sessions()` call
   inside `cleanup_expired_anonymous_sessions()` in
   [auth_service.py](../../../backend/app/services/auth_service.py) with short
   explicit `async with session.begin():` blocks (`commit=False`), keeping all
   Redis `zrangebyscore`, `get`, and `zrem` calls strictly outside open DB
   transactions.
3. Updated unit tests in
   [test_auth_service.py](../../../backend/tests/unit/test_auth_service.py) and
   [test_conversation_service.py](../../../backend/tests/unit/test_conversation_service.py)
   asserting `session.in_transaction is False` across every Redis operation
   (including zero-row deletes and stale fallback loops).

**Sources:** [auth_service.py](../../../backend/app/services/auth_service.py),
[conversation_service.py](../../../backend/app/services/conversation_service.py),
[test_auth_service.py](../../../backend/tests/unit/test_auth_service.py),
[test_conversation_service.py](../../../backend/tests/unit/test_conversation_service.py).

---

#### AUDIT-034 — Non-OpenAI LLM adapters omit HTTP timeouts and `max_retries=0`

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — mocked/unit client configuration check)*

**Severity:** Medium. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 4 remediation).

**Evidence & fix:** Added shared `LLM_REQUEST_TIMEOUT_SECONDS = 90.0` in
[ai_provider.py](../../../backend/app/integrations/ai_provider.py) and applied
it with zero SDK auto-retries across all four LLM adapters:
- [openai_provider.py](../../../backend/app/integrations/openai_provider.py):
  `timeout=LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0`
- [anthropic_provider.py](../../../backend/app/integrations/anthropic_provider.py):
  `timeout=LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0`
- [openrouter_provider.py](../../../backend/app/integrations/openrouter_provider.py):
  `timeout=LLM_REQUEST_TIMEOUT_SECONDS, max_retries=0`
- [gemini_provider.py](../../../backend/app/integrations/gemini_provider.py):
  `types.HttpOptions(timeout=90_000, retry_options=types.HttpRetryOptions(attempts=1))`

Updated constructor assertions for all four providers in
[test_ai_provider.py](../../../backend/tests/unit/test_ai_provider.py).

**Sources:** [ai_provider.py](../../../backend/app/integrations/ai_provider.py),
[openai_provider.py](../../../backend/app/integrations/openai_provider.py),
[anthropic_provider.py](../../../backend/app/integrations/anthropic_provider.py),
[openrouter_provider.py](../../../backend/app/integrations/openrouter_provider.py),
[gemini_provider.py](../../../backend/app/integrations/gemini_provider.py),
[test_ai_provider.py](../../../backend/tests/unit/test_ai_provider.py).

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
- [x] Live tests verified *(live Uvicorn TCP unexpected `500` probe passed 2026-12-22: sanitized `SERVER_ERROR`, `x-request-id`, CORS allowed for configured origin and omitted for untrusted)*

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
- [x] Live tests verified *(Linux Docker `test_main.py` passed `65,536`/`65,537` + `413` CORS and live Docker FastAPI probe passed unauth `401` pre-parse `POST`/`PUT`, auth `70 KB` `201`, and `> 5 MiB + 64 KiB` `413` on 2026-12-22)*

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
([Dependency verification](../../archive/STATUS_HISTORY_2026-12.md#audit-020--make-repository-dependency-installs-reproducible)).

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

#### AUDIT-031 — Chat rate limits charged before completed replay or `409` in-progress checks

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable Docker FastAPI + PostgreSQL 16 + Redis 7 on 2026-12-20 with `RATE_LIMIT_SESSION_REQUESTS=2` and `DEMO_REPLIES=true`: `initial_send=200`, `replay=200`, `conflict=409`, `in_progress=409`, `new_send=429`, `expired_lease_retry=429`)*

**Severity:** Low. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 4 remediation).

**Evidence & fix:** Updated `ChatService.send_message()` in
[chat_service.py](../../../backend/app/services/chat_service.py) to perform a
short read-only `ChatRequest` lookup (without `FOR UPDATE`) ahead of
`enforce_session_request_limits()` when `request_id` is supplied:
- Completed idempotent replays, `409 MESSAGE_IN_PROGRESS`, and
  `409 IDEMPOTENCY_CONFLICT` return/raise without consuming session or daily AI
  quota.
- New messages (`request_id is None` or absent row) and failed/expired-lease
  retries that invoke generation still consume quota before reserving a lease.
- Added exact `limit.await_count` assertions covering demo replay, completed
  replay, `ChatRequestConflict`, failed-lease retry, overlapping
  `ChatRequestInProgress`, and expired-lease recovery in
  [test_chat_service.py](../../../backend/tests/unit/test_chat_service.py).

*(Note: Repeated replay/`409` polling on an active session does not call AI
providers; edge/reverse-proxy throttling can be layered later if needed.)*

**Sources:** [chat_service.py](../../../backend/app/services/chat_service.py),
[test_chat_service.py](../../../backend/tests/unit/test_chat_service.py).

---

### Resolved — Knowledge Base & Quotas

#### AUDIT-001 — Oversized FAQ entries can hang the API worker

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(live Docker FastAPI HTTP upload of oversized FAQ JSON produced 7 chunks in `0.03s` with `201` on 2026-12-22)*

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
- [x] Live tests verified *(live Docker FastAPI returned `401 UNAUTHORIZED` for unauthenticated `70 KB` multipart `POST`/`PUT`, `201` for authorized `70 KB`, and `413` above `kb_max_document_bytes + 64 KiB` on 2026-12-22)*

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

#### AUDIT-008 — Retrieval can mix incompatible embedding models

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable Docker FastAPI + PostgreSQL 16/pgvector + Redis + stub embeddings on 2026-12-20: `20261220_05` upgrade/downgrade/re-upgrade, legacy `NULL` match/mismatch/backfill, mixed & same-model/different-provider `502 AI_PROVIDER_ERROR` with zero stub calls, no-op vs re-embed `PUT`, and reindex recovery)*

**Severity:** Medium. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 3 remediation).

**Evidence & fix:**
1. Added nullable `embedding_fingerprint` (`String(64)`) to
   [knowledge.py model](../../../backend/app/models/knowledge.py) and Alembic
   migration
   [20261220_05_add_embedding_fingerprint.py](../../../backend/app/migrations/versions/20261220_05_add_embedding_fingerprint.py)
   (head after `20261211_04`). Legacy rows with `NULL` fall back to
   `embedding_model` compatibility until reindexed.
2. Added `compute_embedding_fingerprint()`, `resolve_settings_embedding_identity()`,
   and `get_embedding_fingerprint()` in
   [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py)
   covering `provider`, `model`, `dimensions`, `query_framing`, and
   `normalized`, exposed across all four adapters and `LazyEmbeddingProvider`.
3. Added `list_indexed_embedding_identities()`, fingerprint writes on
   create/replace, and compatibility SQL filtering in `search_similar_chunks()`
   in
   [knowledge_repository.py](../../../backend/app/database/repositories/knowledge_repository.py).
4. Added `EmbeddingModelMismatchError(AIProviderError)` in
   [knowledge_service.py](../../../backend/app/services/knowledge_service.py),
   failing closed before provider instantiation/embedding and again before
   returning search results (catching provider switches, same-model/different-provider
   switches, partial reindex mixes, legacy mismatches, and concurrent mid-flight
   changes), and updated `_apply_document_update()` so changed fingerprints
   re-embed instead of no-oping.
5. **Follow-up note:** Full dual-version blue/green index rebuild, atomic
   activation swap, and rollback tables are intentionally deferred outside this
   minimal safe fail-closed guard.

**Sources:** [knowledge.py model](../../../backend/app/models/knowledge.py),
[20261220_05_add_embedding_fingerprint.py](../../../backend/app/migrations/versions/20261220_05_add_embedding_fingerprint.py),
[embedding_provider.py](../../../backend/app/integrations/embedding_provider.py),
[knowledge_repository.py](../../../backend/app/database/repositories/knowledge_repository.py),
[knowledge_service.py](../../../backend/app/services/knowledge_service.py),
[test_database.py](../../../backend/tests/unit/test_database.py),
[test_embedding_provider.py](../../../backend/tests/unit/test_embedding_provider.py),
[test_knowledge_service.py](../../../backend/tests/unit/test_knowledge_service.py),
[test_kb.py](../../../backend/tests/unit/test_kb.py),
[test_chat_service.py](../../../backend/tests/unit/test_chat_service.py).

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

#### AUDIT-012 — Local Qwen models initialize repeatedly during requests

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(Linux container runtime verified with stubbed `sentence_transformers` + live PostgreSQL 16/pgvector on 2026-12-20: `inits_after_5_concurrent=1`, `max_concurrent_encode=1`, `inits_after_shutdown_reload=2`; real `[local-embeddings]` Qwen3 model check pending because base `backend/Dockerfile` omits that optional extra)*

**Severity:** Medium. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 3 remediation).

**Evidence & fix:**
1. Added a process-local `_get_or_load_local_encoder()` cache keyed by
   `(model, dimensions)` with `threading.Lock`, per-event-loop `asyncio.Lock`
   serialization in `get_embedding_provider_async()`, and per-event-loop
   `asyncio.Semaphore(LOCAL_EMBEDDING_MAX_CONCURRENCY)` (`1`) bounding
   concurrent `encode()` calls in
   [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py).
   Initialization failures are never cached so subsequent requests recover,
   config changes evict the prior encoder, and direct
   `Qwen3LocalEmbeddingProvider(settings)` construction remains uncached for
   isolated tests.
2. Wired `close_shared_embedding_providers()` into FastAPI shutdown in
   [main.py](../../../backend/app/main.py) and updated
   `LazyEmbeddingProvider.embed_texts()` and
   `KnowledgeService.retrieve_relevant_context()` to use
   `get_embedding_provider_async()`.
3. Restored [knowledge.py](../../../backend/app/api/v1/knowledge.py) after an
   earlier corrupted partial save (`21:31:24`).
4. **Deployment sizing note:** Each API worker process owns its own cached
   `Qwen3LocalEmbeddingProvider` encoder instance; size worker RAM accordingly.

**Sources:** [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py),
[main.py](../../../backend/app/main.py),
[knowledge_service.py](../../../backend/app/services/knowledge_service.py),
[knowledge.py](../../../backend/app/api/v1/knowledge.py),
[test_embedding_provider.py](../../../backend/tests/unit/test_embedding_provider.py).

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

#### AUDIT-029 — Sync `pypdf`/text extraction blocks event loop; embedding HTTP clients lack timeouts

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(verified on disposable Docker FastAPI + PostgreSQL 16/pgvector + Redis + stub embeddings on 2026-12-20: `30.03s` timeout with `1` stub call returning `502 AI_PROVIDER_ERROR` and zero DB writes; 150-page PDF upload `201` in `1.09s` with `6/6` concurrent `/api/v1/health` `200` responses, max latency `435.6ms`)*

**Severity:** Medium. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 3 remediation).

**Evidence & fix:**
1. Added `EMBEDDING_REQUEST_TIMEOUT_SECONDS = 30.0` in
   [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py),
   configured `timeout=EMBEDDING_REQUEST_TIMEOUT_SECONDS` and `max_retries=0` on
   `AsyncOpenAI` in `OpenAIEmbeddingProvider` and
   `OpenAICompatibleEmbeddingProvider`, and configured
   `types.HttpOptions(timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1))`
   on `genai.Client` in `GeminiEmbeddingProvider`.
2. Normalized `TimeoutError` in all four embedding providers to
   `AIProviderError("Embedding provider request timed out.")` with
   `__cause__` suppressed.
3. Added `EMBEDDING_INGESTION_DEADLINE_SECONDS = 120.0` around batch embedding
   in `_embed_chunks_before_write()` and `EMBEDDING_REQUEST_TIMEOUT_SECONDS`
   around query embedding in `retrieve_relevant_context()` in
   [knowledge_service.py](../../../backend/app/services/knowledge_service.py),
   normalizing timeouts to `AIProviderError` (`502 AI_PROVIDER_ERROR`).
4. Offloaded synchronous `parse_and_chunk_bytes()` (`create_document`,
   `update_document`) and `chunk_normalized_content()` (`reindex_bot`) via
   `asyncio.to_thread()`.
5. Added unit tests in
   [test_embedding_provider.py](../../../backend/tests/unit/test_embedding_provider.py)
   and
   [test_knowledge_service.py](../../../backend/tests/unit/test_knowledge_service.py).

**Sources:** [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py),
[knowledge_service.py](../../../backend/app/services/knowledge_service.py),
[test_embedding_provider.py](../../../backend/tests/unit/test_embedding_provider.py),
[test_knowledge_service.py](../../../backend/tests/unit/test_knowledge_service.py).

---

#### AUDIT-030 — Blank `EMBEDDING_MODEL` bypasses fallback in adapters; Windows backslash filenames

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — config and chunker validation)*

**Severity:** Low. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 3 remediation).

**Evidence & fix:**
1. Added `"embedding_model"` to `Settings.validate_and_strip_text_fields` in
   [config.py](../../../backend/app/core/config.py) so outer whitespace is
   trimmed and whitespace-only or line-break values raise `ValidationError`
   consistently with the other optional model fields.
2. Added `_resolve_embedding_model()` in
   [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py)
   and applied it across `OpenAIEmbeddingProvider`, `GeminiEmbeddingProvider`,
   `OpenAICompatibleEmbeddingProvider`, and `Qwen3LocalEmbeddingProvider` so
   direct callers passing blank/whitespace model names fall back cleanly to the
   provider default model instead of passing `""`.
3. Updated `detect_source_format()` in
   [knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py)
   to replace `\` with `/`, reject trailing path separators, and extract the
   basename via `PurePosixPath` consistently on Linux and Windows.
4. Added unit tests in [test_config.py](../../../backend/tests/unit/test_config.py),
   [test_embedding_provider.py](../../../backend/tests/unit/test_embedding_provider.py),
   and [test_knowledge_chunking.py](../../../backend/tests/unit/test_knowledge_chunking.py).

**Sources:** [config.py](../../../backend/app/core/config.py),
[embedding_provider.py](../../../backend/app/integrations/embedding_provider.py),
[knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py),
[test_config.py](../../../backend/tests/unit/test_config.py),
[test_embedding_provider.py](../../../backend/tests/unit/test_embedding_provider.py),
[test_knowledge_chunking.py](../../../backend/tests/unit/test_knowledge_chunking.py).

---

#### AUDIT-037 — Operator KB CLI (`app.kb`) loads embeddings eagerly, reads unbounded files, and lacks tests

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — CLI mocked/unit suite)*

**Severity:** Medium. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 3 remediation).

**Evidence & fix:**
1. Extracted shared `LazyEmbeddingProvider` into
   [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py)
   (offloading `qwen3_local` initialization via `asyncio.to_thread()`, clearing
   cached provider references on `aclose()`, and accepting `provider_factory`),
   and reused it in both [knowledge.py](../../../backend/app/api/v1/knowledge.py)
   and [kb.py](../../../backend/app/kb.py) so `list`, `delete`, invalid/no-op
   `ingest`, empty `reindex`, and zero-chunk `query` never construct an
   embedding provider.
2. Added `_read_bounded_file()` in [kb.py](../../../backend/app/kb.py) to
   verify `is_file()` and read at most `kb_max_document_bytes + 1` bytes, and
   ran both `parse_metadata_json()` and `_read_bounded_file()` before
   constructing `LazyEmbeddingProvider`.
3. Removed the unused `DEFAULT_OPENAI_EMBEDDING_MODEL` re-export from
   [knowledge.py](../../../backend/app/api/v1/knowledge.py) and updated
   [test_knowledge_api.py](../../../backend/tests/integration/test_knowledge_api.py)
   to import it from `app.integrations.embedding_provider`.
4. Added [test_kb.py](../../../backend/tests/unit/test_kb.py) covering all five
   CLI subcommands (`list`, `ingest`, `delete`, `reindex`, `query`), lazy
   provider initialization, bounded `max_bytes + 1` reads, metadata/path
   validation, exit codes, engine disposal, and stderr secret redaction.

**Sources:** [embedding_provider.py](../../../backend/app/integrations/embedding_provider.py),
[knowledge.py](../../../backend/app/api/v1/knowledge.py),
[kb.py](../../../backend/app/kb.py),
[test_knowledge_api.py](../../../backend/tests/integration/test_knowledge_api.py),
[test_kb.py](../../../backend/tests/unit/test_kb.py).

---

#### AUDIT-039 — UTF-8 BOM (`\ufeff`) breaks `.json` KB uploads and skips first-line Markdown headings

- [x] Implemented
- [x] Verified (automated / focused checks)
- [ ] Live tests verified *(N/A — unit chunking validation)*

**Severity:** Low. **Status:** Fixed and unit-verified on 2026-12-20 (pre-Phase 7 Audit Phase 3 remediation).

**Evidence & fix:** Updated `parse_and_chunk_bytes()` in
[knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py) to
decode UTF-8 text uploads using `"utf-8-sig"`, stripping a leading BOM before
JSON parsing, Markdown heading detection, text storage, and SHA-256 hashing.
Added unit tests covering BOM-prefixed `.json`, `.md`, `.txt`, and BOM-only
payloads in
[test_knowledge_chunking.py](../../../backend/tests/unit/test_knowledge_chunking.py).

**Sources:** [knowledge_chunking.py](../../../backend/app/services/knowledge_chunking.py),
[test_knowledge_chunking.py](../../../backend/tests/unit/test_knowledge_chunking.py).

---

### Resolved — SDK & Widget Recovery

#### AUDIT-033 — Concurrent `ApiClient` calls share an unscoped `tokenUpdate` slot

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(live stack concurrent `Promise.all` across two bound conversations plus unbound create passed scope isolation on 2026-12-22)*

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
- [x] Live tests verified *(live stack constructor validation and trimmed `endpoint`/`bot_id`/`token` init/end probe passed on 2026-12-22)*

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
- [x] Live tests verified *(live stack probe rejected hanging `token_provider` with `NETWORK_ERROR` in `209ms` at `request_timeout_ms: 200` and recovered cleanly on 2026-12-22)*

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
- [x] Live tests verified *(live stack probe rejected unbound replacement token with `401 UNAUTHORIZED` and resumed cleanly with conversation-bound token on 2026-12-22)*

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
- [x] Live tests verified *(live Chrome `phase_5.pw.ts` injected transient `503` on first `DELETE /api/v1/auth/session`, retried cleanly to `204`, and confirmed `401` on revoked token on 2026-12-22)*

**Severity:** Medium. **Status:** Fixed in Phase 5.4 on 2026-12-12.

**Evidence & fix:** `end_session()` now shares an in-flight `DELETE` request
and retains its successful result, clearing the cached promise on rejection so
the widget can retry revocation with the same SDK token while keeping local
state ended ([Phase 5.4 verification](../../archive/STATUS_HISTORY_2026-12.md#p54-sdk-widget-feedback-001--add-loading-error-retry-and-end-chat-controls)).

**Sources.** [client.ts](../../../sdk/src/client.ts#L192),
[anonymous session lifecycle](../../../MASTER_IMPLEMENTATION_PLAN.md#L262).

---

### Resolved — Docs & Acceptance Tooling

#### AUDIT-015 — The live-test guide can continue after a prerequisite or check fails

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(full Phases 1–4 backend + SDK, Phase 5, and Phase 6 demo live guide runs passed at `20261220_05` on 2026-12-22)*

**Severity:** Low. **Status:** Resolved on 2026-12-13.

**Resolution.** Each PowerShell 7.4+ block now stops on a failed native
command (`$PSNativeCommandUseErrorActionPreference = $true` and explicit exit
checks with `finally` cleanup). Failure injection verified execution stops at
failing setup, backend, SDK, and browser commands.

**Sources.** [Live-test guide](../../guides/phase-1-to-4-live-tests.md#L57),
[README status](../../../README.md#L10),
[Phase 4 checklist](../../../MASTER_IMPLEMENTATION_PLAN.md#L651).

---

#### AUDIT-018 — Bootstrap has no concurrent PostgreSQL acceptance test

- [x] Implemented *(N/A — verification gap; existing `startup_service()` already idempotent)*
- [x] Verified (automated / focused checks) *(verified via disposable Docker PostgreSQL 16 script)*
- [x] Live tests verified *(8 simultaneous `startup_service()` calls released via `asyncio.Barrier(8)` on a fresh empty `20261220_05` PostgreSQL 16 database on 2026-12-20: all 8 succeeded, `users=1`, `bots=1`, active operator owns default bot)*

**Severity:** Verification gap. **Status:** Verified on 2026-12-20.

**Sources.** [Startup service](../../../backend/app/services/startup_service.py#L50),
[Live bootstrap check](../../../backend/tests/live/phase_1_to_4.py#L171).

---

#### AUDIT-032 — Phase 1–4 live runner expects the previous schema

- [x] Implemented
- [x] Verified (automated / focused checks)
- [x] Live tests verified *(all 10 backend live acceptance groups passed against disposable PostgreSQL 16/`pgvector` at `20261220_05` and dedicated `sdk-live-test-redis` on 2026-12-20)*

**Severity:** Blocker for rerunning Phase 1–4 live suite. **Status:** Fixed and live-verified on 2026-12-20.

**Evidence & fix:** Updated [phase_1_to_4.py](../../../backend/tests/live/phase_1_to_4.py)
to resolve the expected Alembic head dynamically via
`ScriptDirectory.from_config(...)`, assert all eight public tables by name
(`alembic_version`, `users`, `bots`, `conversations`, `messages`,
`chat_requests`, `knowledge_documents`, `knowledge_chunks`), and verify
`knowledge_documents.embedding_fingerprint` exists. Updated the stale blocker
note in [phase-1-to-4-live-tests.md](../../guides/phase-1-to-4-live-tests.md).

**Sources.** [phase_1_to_4.py](../../../backend/tests/live/phase_1_to_4.py#L181-L215),
[phase-1-to-4-live-tests.md](../../guides/phase-1-to-4-live-tests.md).

---

#### AUDIT-041 — Existing local PostgreSQL volume collation-version mismatch (`2.41` vs `2.36`)

- [x] Implemented *(N/A — no database `REINDEX` or volume deletion needed; active image OS already matches volume)*
- [x] Verified (automated / focused checks) *(inspected `pg_database`, `pg_collation`, `ldd --version`, and image digest on `sdk_postgres_data`)*
- [x] Live tests verified *(verified on `sdk_postgres_data` via `docker compose up -d --wait postgres` on 2026-12-20: active image `pgvector/pgvector@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30` runs PostgreSQL 16.16 on Debian 13 glibc `2.41-12+deb13u5`; `chatbot`, `postgres`, and `template1` all report `datcollversion = 2.41`; `en_US.utf8` and `en_US` report `2.41 / 2.41`; ICU `en-US-x-icu` reports `153.128 / 153.128`; mismatched `pg_collation` rows = `0`; zero collation warnings in PostgreSQL logs)*

**Severity:** Low (local infrastructure maintenance). **Status:** Resolved / No longer reproduces on 2026-12-20.

*(Note: Pinning `pgvector/pgvector:pg16` by digest in deployment configs can
prevent future OS glibc version drift.)*

**Sources.** [December 9 verification report](../PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md#L93-L96),
[Phase 4.4 database checks](../../archive/STATUS_HISTORY_2026-12.md#p44-sdk-chatbot-client-001--implement-headless-chatbot-client),
[Live acceptance guide](../../guides/phase-1-to-4-live-tests.md#L259-L261).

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
8. Reconcile streaming documentation (`AUDIT-022`); cloud deployment (`AUDIT-023`)
   and npm publishing (`AUDIT-024`) were removed from scope on 2026-12-25,
   and `sdk/README.md` was added on 2026-12-25, leaving only an optional
   `v0.1.0` Git tag.
