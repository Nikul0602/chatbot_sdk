# Current Repository Status

Last updated: 2026-12-22 (IST)

## Implementation state

Phases 1–7 are implemented and verified. Their live acceptance results are recorded by
revision and date below. The platform includes operator bootstrap and authentication,
scoped SDK sessions, Redis rate limits, bot-scoped knowledge ingestion and
retrieval, and chat send and history routes. The SDK includes the headless
client and a browser widget with a transcript, composer, status and error
feedback, themes, accessibility controls, and a mount and teardown API.

The current migration head is `20261220_05`, which adds nullable
`knowledge_documents.embedding_fingerprint` on top of `20261211_04`
(conversation-scoped chat request idempotency). The private SDK package exports `Chatbot`,
`ApiClient` and shared types. The [local demo](../../README.md#run-the-whole-demo-in-docker)
runs in Docker or with host Vite. `DEMO_REPLIES=true` enables sample replies
for the selected bot without calling a provider. The default is `false`.

## Verification evidence

These are results from separate runs. Each work item lists its scope.

- **Backend:** `PRE-DEMO-001` passed 252 tests with one PostgreSQL-only
  skip. All 20 chat service tests then passed with PostgreSQL. The later
  `LOCAL-REPLIES-001` run passed 122 targeted tests with one opt-in skip.
  The `AUDIT-016` CI collection fix passed 375 tests with three skips in
  a clean Linux container, as well as Ruff and mypy.
- **SDK:** `PRE-DEMO-001` passed 91 Vitest and 29 Chrome widget tests,
  type checking, builds and package checks. The `AUDIT-035` Node 26 Docker
  update passed 103 Vitest tests, type checking, package exports, seven demo
  host tests, both builds, and the demo runtime preview check.
- **Phases 1–4:** Ten backend and six SDK live groups passed on 2026-12-09
  against FastAPI, PostgreSQL/pgvector and Redis with AI provider test doubles
  at migration `20261203_03`. The backend runner needs updated schema
  assertions before a rerun at the current head. See [AUDIT-032](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-032--phase-14-live-runner-expects-the-previous-schema).
- **Phase 5:** The 2026-12-13 Chrome live flow and follow-up passed against FastAPI,
  PostgreSQL/pgvector, and Redis with AI provider test doubles. It covered
  widget sends and retry, anonymous revocation, and authenticated resumption.
  See `P5.7-SDK-WIDGET-MOUNT-001` for the database checks.
- **Accessibility:** Automated Chrome checks covered keyboard focus, live
  region properties in the accessibility tree, forced-colors focus, and
  measured contrast. The user heard Windows Narrator announce send progress
  and the provider error during a manual test. Other speech checks remain
  pending in `P5.6-SDK-WIDGET-ACCESSIBILITY-001`.
- **Phase 6 — Public API, package exports and demo**
  - [6.1 Package exports](#p61-sdk-exports-001--export-the-public-sdk-api)
    passed public API and deep import checks on 2026-12-13.
  - [6.2 SDK build](#p62-sdk-build-001--build-and-verify-the-sdk-package)
    passed ESM, CommonJS and TypeScript checks in a clean project on 2026-12-13.
  - [6.3 Demo application](#p63-demo-001--run-the-public-sdk-against-a-local-backend)
    passed Chrome acceptance on 2026-12-15 against local FastAPI, disposable
    PostgreSQL/pgvector and Redis, and fake AI providers. The Docker build
    with Vite 6.4.6 passed sample reply, history and End chat checks on both
    loopback origins.
- **Phase 7 — Testing & Hardening:** Passed on 2026-12-22. Linux Docker pytest
  passed `378 passed, 3 skipped` (including `test_main.py`, `test_database.py`,
  and new Phase 7.1/7.2 tests), Ruff, mypy (`57 source files`), and `pip check`.
  SDK checks passed typecheck, `103` Vitest tests, build, package checks, and
  `30` Chrome widget tests. Live Docker acceptance passed all `10` backend
  groups (`20261220_05`), `6` SDK groups, `phase_5.pw.ts` (`PG_COUNTS=0|1|2|1`),
  `phase_6.pw.ts` (`7` demo host tests, Vite `6.4.6` build, `PG_COUNTS=0|0|0`),
  and targeted probes for `AUDIT-001`, `002`, `010`, `011`, `013`, `017`, `033`,
  and `036`. All 13 Phase 7.5 security checklist items are signed off.
- **Local tooling:** Windows Application Control blocked the host Psycopg
  driver again. Compose runs the API and optional demo with PostgreSQL
  and Redis. See `LOCAL-API-001` and `LOCAL-DEMO-001`.

## Current stop condition

Phase 7 testing, live acceptance (with AI provider test doubles), and the
security checklist review are complete. Phase 8 has not started. `AUDIT-042`
(real AI-provider smoke check) remains deferred until credentials are
configured before Phase 8. Further implementation, publishing, and deployment
require separate authorization.

## Tracked work items

### P7-TESTING-HARDENING-001 — Phase 7 testing, live acceptance, and security review

Status: Implemented, verified, and live-verified with provider doubles (`2026-12-22`).

Phase: Phase 7 — Testing & Hardening

Last updated: 2026-12-22 (IST)

Completed work:

- Added unit test verifying a knowledge-retrieval `AIProviderError` aborts
  before LLM generation, persistence, and clears the `ChatRequest` lease in
  `backend/tests/unit/test_chat_service.py`.
- Added integration tests exercising `ChatService` + `LLMService` auth/UUID/content
  bounds (`401`/`422`/`4000`/`4001`/whitespace) in
  `backend/tests/integration/test_chat_api.py` and second anonymous session,
  revocation, and signed token expiry (`max_expires_at`) blocking in
  `backend/tests/integration/test_conversations_api.py`.
- Added network-failure (`route.abort("failed")`) with `request_id`-preserving
  retry coverage in `sdk/tests/browser/chat_widget.pw.ts`.
- Extended `sdk/tests/live/phase_5.pw.ts` to cover transient `503` End chat
  retry (`AUDIT-014`) and a fresh second anonymous visit starting a separate
  conversation while failing `404` against the deleted conversation.
- Verified all 13 Phase 7.5 security checklist items against source code,
  `sdk/src/`, `sdk/dist/`, `demo/src/`, automated tests, and live probes.
- Ran consolidated disposable Docker live acceptance at Alembic head
  `20261220_05`, including targeted probes closing pending live checks for
  `AUDIT-001`, `002`, `010`, `011`, `013`, `014`, `015`, `017`, `033`, and
  `036`, then dropped disposable databases and removed temporary containers
  without touching `sdk_postgres_data`.

Files changed:

- `backend/tests/unit/test_chat_service.py`
- `backend/tests/integration/test_chat_api.py`
- `backend/tests/integration/test_conversations_api.py`
- `sdk/tests/browser/chat_widget.pw.ts`
- `sdk/tests/live/phase_5.pw.ts`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- Host backend focused run: `ruff check app tests` (`All checks passed!`),
  `ruff format --check` on the 3 modified Python test files (`3 files already formatted`),
  `pytest` on those 3 files (`57 passed, 1 skipped in 5.30s`).
- Host SDK run: `npm run typecheck` passed, `npm test` (`103 passed`),
  `npm run build` passed (ESM/CJS/DTS), `npm run test:package` passed,
  `PLAYWRIGHT_CHANNEL=chrome npm run test:widget` (`30 passed (22.8s)`).
- Linux Docker backend run (`python:3.12-slim`): `pytest -p no:cacheprovider -rs -q`
  (`378 passed, 3 skipped in 14.61s`, including `test_main.py` exact
  `65,536`/`65,537` boundary + `413` CORS and `test_database.py`; skips: 2
  `test_local_compose.py` Docker Compose unavailable, 1 `test_chat_service.py:417`
  requires PostgreSQL), `ruff check app tests` (`All checks passed!`),
  `mypy --no-incremental --config-file pyproject.toml app`
  (`Success: no issues found in 57 source files`), `pip check`
  (`No broken requirements found.`).
- Live acceptance stack (`20261220_05`, disposable PostgreSQL 16/`pgvector` and
  Redis 7, provider test doubles):
  - `python tests/live/phase_1_to_4.py check` -> `PASS all 10 backend live acceptance groups`.
  - `node node_modules/.cache/phase4-live.mjs` -> `PASS all 6 SDK live acceptance groups`.
  - Targeted backend probes -> `PASS AUDIT-002 and AUDIT-017`, `PASS AUDIT-001`
    (`7 chunks in 0.03s`), `PASS AUDIT-011` (live Uvicorn unexpected `500` CORS
    allowed vs untrusted, sanitized JSON body).
  - Targeted SDK probes -> `PASS AUDIT-036`, `PASS AUDIT-010` (`209ms` timeout +
    recovery), `PASS AUDIT-013`, `PASS AUDIT-033`.
  - `playwright test --config playwright.live.config.mjs` -> `1 passed (8.3s)`,
    PostgreSQL counts `0|1|2|1`.
  - Demo host checks + Phase 6 live flow (`20261220_05`, disposable stack using
    `sdk-api:latest` with current `app`, `alembic`, and `tests/live` mounted
    read-only): `demo` `npm test` (`7 passed`), `npm run build`
    (`vite v6.4.6`, `0` secret matches in `demo/dist/`),
    `playwright test --config playwright.demo.config.mjs` -> `1 passed (5.7s)`,
    PostgreSQL counts `0|0|0`.
- Static secret scan: `0` matches for provider/platform/installation secret
  patterns in `sdk/src/`, `sdk/dist/`, `demo/src/`, and `demo/dist/`.

Remaining work:

- `AUDIT-042` real AI-provider connectivity smoke test (deferred until
  credentials are configured before Phase 8).
- Optional `AUDIT-012` real `[local-embeddings]` Qwen3 model check when that
  optional extra is enabled.

Blockers: None for Phase 7 (`AUDIT-042` remains blocked on real provider credentials for Phase 8).

Next action: Wait for explicit user approval to configure credentials for `AUDIT-042` or begin Phase 8 (`Deployment & Publishing`).

### AUDIT-041 — Local PostgreSQL volume collation-version mismatch (`2.41` vs `2.36`)

Status: Verified resolved (`2026-12-20`); no `REINDEX` or volume reset required.

Phase: Pre-Phase 7 maintenance check for Audit Phase 5 (Verification Runners & Acceptance)

Last updated: 2026-12-20 (IST)

Completed work:

- Started `postgres` from `docker-compose.yml` against existing persistent
  volume `sdk_postgres_data`, inspected `ldd --version`, image digest,
  `pg_database.datcollversion`, `pg_collation`, and container logs, and stopped
  the temporary container/network cleanly with `docker compose down` without
  removing `sdk_postgres_data`.
- No database mutation, `REINDEX DATABASE`, or volume deletion was needed
  because the active image OS glibc already matches the volume (`2.41`).

Files changed:

- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `pgvector/pgvector:pg16` image:
  `pgvector/pgvector@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30`
  (PostgreSQL `16.16 (Debian 16.16-1.pgdg13+1)`, Debian GLIBC `2.41-12+deb13u5`).
- `chatbot`, `postgres`, and `template1` all report `datcollversion = 2.41`.
- `en_US.utf8` and `en_US` report `2.41 / 2.41`; `en-US-x-icu` reports
  `153.128 / 153.128`; `en-US-u-va-posix-x-icu` reports
  `153.128.46 / 153.128.46`.
- Query for mismatched `pg_collation` rows (`collversion <> pg_collation_actual_version(oid)`):
  `0 rows`. Zero collation warnings in PostgreSQL logs.

Remaining work:

- None for `AUDIT-041` (pinning the `pgvector/pgvector:pg16` digest in
  deployment configs can optionally prevent future glibc drift).

Blockers:

- None.

Next action:

- None for `AUDIT-041`.

### AUDIT-042 — Real AI-provider connectivity and generated-answer quality smoke verification

Status: Blocked on missing real AI-provider credentials (`2026-12-20`).

Phase: Pre-Phase 7/8 verification for Audit Phase 5 (Verification Runners & Acceptance)

Last updated: 2026-12-20 (IST)

Completed work:

- Checked `.env` variable presence (without printing secret values) and
  confirmed `backend/.env` does not exist.

Files changed:

- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- Root `.env` check: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`,
  `OPENROUTER_API_KEY`, and `EMBEDDING_API_KEY` are all unset; `OPENAI_MODEL`,
  `GEMINI_MODEL`, `ANTHROPIC_MODEL`, and `OPENROUTER_MODEL` are all
  `replace-me`; `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, and
  `EMBEDDING_BASE_URL` are unset; `DEMO_REPLIES` is `true`.
- `backend/.env exists: False`.
- No live external AI-provider calls were executed.

Remaining work:

- Once real credentials/model names for the desired LLM and embedding
  provider(s) are placed in `.env` (or an isolated test env file), run one
  bounded smoke check on disposable data covering ingestion, vector retrieval,
  grounded answer quality, no-match behavior, and clean `aclose()`.

Blockers:

- Missing real AI-provider API key(s), model names, and `EMBEDDING_PROVIDER`
  configuration in local `.env`.

Next action:

- Wait for the user to configure real provider credentials locally and confirm
  which provider(s)/model(s) to smoke-test (or defer `AUDIT-042` to before
  Phase 8 release).

### AUDIT-032 — Update Phase 1–4 live runner schema assertions to current Alembic head

Status: Implemented, formatted, and live-verified (`2026-12-20`).

Phase: Pre-Phase 7 remediation for Audit Phase 5 (Verification Runners & Acceptance)

Last updated: 2026-12-20 (IST)

Completed work:

- Updated `backend/tests/live/phase_1_to_4.py` to resolve the expected Alembic
  head dynamically via `ScriptDirectory.from_config(...)`, assert all 8 public
  tables by name (`alembic_version`, `users`, `bots`, `conversations`,
  `messages`, `chat_requests`, `knowledge_documents`, `knowledge_chunks`), and
  confirm `knowledge_documents.embedding_fingerprint` exists.
- Updated the stale blocker warning in
  `docs/guides/phase-1-to-4-live-tests.md`.

Files changed:

- `backend/tests/live/phase_1_to_4.py`
- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check tests/live/phase_1_to_4.py` -> `All checks passed!`
- `ruff format --check tests/live/phase_1_to_4.py` -> `1 file already formatted`
- Live Docker run (`2026-12-20`, disposable `pgvector/pgvector:pg16` database
  `chatbot_live_test_audit32` migrated to `20261220_05`, dedicated
  `sdk-live-test-redis`, and rebuilt `backend/` API image; cleaned up
  afterward):
  - `python tests/live/phase_1_to_4.py check` ->
    `PASS all 10 backend live acceptance groups`.

Remaining work:

- None for `AUDIT-032` backend runner scope (SDK live runner block in the
  guide was not re-run in this increment).

Blockers:

- None.

Next action:

- Continue with remaining Audit Phase 5 items when authorized (`AUDIT-041`
  local DB collation maintenance, `AUDIT-042` authorized real AI-provider smoke
  run).

### AUDIT-018 — Concurrent PostgreSQL bootstrap acceptance verification

Status: Live-verified against disposable PostgreSQL 16 (`2026-12-20`).

Phase: Pre-Phase 7 verification for Audit Phase 5 (Verification Runners & Acceptance)

Last updated: 2026-12-20 (IST)

Completed work:

- Ran 8 overlapping `startup_service()` calls released simultaneously via
  `asyncio.Barrier(8)` against a fresh empty `chatbot_live_test_audit018`
  PostgreSQL 16 database migrated from scratch through `20261220_05`
  (`"" -> 20261104_01 -> 20261116_02 -> 20261203_03 -> 20261211_04 -> 20261220_05`).
- No runtime source changes were required.

Files changed:

- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- Disposable Docker PostgreSQL 16 run (`2026-12-20`, `audit-p5-net`, cleaned up
  afterward):
  - `{"check": "AUDIT-018_concurrent_bootstrap", "status": "PASS", "concurrent_attempts": 8, "users": 1, "bots": 1}`
  - Verified the single active operator (`_OPERATOR_ID`) owns the single default
    bot (`DEFAULT_BOT_ID`).

Remaining work:

- None for `AUDIT-018`.

Blockers:

- None.

Next action:

- Address `AUDIT-041` (persistent local PostgreSQL collation refresh) and
  `AUDIT-042` (authorized real AI-provider smoke run) when ready.

### AUDIT-021 — Bound `/api/v1/health` readiness deadline and add `/api/v1/live` liveness probe

Status: Implemented, automated-verified, and live-verified against disposable Docker stack (`2026-12-20`).

Phase: Pre-Phase 7 remediation for Audit Phase 4 (Runtime, Providers, Logging & Cleanup)

Last updated: 2026-12-20 (IST)

Completed work:

- Added `HEALTH_CHECK_TIMEOUT_SECONDS = 5.0` around the parallel
  PostgreSQL/Redis readiness checks inside `/api/v1/health` in
  `backend/app/api/v1/health.py`, returning sanitized `503` on timeout while
  cancelling stalled dependency probes cleanly.
- During live `docker pause audit-p4-pg` verification, caught that
  `asyncio.timeout(5.0)` waited an extra `~5s` (`10s` total) on `psycopg`'s
  query cancellation timeout. Switched `/api/v1/health` to
  `asyncio.wait(..., timeout=HEALTH_CHECK_TIMEOUT_SECONDS)` with per-loop
  single-flight probe tracking (`WeakKeyDictionary` + `functools.partial`) so
  timed-out probes unwind in the background without blocking the `503` response
  or piling up duplicate DB connections.
- Added a process-only liveness endpoint `GET /api/v1/live` returning
  `200 {"status": "ok"}` without querying PostgreSQL or Redis.
- Added unit/integration coverage for stalled DB/Redis cancellation,
  slow-cancel non-blocking retry, and dependency-free `/api/v1/live` responses
  in `backend/tests/integration/test_health.py`.

Files changed:

- `backend/app/api/v1/health.py`
- `backend/tests/integration/test_health.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check app/api/v1/health.py tests/integration/test_health.py` ->
  formatted cleanly.
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/integration/test_health.py -p no:cacheprovider -q` ->
  `10 passed in 4.87s`
- Full `pytest -p no:cacheprovider -rs -q` (prior to the `asyncio.wait`
  refinement) -> `8 failed, 366 passed, 3 skipped in 26.09s` (same 8 host
  `psycopg_binary` Windows Application Control blocks and 3 skips).
- Live Docker verification (`2026-12-20`, disposable `pgvector/pgvector:pg16`,
  `redis:7`, and rebuilt `backend/` API image on `audit-p4-net`, cleaned up
  afterward without touching persistent `postgres_data` or `.env`):
  - Initial run with `asyncio.timeout(5.0)` reproduced `psycopg` cancellation
    hang (`query cancellation failed: cancellation timeout expired`,
    `urllib` `10s` `TimeoutError`).
  - Re-run after `asyncio.wait` + single-flight fix:
    `warm_health: 200`; `redis_paused_live: 200 (0.035s)`;
    `redis_paused_health: 503 (2.009s)`; `pg_paused_live: 200 (0.02s)`;
    `pg_paused_health: 503 (5.004s)`; `pg_paused_health_retry: 503 (0.002s)`;
    `recovered_health_attempt_1: 200`.

Remaining work:

- None for `AUDIT-021` scope.

Blockers:

- None for `AUDIT-021` verification (host Windows Application Control still
  blocks `psycopg_binary` `pq` DLL for 8 local non-Docker tests).

Next action:

- Audit Phase 4 (`AUDIT-021`, `027`, `028`, `031`, `034`) is complete in code
  and automated tests; wait for approval before starting Audit Phase 5
  (`AUDIT-032`, `AUDIT-041`, `AUDIT-018`, `AUDIT-042`) or live checks.

### AUDIT-031 — Inspect idempotent replay and `409` conflicts before charging chat rate limits

Status: Implemented, unit-verified, and live-verified against disposable Docker stack (`2026-12-20`).

Phase: Pre-Phase 7 remediation for Audit Phase 4 (Runtime, Providers, Logging & Cleanup)

Last updated: 2026-12-20 (IST)

Completed work:

- Updated `ChatService.send_message()` in
  `backend/app/services/chat_service.py` to check `ChatRequest` in a short
  read-only transaction (without `FOR UPDATE`) ahead of
  `enforce_session_request_limits()` when `request_id` is supplied, so
  completed idempotent replays, `409 MESSAGE_IN_PROGRESS`, and
  `409 IDEMPOTENCY_CONFLICT` do not consume session or daily AI quotas.
- Preserved quota charging for new messages (`request_id is None` or absent
  row) and failed/expired-lease retries that re-run generation before
  reserving the lease under `FOR UPDATE`.
- Added `limit.await_count` assertions covering demo replay, completed replay,
  `ChatRequestConflict`, failed-lease retry, overlapping
  `ChatRequestInProgress`, and expired-lease recovery in
  `backend/tests/unit/test_chat_service.py`.

Files changed:

- `backend/app/services/chat_service.py`
- `backend/tests/unit/test_chat_service.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` -> `4 files already formatted`
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/integration/test_health.py tests/unit/test_chat_service.py -p no:cacheprovider -rs -q` ->
  `37 passed, 1 skipped in 5.55s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 366 passed, 3 skipped in 26.09s` (same 8 host `psycopg_binary`
  Windows Application Control failures and 3 expected skips noted under
  `AUDIT-021`).
- Live Docker verification (`2026-12-20`, disposable `pgvector/pgvector:pg16`,
  `redis:7`, and rebuilt `backend/` API image on `audit-p4-net` with
  `RATE_LIMIT_SESSION_REQUESTS=2` and `DEMO_REPLIES=true`):
  - `POST /api/v1/conversations` consumed slot `1/2`, `initial_send` consumed
    slot `2/2` (`200`), `replay` (`200`, identical message IDs),
    `conflict` (`409 IDEMPOTENCY_CONFLICT`), `in_progress`
    (`409 MESSAGE_IN_PROGRESS`, `Retry-After: 1`), `new_send` (`429 RATE_LIMITED`),
    `expired_lease_retry` (`429 RATE_LIMITED`) -> `PASS`.

Remaining work:

- None for `AUDIT-031` scope.

Blockers:

- None for `AUDIT-031` verification (host Windows Application Control blocks
  `psycopg_binary` `pq` DLL for the 8 unrelated full-suite tests).

Next action:

- Audit Phase 4 is complete in code and automated tests; wait for approval
  before starting Audit Phase 5 (`AUDIT-032`, `AUDIT-041`, `AUDIT-018`,
  `AUDIT-042`) or live checks.

### AUDIT-034 — Enforce 90s HTTP timeouts and zero retries across all LLM adapters

Status: Implemented and unit-verified; live-stack check N/A (mocked/unit client configuration check).

Phase: Pre-Phase 7 remediation for Audit Phase 4 (Runtime, Providers, Logging & Cleanup)

Last updated: 2026-12-20 (IST)

Completed work:

- Added shared `LLM_REQUEST_TIMEOUT_SECONDS = 90.0` in
  `backend/app/integrations/ai_provider.py`.
- Reused `LLM_REQUEST_TIMEOUT_SECONDS` with `max_retries=0` in
  `backend/app/integrations/openai_provider.py`,
  `backend/app/integrations/anthropic_provider.py`, and
  `backend/app/integrations/openrouter_provider.py`.
- Configured `types.HttpOptions(timeout=int(LLM_REQUEST_TIMEOUT_SECONDS * 1000), retry_options=types.HttpRetryOptions(attempts=1))`
  in `backend/app/integrations/gemini_provider.py`.
- Updated constructor assertions across all four provider adapters in
  `backend/tests/unit/test_ai_provider.py`.

Files changed:

- `backend/app/integrations/ai_provider.py`
- `backend/app/integrations/openai_provider.py`
- `backend/app/integrations/anthropic_provider.py`
- `backend/app/integrations/openrouter_provider.py`
- `backend/app/integrations/gemini_provider.py`
- `backend/tests/unit/test_ai_provider.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` -> all 10 changed `AUDIT-034`/`AUDIT-028` files
  formatted cleanly.
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/unit/test_ai_provider.py tests/unit/test_auth_service.py tests/unit/test_conversation_service.py tests/unit/test_chat_service.py -p no:cacheprovider -rs -q` ->
  `57 passed, 1 skipped in 10.86s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 363 passed, 3 skipped in 33.42s` (all 8 failures are the known
  host Windows Application Control block loading `psycopg_binary` `pq` DLL:
  7 in `tests/integration/test_main.py` and 1 in
  `tests/unit/test_database.py::test_engine_uses_configured_async_postgresql_url_without_connecting`;
  skips: 2 in `tests/integration/test_local_compose.py`, 1 in
  `tests/unit/test_chat_service.py`).

Remaining work:

- None for `AUDIT-034` scope (live-stack check N/A; real provider connectivity
  remains tracked in `AUDIT-042`).

Blockers:

- None for `AUDIT-034` scope (host Windows Application Control blocks
  `psycopg_binary` `pq` DLL for the 8 unrelated full-suite tests).

Next action:

- Continue with the next user-approved Audit Phase 4 item (`AUDIT-021` or
  `AUDIT-031`) when authorized.

### AUDIT-028 — Scope anonymous session cleanup DB transactions separately from Redis I/O

Status: Implemented, unit-verified, and live-verified against disposable Docker stack (`2026-12-20`).

Phase: Pre-Phase 7 remediation for Audit Phase 4 (Runtime, Providers, Logging & Cleanup)

Last updated: 2026-12-20 (IST)

Completed work:

- Added keyword-only `commit: bool = True` to
  `delete_anonymous_session_conversations()` in
  `backend/app/services/conversation_service.py`, rolling back implicit read
  transactions on empty results when `commit=True`.
- Wrapped every database delete and `list_stale_anonymous_sessions()` query in
  `cleanup_expired_anonymous_sessions()` in
  `backend/app/services/auth_service.py` with explicit
  `async with session.begin():` blocks (`commit=False`), ensuring all Redis
  `zrangebyscore`, `get`, and `zrem` calls run outside open DB transactions.
- Updated `backend/tests/unit/test_auth_service.py` to track
  `session.in_transaction` across every Redis call (including zero-row deletes
  and stale fallback loops) and added
  `test_delete_anonymous_session_conversations_respects_commit_and_empty_rollback`
  in `backend/tests/unit/test_conversation_service.py`.

Files changed:

- `backend/app/services/auth_service.py`
- `backend/app/services/conversation_service.py`
- `backend/tests/unit/test_auth_service.py`
- `backend/tests/unit/test_conversation_service.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` -> all 10 changed `AUDIT-034`/`AUDIT-028` files
  formatted cleanly.
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/unit/test_ai_provider.py tests/unit/test_auth_service.py tests/unit/test_conversation_service.py tests/unit/test_chat_service.py -p no:cacheprovider -rs -q` ->
  `57 passed, 1 skipped in 10.86s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 363 passed, 3 skipped in 33.42s` (same 8 host `psycopg_binary`
  Windows Application Control failures and 3 expected skips noted under
  `AUDIT-034`).
- Live Docker verification (`2026-12-20`, disposable `pgvector/pgvector:pg16`
  and `redis:7` on `audit-p4-net`):
  - `deleted_conversations: 2` (expired + stale unindexed), zero-row & expired
    ZSET entries removed, active session retained, `redis_calls_checked: 7`,
    `max_idle_in_tx: 0` (checked via both SQLAlchemy `in_transaction()` and
    PostgreSQL `pg_stat_activity`) -> `PASS`.

Remaining work:

- None for `AUDIT-028` scope.

Blockers:

- None for `AUDIT-028` verification (host Windows Application Control blocks
  `psycopg_binary` `pq` DLL for the 8 unrelated full-suite tests).

Next action:

- Continue with the next user-approved Audit Phase 4 item (`AUDIT-021` or
  `AUDIT-031`) when authorized.

### AUDIT-008 — Detect and reject incompatible or mixed embedding configurations during retrieval

Status: Implemented, unit-verified, and live-verified against disposable Docker stack (`2026-12-20`).

Phase: Pre-Phase 7 remediation for Audit Phase 3 (Knowledge Base, Embeddings & CLI)

Last updated: 2026-12-20 (IST)

Completed work:

- Added nullable `embedding_fingerprint` (`String(64)`) to `KnowledgeDocument`
  in `backend/app/models/knowledge.py` and Alembic migration
  `backend/app/migrations/versions/20261220_05_add_embedding_fingerprint.py`
  (`down_revision = "20261211_04"`). Legacy rows with `NULL` fall back to
  `embedding_model` matching until reindexed.
- Added `compute_embedding_fingerprint()`, `resolve_settings_embedding_identity()`,
  and `get_embedding_fingerprint()` in
  `backend/app/integrations/embedding_provider.py` hashing `provider`, `model`,
  `dimensions`, `query_framing`, and `normalized`, and exposed
  `embedding_fingerprint` across all four embedding adapters and
  `LazyEmbeddingProvider`.
- Added `list_indexed_embedding_identities()`, fingerprint persistence on
  create/replace, and compatibility SQL filtering in `search_similar_chunks()`
  in `backend/app/database/repositories/knowledge_repository.py`.
- Added `EmbeddingModelMismatchError(AIProviderError)` in
  `backend/app/services/knowledge_service.py`, enforcing compatibility before
  provider initialization/embedding and again before returning search results,
  and updated `_apply_document_update()` so changed fingerprints re-embed
  instead of no-oping.
- Updated existing fake repositories in
  `backend/tests/unit/test_knowledge_service.py`,
  `backend/tests/unit/test_kb.py`, and
  `backend/tests/unit/test_chat_service.py` for
  `list_indexed_embedding_identities`, and added focused unit tests covering
  provider switches, same-model/different-provider switches, partial reindex
  mixes, legacy `NULL` match/mismatch, concurrent mid-flight switches,
  fingerprint-triggered re-embedding, CLI mismatch exit codes, and offline
  migration rendering.

Files changed:

- `backend/app/models/knowledge.py`
- `backend/app/migrations/versions/20261220_05_add_embedding_fingerprint.py`
- `backend/app/integrations/embedding_provider.py`
- `backend/app/database/repositories/knowledge_repository.py`
- `backend/app/services/knowledge_service.py`
- `backend/tests/unit/test_database.py`
- `backend/tests/unit/test_embedding_provider.py`
- `backend/tests/unit/test_knowledge_service.py`
- `backend/tests/unit/test_kb.py`
- `backend/tests/unit/test_chat_service.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` passed on `app/api/v1/knowledge.py`,
  `app/database/repositories/knowledge_repository.py`,
  `app/migrations/versions/20261220_05_add_embedding_fingerprint.py`,
  `app/integrations/embedding_provider.py`, `app/main.py`,
  `app/services/knowledge_service.py`, `tests/unit/test_database.py`,
  `tests/unit/test_kb.py`, and `tests/unit/test_chat_service.py` (pre-existing
  formatting diffs remain outside edited lines in `app/models/knowledge.py`,
  `tests/unit/test_embedding_provider.py`, and
  `tests/unit/test_knowledge_service.py`).
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/unit/test_embedding_provider.py tests/unit/test_knowledge_service.py tests/integration/test_knowledge_api.py tests/unit/test_kb.py tests/unit/test_database.py -k "not test_engine_uses_configured_async_postgresql_url_without_connecting" -p no:cacheprovider -q` ->
  `64 passed, 1 deselected in 5.27s`
- `pytest tests/unit/test_chat_service.py -p no:cacheprovider -rs -q` ->
  `28 passed, 1 skipped in 10.97s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 362 passed, 3 skipped in 37.32s` (all 8 failures are the known
  host Windows Application Control block loading `psycopg_binary` `pq` DLL:
  7 in `tests/integration/test_main.py` and 1 in
  `tests/unit/test_database.py::test_engine_uses_configured_async_postgresql_url_without_connecting`;
  skips: 2 in `tests/integration/test_local_compose.py`, 1 in
  `tests/unit/test_chat_service.py`).
- Live Docker verification (`2026-12-20`, disposable `pgvector/pgvector:pg16`,
  `redis:7`, rebuilt `backend/` API image, and local stub HTTP embeddings
  server on `audit-p3-net`; cleaned up afterward without touching persistent
  `postgres_data` or `.env`):
  - Alembic migration `20261211_04` -> `20261220_05` (`character varying(64)`,
    nullable, legacy row preserved as `NULL`) -> downgrade `20261211_04` ->
    re-upgrade `20261220_05` -> `PASS`.
  - Legacy `NULL` match (`app.kb query`, `1` stub call), legacy `NULL` mismatch
    (`exit 1`, `0` stub calls), `app.kb reindex` backfill, HTTP upload + no-op
    `PUT` (`0` stub calls), mixed-fingerprint fail-closed on both `app.kb query`
    (`exit 1`, `0` stub calls) and HTTP `POST /api/v1/conversations/{id}/messages`
    (`502 AI_PROVIDER_ERROR`, `0` stub calls, generic safe body),
    same-model/different-provider `PUT` re-embed (`1` stub call), and full
    reindex recovery -> `AUDIT-008: PASS`.
  - Container logs showed structured JSON with `request_id` correlation and zero
    tracebacks or secret leaks.

Remaining work:

- Dual-version blue/green index rebuild, atomic activation swap, and rollback
  tables are optional follow-up scope if zero-downtime model migration is later
  requested.

Blockers:

- None for `AUDIT-008` verification (host Windows Application Control still
  blocks `psycopg_binary` `pq` DLL for 8 local non-Docker tests).

Next action:

- Continue with the next user-approved Audit Phase 4 item (`AUDIT-034`,
  `AUDIT-028`, `AUDIT-021`, or `AUDIT-031`) or schedule live verification.

### AUDIT-012 — Cache local Qwen3 embedding encoder with concurrency bounds and lifecycle cleanup

Status: Implemented and unit-verified; stubbed Linux container check passed (`2026-12-20`); real `[local-embeddings]` model check pending.

Phase: Pre-Phase 7 remediation for Audit Phase 3 (Knowledge Base, Embeddings & CLI)

Last updated: 2026-12-20 (IST)

Completed work:

- Added process-local `_get_or_load_local_encoder()` caching keyed by
  `(model, dimensions)` protected by `threading.Lock`, per-event-loop
  `asyncio.Lock` serialization via `get_embedding_provider_async()`, and
  per-event-loop `asyncio.Semaphore(LOCAL_EMBEDDING_MAX_CONCURRENCY)` (`1`)
  bounding concurrent `encode()` calls in
  `backend/app/integrations/embedding_provider.py`. Failed loads are not
  cached, config changes evict prior encoders, and direct
  `Qwen3LocalEmbeddingProvider(settings)` construction remains uncached for
  isolated unit tests.
- Wired `close_shared_embedding_providers()` into FastAPI shutdown in
  `backend/app/main.py` and routed `LazyEmbeddingProvider.embed_texts()` and
  `KnowledgeService.retrieve_relevant_context()` through
  `get_embedding_provider_async()`.
- Restored `backend/app/api/v1/knowledge.py`, which had a corrupted partial
  edit (`21:31:24`, duplicate `AsyncGenerator` import, stray
  `if self.provider is not None:`, missing `get_embedding_provider` signature)
  found during preflight.
- Added unit tests in `backend/tests/unit/test_embedding_provider.py` verifying
  repeated reuse, serialized single cold-start load across 5 concurrent
  requests, bounded inference concurrency (`max_active == 1`), config-change
  eviction, failure recovery, shutdown hook registration, and cache clearing.
- Documented that each API worker process owns its own cached encoder instance
  for deployment RAM sizing.

Files changed:

- `backend/app/integrations/embedding_provider.py`
- `backend/app/main.py`
- `backend/app/services/knowledge_service.py`
- `backend/app/api/v1/knowledge.py`
- `backend/tests/unit/test_embedding_provider.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` passed on `app/integrations/embedding_provider.py`,
  `app/main.py`, `app/services/knowledge_service.py`, and
  `app/api/v1/knowledge.py`.
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/unit/test_embedding_provider.py tests/unit/test_knowledge_service.py tests/integration/test_knowledge_api.py tests/unit/test_kb.py tests/unit/test_database.py -k "not test_engine_uses_configured_async_postgresql_url_without_connecting" -p no:cacheprovider -q` ->
  `64 passed, 1 deselected in 5.27s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 362 passed, 3 skipped in 37.32s` (same 8 host `psycopg_binary`
  Windows Application Control failures and 3 expected skips noted under
  `AUDIT-008`).
- Live Docker container runtime verification (`2026-12-20`, real PostgreSQL 16 +
  `pgvector` with stubbed `sentence_transformers` inside rebuilt Linux Python
  3.12 API image; base `backend/Dockerfile` does not install the optional
  `[local-embeddings]` extra):
  - `inits_after_5_concurrent`: `1`
  - `max_concurrent_encode`: `1`
  - `inits_after_shutdown_reload`: `2`

Remaining work:

- Real `[local-embeddings]` (`sentence-transformers` / `Qwen3-Embedding-0.6B`)
  load and memory benchmark when that optional extra is installed and authorized.

Blockers:

- None for unit scope (same host `psycopg_binary` DLL block affects the 8
  unrelated full-suite tests noted under `AUDIT-008`).

Next action:

- Audit Phase 3 (`AUDIT-008`, `012`, `029`, `030`, `037`, `039`) is complete in
  code and unit tests; wait for approval before starting Audit Phase 4 items
  (`AUDIT-034`, `AUDIT-028`, `AUDIT-021`, `AUDIT-031`).

### AUDIT-029 — Offload KB parsing/chunking and enforce embedding timeouts and deadlines

Status: Implemented, unit-verified, and live-verified against disposable Docker stack (`2026-12-20`).

Phase: Pre-Phase 7 remediation for Audit Phase 3 (Knowledge Base, Embeddings & CLI)

Last updated: 2026-12-20 (IST)

Completed work:

- Added `EMBEDDING_REQUEST_TIMEOUT_SECONDS = 30.0` in
  `backend/app/integrations/embedding_provider.py`, configured
  `timeout=EMBEDDING_REQUEST_TIMEOUT_SECONDS` and `max_retries=0` on
  `AsyncOpenAI` in `OpenAIEmbeddingProvider` and
  `OpenAICompatibleEmbeddingProvider`, and configured
  `types.HttpOptions(timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1))`
  on `genai.Client` in `GeminiEmbeddingProvider`.
- Normalized `TimeoutError` across `OpenAIEmbeddingProvider`,
  `GeminiEmbeddingProvider`, `OpenAICompatibleEmbeddingProvider`, and
  `Qwen3LocalEmbeddingProvider` to
  `AIProviderError("Embedding provider request timed out.")` with `__cause__`
  suppressed.
- Added `EMBEDDING_INGESTION_DEADLINE_SECONDS = 120.0` around batch embedding
  in `_embed_chunks_before_write()` and `EMBEDDING_REQUEST_TIMEOUT_SECONDS`
  around query embedding in `retrieve_relevant_context()` in
  `backend/app/services/knowledge_service.py`, normalizing timeouts to
  `AIProviderError`.
- Offloaded synchronous `parse_and_chunk_bytes()` (`create_document`,
  `update_document`) and `chunk_normalized_content()` (`reindex_bot`) via
  `asyncio.to_thread()`.
- Added unit tests for timeout/retry client options, `TimeoutError`
  normalization, ingestion/query deadlines, and worker-thread offloading.

Files changed:

- `backend/app/integrations/embedding_provider.py`
- `backend/app/services/knowledge_service.py`
- `backend/tests/unit/test_embedding_provider.py`
- `backend/tests/unit/test_knowledge_service.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` on changed `AUDIT-029` production files passed;
  `tests/unit/test_embedding_provider.py` and
  `tests/unit/test_knowledge_service.py` each have only pre-existing formatting
  diffs outside the added lines (lines 51–53/104–106/170–172 and 355–366).
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/unit/test_embedding_provider.py tests/unit/test_knowledge_service.py tests/integration/test_knowledge_api.py tests/unit/test_kb.py -p no:cacheprovider -q` ->
  `51 passed in 4.81s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 352 passed, 3 skipped in 50.68s` (all 8 failures are the known
  host Windows Application Control block loading `psycopg_binary` `pq` DLL:
  7 tests in `tests/integration/test_main.py` and 1 test in
  `tests/unit/test_database.py::test_engine_uses_configured_async_postgresql_url_without_connecting`;
  skips: 2 in `tests/integration/test_local_compose.py`, 1 in
  `tests/unit/test_chat_service.py`).
- Live Docker verification (`2026-12-20`, disposable `pgvector/pgvector:pg16`,
  `redis:7`, rebuilt `backend/` API image, and local stub HTTP embeddings
  server on `audit-p3-net`; cleaned up afterward):
  - Slow embedding upload (`34s` stub delay) -> HTTP `502 AI_PROVIDER_ERROR` in
    `30.03s` with `timeout_stub_calls: 1` (zero retries) and `0` rows written
    for `slow.txt`.
  - 150-page PDF upload -> HTTP `201` in `1.09s` while `6/6` concurrent
    `GET /api/v1/health` polls returned `200` (max latency `435.6ms`, interleaved
    across 3 embedding batches in structured JSON logs).

Remaining work:

- None for `AUDIT-029` scope.

Blockers:

- None for `AUDIT-029` verification (host Windows Application Control still
  blocks `psycopg_binary` `pq` DLL for 8 local non-Docker tests).

Next action:

- Continue with the next user-approved Audit Phase 3 item (`AUDIT-008` or
  `AUDIT-012`) or schedule live-stack verification once Audit Phase 3–5 code
  fixes are complete.

### AUDIT-037 — Lazy embedding provider, bounded reads, and CLI unit tests for `app.kb`

Status: Implemented and unit-verified; live-stack check N/A (CLI mocked/unit suite).

Phase: Pre-Phase 7 remediation for Audit Phase 3 (Knowledge Base, Embeddings & CLI)

Last updated: 2026-12-20 (IST)

Completed work:

- Extracted shared `LazyEmbeddingProvider` into
  `backend/app/integrations/embedding_provider.py` (accepting
  `provider_factory`, offloading `qwen3_local` init via `asyncio.to_thread()`,
  and clearing the cached instance on `aclose()`).
- Reused `LazyEmbeddingProvider` in both `backend/app/api/v1/knowledge.py` and
  `backend/app/kb.py` so `list`, `delete`, invalid/no-op `ingest`, empty
  `reindex`, and zero-chunk `query` never construct an embedding provider.
- Added `_read_bounded_file()` in `backend/app/kb.py` checking `is_file()` and
  reading at most `kb_max_document_bytes + 1` bytes, and moved
  `parse_metadata_json()` and `_read_bounded_file()` ahead of
  `LazyEmbeddingProvider` construction.
- Removed unused `DEFAULT_OPENAI_EMBEDDING_MODEL` re-export from
  `backend/app/api/v1/knowledge.py` and updated
  `backend/tests/integration/test_knowledge_api.py` to import it from
  `app.integrations.embedding_provider`.
- Added `backend/tests/unit/test_kb.py` covering all five CLI subcommands,
  lazy provider initialization, bounded `max_bytes + 1` reads, metadata/path
  validation, exit codes, engine disposal, and stderr secret redaction.

Files changed:

- `backend/app/integrations/embedding_provider.py`
- `backend/app/api/v1/knowledge.py`
- `backend/app/kb.py`
- `backend/tests/integration/test_knowledge_api.py`
- `backend/tests/unit/test_embedding_provider.py`
- `backend/tests/unit/test_kb.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification results:

- `ruff check app tests` -> `All checks passed!`
- `ruff format --check` passed on `app/integrations/embedding_provider.py`,
  `app/api/v1/knowledge.py`, `app/kb.py`,
  `tests/integration/test_knowledge_api.py`, and `tests/unit/test_kb.py`.
- `mypy --config-file pyproject.toml app` ->
  `Success: no issues found in 57 source files`
- Focused `pytest tests/unit/test_embedding_provider.py tests/unit/test_knowledge_service.py tests/integration/test_knowledge_api.py tests/unit/test_kb.py -p no:cacheprovider -q` ->
  `51 passed in 4.81s`
- Full `pytest -p no:cacheprovider -rs -q` ->
  `8 failed, 352 passed, 3 skipped in 50.68s` (same 8 host `psycopg_binary`
  Windows Application Control failures and 3 expected skips noted under
  `AUDIT-029`).

Remaining work:

- None for `AUDIT-037` unit scope; live-stack check is N/A (CLI mocked/unit
  suite).

Blockers:

- None for `AUDIT-037` unit scope (same host `psycopg_binary` DLL block affects
  the 8 unrelated full-suite tests noted under `AUDIT-029`).

Next action:

- Continue with the next user-approved Audit Phase 3 item (`AUDIT-008` or
  `AUDIT-012`) when authorized.

### AUDIT-030 — Normalize embedding_model in Settings/adapters and Windows backslash filenames

Status: Implemented and unit-verified; live-stack check N/A (config and chunker validation).

Phase: Pre-Phase 7 remediation for Audit Phase 3 (Knowledge Base, Embeddings & CLI)

Last updated: 2026-12-20 (IST)

Completed work:

- Added `"embedding_model"` to `Settings.validate_and_strip_text_fields` in
  `backend/app/core/config.py` so outer whitespace is trimmed and
  whitespace-only or line-break values raise `ValidationError` consistently
  with the other optional model fields.
- Added `_resolve_embedding_model()` in
  `backend/app/integrations/embedding_provider.py` and used it in
  `OpenAIEmbeddingProvider`, `GeminiEmbeddingProvider`,
  `OpenAICompatibleEmbeddingProvider`, and `Qwen3LocalEmbeddingProvider` so
  direct callers passing `None`, `""`, or whitespace-only model strings fall
  back cleanly to the provider default model.
- Updated `detect_source_format()` in `backend/app/services/knowledge_chunking.py`
  to normalize `\` to `/`, reject trailing path separators, and extract the
  basename via `PurePosixPath` consistently across Linux and Windows.
- Added unit tests in `backend/tests/unit/test_config.py`,
  `backend/tests/unit/test_embedding_provider.py`, and
  `backend/tests/unit/test_knowledge_chunking.py`.

Files changed:

- `backend/app/core/config.py`
- `backend/app/integrations/embedding_provider.py`
- `backend/app/services/knowledge_chunking.py`
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_embedding_provider.py`
- `backend/tests/unit/test_knowledge_chunking.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed (`All checks passed!`).
- `backend` `ruff format --check` passed on `app/core/config.py`,
  `app/integrations/embedding_provider.py`, `app/services/knowledge_chunking.py`,
  `tests/unit/test_config.py`, and `tests/unit/test_knowledge_chunking.py`
  (flagging only 3 pre-existing wrapped lines in `tests/unit/test_embedding_provider.py`).
- `backend` `mypy --config-file pyproject.toml app` passed (`Success: no issues found in 57 source files`).
- `backend` focused `pytest tests/unit/test_config.py tests/unit/test_embedding_provider.py tests/unit/test_knowledge_chunking.py tests/integration/test_knowledge_api.py -p no:cacheprovider -q`
  passed `93` tests (`93 passed in 14.77s`).
- `backend` full `pytest -p no:cacheprovider -rs -q` observed `335 passed`,
  `3 skipped` (`tests/integration/test_local_compose.py:17: Docker Compose is unavailable` x2;
  `tests/unit/test_chat_service.py:385: requires PostgreSQL` x1), and `8 failed`
  (7 cases in `tests/integration/test_main.py` and 1 case in
  `tests/unit/test_database.py`, all failing in SQLAlchemy engine creation
  due to Windows Application Control blocking the `psycopg_binary` `pq` DLL).

Remaining work: None.

Blockers:

- Host Windows Application Control policy currently blocks loading
  `psycopg_binary` (`pq` DLL) outside Linux/Compose.

Next action: Continue authorized Audit Phase 3 items (`AUDIT-008`, `AUDIT-012`, `AUDIT-029`, `AUDIT-037`).

### AUDIT-039 — Strip UTF-8 BOM from KB text, Markdown, and JSON uploads

Status: Implemented and unit-verified; live-stack check N/A (unit chunking validation).

Phase: Pre-Phase 7 remediation for Audit Phase 3 (Knowledge Base, Embeddings & CLI)

Last updated: 2026-12-20 (IST)

Completed work:

- Updated `parse_and_chunk_bytes()` in
  `backend/app/services/knowledge_chunking.py` to decode UTF-8 text uploads with
  `"utf-8-sig"`, stripping a leading BOM (`\ufeff`) before JSON parsing,
  first-line Markdown heading matching, `.txt` storage, and SHA-256 hashing.
- Added unit tests covering BOM-prefixed `.json`, `.md`, `.txt`, and BOM-only
  payloads in `backend/tests/unit/test_knowledge_chunking.py`.

Files changed:

- `backend/app/services/knowledge_chunking.py`
- `backend/tests/unit/test_knowledge_chunking.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed (`All checks passed!`).
- `backend` `ruff format --check app/services/knowledge_chunking.py tests/unit/test_knowledge_chunking.py`
  passed as part of the 6-file check (`5 files already formatted`, only 3
  pre-existing lines flagged in `tests/unit/test_embedding_provider.py`).
- `backend` `mypy --config-file pyproject.toml app` passed (`Success: no issues found in 57 source files`).
- `backend` focused `pytest` (`test_config.py`, `test_embedding_provider.py`,
  `test_knowledge_chunking.py`, `test_knowledge_api.py`) passed `93` tests
  (`93 passed in 14.77s`).
- `backend` full `pytest -p no:cacheprovider -rs -q` observed `335 passed`,
  `3 skipped`, and `8 failed` (`psycopg_binary` blocked by Windows Application
  Control on this host).

Remaining work: None.

Blockers:

- Host Windows Application Control policy currently blocks loading
  `psycopg_binary` (`pq` DLL) outside Linux/Compose.

Next action: Continue authorized Audit Phase 3 items (`AUDIT-008`, `AUDIT-012`, `AUDIT-029`, `AUDIT-037`).

### AUDIT-035 — Normalize demo host settings, route/origin matching, dependencies, and Docker image

Status: Implemented, unit/build-verified, and Compose-live-verified.

Phase: Pre-Phase 7 remediation for Audit Phase 2 (SDK Client & Demo Host)

Last updated: 2026-12-21 (IST)

Completed work:

- Added `firstNonEmptySetting()` and `resolveSessionConfig()` in
  `demo/vite.config.mjs` and `nonEmptyTrimmed()` in `demo/server/session.mjs`
  to trim configured values, coerce blank overrides (`DEMO_BOT_ID=""`,
  `DEMO_API_ENDPOINT=""`, `" " * 32`, newline-terminated secrets) safely, and
  validate `DEMO_BOT_ID` against UUID format.
- Updated `demo/server/session.mjs` pathname matching via `URL.pathname`
  (`/demo/session` including query strings, rejecting protocol-relative paths)
  and extended loopback `hosts` / `origin` checks for `localhost`, `127.0.0.1`,
  `[::1]`, `http:`, and `https:`.
- Removed unused `@vitejs/plugin-basic-ssl` from `demo/package.json` and
  `demo/package-lock.json`, moved runtime `vite` into `dependencies` (keeping
  `typescript` in `devDependencies`), and updated `demo/Dockerfile` to run
  `npm --prefix demo prune --omit=dev` and remove the build-only
  `/workspace/demo/node_modules/@chatbot-platform/sdk` symlink before copying
  `node_modules` into the final image stage.
- Added Node tests in `demo/tests/session.test.mjs` and packaging/lockfile
  regression checks in `backend/tests/integration/test_local_compose.py`.
- Updated both `demo/Dockerfile` stages to `node:26.15.1-bookworm-slim`, the
  latest Node.js LTS release as of 2026-12-21, within the locked package
  engine requirements. The explicit version keeps the builder and runtime aligned.

Files changed:

- `demo/vite.config.mjs`
- `demo/server/session.mjs`
- `demo/package.json`
- `demo/package-lock.json`
- `demo/Dockerfile`
- `demo/tests/session.test.mjs`
- `backend/tests/integration/test_local_compose.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `demo` `node --test tests/session.test.mjs` (using Node `v24.11.1`) passed
  all `7` tests (`7 passed, 0 failed`).
- `demo` `tsc --noEmit` and `vite build` (`vite v6.4.6`) passed cleanly.
- `backend` `pytest tests/integration/test_local_compose.py -p no:cacheprovider -rs -q`
  with Docker Engine `29.9.3` running passed all `3` tests (`3 passed in 0.88s`,
  0 skipped).
- `docker compose up -d --build --wait demo` built `sdk-api` and `sdk-demo` cleanly
  (running `npm --prefix demo ci`, `tsup`, `tsc --noEmit`, `vite build`,
  `npm --prefix demo prune --omit=dev`, and symlink removal) with all `4`
  services (`postgres`, `redis`, `api`, `demo`) healthy.
- Container filesystem check inside `sdk-demo-1` verified runtime `vite` present
  (`true`) and `typescript`, `@vitejs/plugin-basic-ssl`, and the
  `@chatbot-platform/sdk` workspace symlink absent (`false`).
- Live HTTP checks passed `GET /api/v1/health` (`200`), `GET http://127.0.0.1:5173/`
  (`200`), `POST http://127.0.0.1:5173/demo/session?v=1` (`200`, `Cache-Control: no-store`,
  default bot fallback), origin mismatch (`403`), and clean `DELETE /api/v1/auth/session` (`204`).
- Headless Chrome verification (`playwright` Chrome) passed against both
  `http://localhost:5173` and `http://127.0.0.1:5173` (`POST /demo/session` `200`,
  editable composer, `End chat` -> `DELETE /api/v1/auth/session` `204` / `"Chat ended."`,
  zero `pageerror`s, no AI-provider calls made).
- The Node 26.15.1 demo image built successfully from the locked SDK and demo
  dependencies. SDK type checking, all 103 Vitest tests, package exports and
  consumer type checking, and all seven demo session tests passed in the
  build-stage container. Both SDK and demo builds passed, the runtime reported
  `v26.15.1`, and its isolated Vite preview returned HTTP 200. The Python
  Docker packaging regression check also passed.

Remaining work: None.

Blockers: None for Docker Compose verification (`npm` CLI remains absent on host `nvm`).

Next action: Proceed with authorized Audit Phase 3 items (`AUDIT-008`, `AUDIT-012`, `AUDIT-029`, `AUDIT-030`, `AUDIT-037`, `AUDIT-039`).

### AUDIT-036 — Validate Chatbot and ApiClient constructor options and anonymous scope

Status: Implemented and automated-verified; Phase 7 browser E2E live check pending.

Phase: Pre-Phase 7 remediation for Audit Phase 2 (SDK Client & Demo Host)

Last updated: 2026-12-18 (IST)

Completed work:

- Updated `Chatbot` in `sdk/src/client.ts` to trim and validate `endpoint`,
  `bot_id`, `token`, and `conversation_id` upfront, throwing typed
  `ChatbotError("INVALID_REQUEST")` on blank `conversation_id` or when
  `conversation_id` is supplied on an anonymous session, trimming padded IDs
  before token-scope comparison, and trimming `token_provider` responses.
- Updated `ApiClient` in `sdk/src/transport.ts` to trim and reject blank
  `endpoint`, `bot_id`, and `token` upfront with `INVALID_REQUEST`, and to trim
  replacement tokens in `obtainReplacementToken()`.
- Added Vitest tests in `sdk/tests/client.test.ts` and
  `sdk/tests/transport.test.ts`.

Files changed:

- `sdk/src/client.ts`
- `sdk/src/transport.ts`
- `sdk/tests/client.test.ts`
- `sdk/tests/transport.test.ts`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `sdk` `tsc --noEmit` (Node `v24.11.1`) passed with no errors.
- `sdk` `vitest run` passed `4` files / `103` tests.
- `sdk` `tsup` build and package verification (`tests/package/exports.mjs` +
  `tsc --noEmit --strict --module nodenext --target es2022 tests/package/consumer.mts tests/package/consumer.cts`) passed.
- `sdk` Playwright Chrome widget tests (`PLAYWRIGHT_CHANNEL=chrome`) passed
  all `29` tests (`29 passed in 31.0s`).

Remaining work:

- Verify widget/client session flows against live Docker services during Phase 7.

Blockers: None for SDK unit/widget/build checks (`npm` wrapper absent from host
`PATH`, executed directly via Node `v24.11.1` against installed binaries).

Next action: Run live Docker demo check or proceed with authorized Audit Phase 3 items.

### AUDIT-016 — Align OpenAPI 422 validation schemas with ErrorResponse and document API error contract

Status: Implemented, automated-verified, and live-API-verified (`sdk-api-1`); CI collection fix verified locally.

Phase: Pre-Phase 7 remediation for Audit Phase 1 (Security, Config & API Contracts)

Last updated: 2026-12-20 (IST)

Completed work:

- Added `configure_openapi_error_responses()`, `_replace_validation_error_refs()`,
  and `_contains_schema_ref()` in `backend/app/core/errors.py`, wired from
  `register_exception_handlers()`, so generated OpenAPI schemas advertise
  `#/components/schemas/ErrorResponse` (with `ErrorDetail`) for all `422`
  validation responses and omit unused `HTTPValidationError` /
  `ValidationError` component schemas.
- Added regression checks in `backend/tests/integration/test_errors.py`
  verifying OpenAPI `422` alignment (`create_app` and `/openapi.json`),
  `ErrorResponse` / `X-Request-ID` / control-header parity across runtime
  validation, auth (`UNAUTHORIZED`, `TOKEN_EXPIRED`, `SESSION_INACTIVE`),
  conflict (`MESSAGE_IN_PROGRESS`), and `AI_PROVIDER_ERROR` failures, and exact
  synchronization across all 13 `ChatbotErrorCode` declarations in
  `backend/app/schemas/common.py`, `sdk/src/types.ts`, and
  `sdk/src/transport.ts`.
- Documented the normalized `ErrorResponse` envelope, OpenAPI alignment,
  `X-Request-ID` correlation, preserved headers, HTTP status mappings, and all
  13 backend/SDK `ChatbotErrorCode` definitions in
  `docs/guides/api-error-contract.md`, linked from `README.md` and
  `project-structure.md`.
- Moved the application import fixture into `backend/tests/conftest.py`,
  isolated it from deployment configuration, and reused it in the OpenAPI,
  application wiring, and embedding shutdown-hook tests.

Files changed:

- `backend/app/core/errors.py`
- `backend/tests/conftest.py`
- `backend/tests/integration/test_errors.py`
- `backend/tests/integration/test_main.py`
- `backend/tests/unit/test_embedding_provider.py`
- `docs/guides/api-error-contract.md`
- `README.md`
- `project-structure.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed (`All checks passed!`).
- `backend` `ruff format --check` passed on `app/api/dependencies.py`,
  `app/core/errors.py`, `tests/unit/test_auth_dependencies.py`, and
  `tests/integration/test_errors.py` (`4 files already formatted`).
- `backend` `mypy --config-file pyproject.toml app` passed (`Success: no issues found in 57 source files`).
- `backend` focused `pytest tests/unit/test_auth_dependencies.py tests/integration/test_errors.py -p no:cacheprovider -q`
  passed `22` tests (`22 passed in 3.87s`).
- `backend` full `pytest -p no:cacheprovider -rs -q` observed `323 passed`,
  `3 skipped` (`tests/integration/test_local_compose.py:17: Docker Compose is unavailable` x2;
  `tests/unit/test_chat_service.py:385: requires PostgreSQL` x1), and `8 failed`
  (7 cases in `tests/integration/test_main.py` and 1 case in
  `tests/unit/test_database.py`, all failing in SQLAlchemy engine creation
  due to Windows Application Control blocking the `psycopg_binary` `pq` DLL).
- `sdk` `npm run typecheck` / `npm test` did not run in the sandbox (`npm` not
  in sandbox `PATH`; `sdk/` files were unmodified, and Python regression test
  `test_backend_and_sdk_error_codes_stay_aligned` checked exact parity
  against `sdk/src/types.ts` and `sdk/src/transport.ts`).
- Live Docker FastAPI verification (`sdk-api-1` at `http://127.0.0.1:8000`)
  passed: `GET /openapi.json` contained `ErrorResponse` and omitted
  `HTTPValidationError`/`ValidationError`, all `422` responses referenced
  `#/components/schemas/ErrorResponse`, invalid `POST /api/v1/auth/login`
  returned `422 INVALID_REQUEST` echoing `X-Request-ID: live-422-check` without
  echoing invalid email input, and unauthenticated message `POST` returned
  `401 UNAUTHORIZED` with `WWW-Authenticate: Bearer` and `X-Request-ID`
  (additionally verified `413 INVALID_REQUEST` with CORS header and `422`
  `CreateConversationRequest.metadata` depth check on live `sdk-api-1`).
- Hosted [CI #180](https://github.com/Nikul0602/chatbot_sdk/actions/runs/50660422470)
  on `ca2b724` failed during collection because `test_errors.py` imported
  `app.main` before the six required deployment settings were available. The
  shared application fixture now supplies fake settings before importing
  `app.main` and is also used by the application wiring and embedding tests.
- With deployment settings and dotenv loading disabled, the original collection
  error was reproduced before the fix. After the fix, all 7 error-contract
  tests and 15 embedding-provider tests passed independently.
- A clean, disposable Linux container using the constrained backend dependencies
  passed the complete pytest suite (`375 passed`, `3 skipped`), Ruff, and mypy
  (`57 source files`). The skips were the PostgreSQL-only test and two checks
  requiring Docker Compose in the test environment.

Remaining work:

- Observe the next hosted CI run for the collection fix.

Blockers:

- Host Windows Application Control policy currently blocks loading
  `psycopg_binary` (`pq` DLL) outside Linux/Compose.

Next action: Confirm the collection fix in the next hosted CI run.

### AUDIT-040 — Remove unused get_installation_credential dependency

Status: Implemented and unit-verified; live-stack check N/A (dead-code cleanup).

Phase: Pre-Phase 7 remediation for Audit Phase 1 (Security, Config & API Contracts)

Last updated: 2026-12-18 (IST)

Completed work:

- Removed the unused `get_installation_credential` dependency from
  `backend/app/api/dependencies.py` (all installation-key session-token callers
  use `get_session_token_caller` via `_matches_configured_installation_key`).
- Removed the two isolated `get_installation_credential` tests from
  `backend/tests/unit/test_auth_dependencies.py` and extended
  `test_session_token_caller_accepts_installation_key_or_platform_jwt` to
  verify `installation_api_key_previous` rotation, rejected non-ASCII keys
  (`wrong-é-key`), and absence of `get_installation_credential`.

Files changed:

- `backend/app/api/dependencies.py`
- `backend/tests/unit/test_auth_dependencies.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed (`All checks passed!`).
- `backend` `ruff format --check` passed (`4 files already formatted`).
- `backend` `mypy --config-file pyproject.toml app` passed (`Success: no issues found in 57 source files`).
- `backend` focused `pytest tests/unit/test_auth_dependencies.py tests/integration/test_errors.py -p no:cacheprovider -q`
  passed `22` tests (`22 passed in 3.87s`).
- `backend` full `pytest -p no:cacheprovider -rs -q` observed `323 passed`,
  `3 skipped`, and `8 failed` (`psycopg_binary` blocked by Windows Application
  Control on this host).

Remaining work: None.

Blockers:

- Host Windows Application Control policy currently blocks loading
  `psycopg_binary` (`pq` DLL) outside Linux/Compose.

Next action: Continue authorized pre-Phase 7 audit remediations (`AUDIT-036` / `AUDIT-035` in Audit Phase 2).

### AUDIT-038 — Reject whitespace-only secrets, required strings, and empty `allowed_origins` in Settings

Status: Implemented and unit-verified; live-stack check N/A (`Settings` validation).

Phase: Pre-Phase 7 remediation for Audit Phase 1 (`Settings` security & config boundaries)

Last updated: 2026-12-18 (IST)

Completed work:

- Updated `Settings.validate_explicit_cors_origins` in
  `backend/app/core/config.py` to reject an empty `allowed_origins` list (`[]`).
- Added shared validation `_reject_blank_edge_whitespace_or_newlines` and
  `Settings.validate_secret_values` / `Settings.validate_connection_urls` to
  reject whitespace-only values, leading/trailing whitespace, and `\r`/`\n`
  line breaks across `SecretStr` secrets/API keys (`jwt_secret`,
  `session_token_secret`, `installation_api_key`,
  `installation_api_key_previous`, `operator_bootstrap_password`,
  `openai_api_key`, `gemini_api_key`, `anthropic_api_key`,
  `openrouter_api_key`, `embedding_api_key`) and connection URLs (`database_url`,
  `redis_url`, `embedding_base_url`) while allowing edge-clean passphrases
  with internal spaces.
- Added `Settings.validate_and_strip_text_fields` to reject whitespace-only
  values and trim outer whitespace across `default_bot_name`,
  `default_bot_model`, `default_bot_system_prompt`, `openai_model`,
  `gemini_model`, `anthropic_model`, and `openrouter_model`, rejecting line
  breaks everywhere except internal newlines inside `default_bot_system_prompt`
  (`embedding_model` remains scoped to `AUDIT-030`).
- Enabled `hide_input_in_errors=True` in `Settings.model_config` so Pydantic
  `ValidationError` messages never echo rejected secrets or database URLs.
- Added unit tests in `backend/tests/unit/test_config.py`.

Files changed:

- `backend/app/core/config.py`
- `backend/tests/unit/test_config.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed (`All checks passed!`).
- `backend` `ruff format --check app/core/config.py tests/unit/test_config.py`
  passed (`2 files already formatted`).
- `backend` `mypy --config-file pyproject.toml app` passed (`Success: no issues found in 57 source files`).
- `backend` focused `pytest tests/unit/test_config.py -p no:cacheprovider -q`
  passed `60` tests (`60 passed in 0.58s`).
- `backend` full `pytest -p no:cacheprovider -rs -q` observed `322 passed`,
  `3 skipped` (`tests/integration/test_local_compose.py:17: Docker Compose is unavailable` x2;
  `tests/unit/test_chat_service.py:385: requires PostgreSQL` x1), and `8 failed`
  (7 cases in `tests/integration/test_main.py` and 1 case in
  `tests/unit/test_database.py`, all failing to import `psycopg_binary` `pq` DLL
  on this Windows host due to an Application Control policy block).

Remaining work:

- None for `AUDIT-038` settings validation (`embedding_model` whitespace
  handling remains tracked separately in `AUDIT-030`; Phase 7.5 security review
  covers runtime CORS/config behavior).

Blockers:

- Host Windows Application Control policy currently blocks loading `psycopg_binary`
  (`pq` DLL) for SQLAlchemy PostgreSQL engine creation outside Linux/Compose.

Next action: Continue authorized pre-Phase 7 audit remediations (`AUDIT-040` / `AUDIT-016` / remaining Audit Phase 1+ items).

### AUDIT-019 — Reject wildcard and non-explicit CORS origins in Settings

Status: Implemented and automated-verified; live-stack check N/A (`Settings` validation).

Phase: Pre-Phase 7 remediation for Phase 7.5 security review

Last updated: 2026-12-18 (IST)

Completed work:

- Added `Settings.validate_explicit_cors_origins`
  (`@field_validator("allowed_origins")`) in `backend/app/core/config.py` using
  `urllib.parse.urlsplit` to trim entries and reject blank values, `*` wildcards
  (including subdomain/port wildcards), non-`http(s)` schemes, missing host/netloc,
  embedded userinfo, paths, queries, and fragments.
- Empty `allowed_origins` (`[]`) and general whitespace-only settings fields remain
  intentionally scoped to `AUDIT-038`. Added unit tests in
  `backend/tests/unit/test_config.py`.

Files changed:

- `backend/app/core/config.py`
- `backend/tests/unit/test_config.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed; `ruff format --check` passed on all 7
  modified Python files; `mypy app` passed (`no issues found in 57 source files`);
  focused `pytest` (`test_config.py`, `test_main.py`, `test_conversations_api.py`,
  `test_knowledge_api.py`, `test_auth_api.py`) passed (`68 passed in 5.29s`); full
  `backend` `pytest -p no:cacheprovider -rs -q` passed `291` tests with `1` skip
  (`tests/unit/test_chat_service.py:385: requires PostgreSQL`).

Remaining work:

- None for `AUDIT-019` settings validation; Phase 7.5 security sign-off still checks
  runtime CORS headers alongside `AUDIT-038`.

Blockers: None.

Next action: Continue authorized pre-Phase 7 audit remediations (`AUDIT-038` / remaining Audit Phase 1 items).

### AUDIT-017 — Generalize non-upload 64 KiB body limit and bound conversation metadata

Status: Implemented and automated-verified; live-stack Docker FastAPI verification pending.

Phase: Pre-Phase 7 remediation for Phase 7.5 security review

Last updated: 2026-12-18 (IST)

Completed work:

- Generalized `ChatRequestBodySizeLimitMiddleware` into
  `RequestBodySizeLimitMiddleware` (`DEFAULT_REQUEST_BODY_LIMIT_BYTES = 64 * 1024`,
  preserving backward-compatible aliases) in `backend/app/core/middleware.py` and
  wired it into `create_app()` (`backend/app/main.py`).
- Enforces the `65_536`-byte ceiling across JSON and non-upload HTTP routes
  (including `/api/v1/auth/login`, `/api/v1/auth/session_token`,
  `POST /api/v1/conversations`, `POST /api/v1/conversations/{id}/messages`, and
  `POST /api/v1/bots/{id}/knowledge/reindex`), returning normalized
  `413 INVALID_REQUEST` via `_error_response()` with `X-Request-ID` and CORS headers
  on oversized `Content-Length` and `HTTPException(413)` on streamed/chunked
  overflow, while exempting multipart KB uploads
  (`POST /api/v1/bots/{bot_id}/knowledge/documents` and
  `PUT /api/v1/bots/{bot_id}/knowledge/documents/{document_id}`) so pre-parse
  operator auth and `_read_bounded_upload` remain intact.
- Added iterative depth (`MAX_CONVERSATION_METADATA_DEPTH = 5`), compact UTF-8 size
  (`MAX_CONVERSATION_METADATA_BYTES = 4_096`), string-key, and `allow_nan=False`
  checks in `CreateConversationRequest.metadata`
  (`backend/app/schemas/conversation.py`), plus integration tests in
  `backend/tests/integration/test_main.py` and
  `backend/tests/integration/test_conversations_api.py`.

Files changed:

- `backend/app/core/middleware.py`
- `backend/app/main.py`
- `backend/app/schemas/conversation.py`
- `backend/tests/integration/test_main.py`
- `backend/tests/integration/test_conversations_api.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `backend` `ruff check app tests` passed; `ruff format --check` passed on all 7
  modified Python files; `mypy app` passed (`no issues found in 57 source files`);
  focused `pytest` (`test_config.py`, `test_main.py`, `test_conversations_api.py`,
  `test_knowledge_api.py`, `test_auth_api.py`) passed (`68 passed in 5.29s`); full
  `backend` `pytest -p no:cacheprovider -rs -q` passed `291` tests with `1` skip
  (`tests/unit/test_chat_service.py:385: requires PostgreSQL`).
- Live Docker FastAPI verification not run in this isolated audit-fix turn.

Remaining work:

- Re-verify 64 KiB JSON body limits, metadata bounds, and multipart KB upload
  precedence against the live Docker stack in Phase 7 acceptance
  (`PRE_PHASE_7_AND_8_AUDITS.md` Section 2).

Blockers: None for implementation or automated verification.

Next action: Continue remaining authorized pre-Phase 7 audit remediations.

### AUDIT-033 — Scope concurrent ApiClient token updates and remove write-only conversationId

Status: Implemented and automated-verified; live-stack re-check pending.

Phase: Pre-Phase 7 SDK remediation

Last updated: 2026-12-17 (IST)

Completed work:

- Replaced the unscoped `tokenUpdate` slot in `ApiClient` with a scoped task
  (`kind`, `targetConversationId`, `promise`), returned resolved token strings
  directly to `authorizedRequest()` and `renewAuthenticatedSession()`, serialized
  incompatible concurrent updates and scope-mismatched retries cleanly via
  `tokenScopeMatches()`, and removed the unused write-only `this.conversationId`
  field.
- Added mocked Vitest concurrency tests covering expired mixed-scope parallel
  requests, distinct-conversation concurrency, overlapping
  `renewAuthenticatedSession` vs unbound refresh, concurrent `401 TOKEN_EXPIRED`
  retries, and removal of stored `conversationId`.

Files changed:

- `sdk/src/transport.ts`
- `sdk/tests/transport.test.ts`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `sdk` `npm.cmd run typecheck` passed; `npm.cmd test` passed (`4` files, `95` tests
  including `27` in `transport.test.ts`); `npm.cmd run build` (`tsup`) passed;
  `npm.cmd run test:package` (`exports.mjs` and `nodenext` consumer checks) passed.
- Live-stack acceptance was not run.

Remaining work:

- Re-verify concurrent SDK flows once the consolidated live test runner is updated
  under `AUDIT-032`.

Blockers: None for implementation or automated SDK verification.

Next action: Continue remaining authorized pre-Phase 7 audit fixes.

### AUDIT-027 — Wire runtime JSON logging and credential redaction

Status: Implemented, automated-verified, and live-verified against disposable Docker stack (`2026-12-20`).

Phase: Pre-Phase 7 runtime logging remediation

Last updated: 2026-12-20 (IST)

Completed work:

- Added `redact_sensitive_text()`, optional `stream` support, Uvicorn logger
  propagation/clearing (`uvicorn`, `uvicorn.error`, `uvicorn.access`, including
  clearing `disabled` flags), and pytest-safe `configure_runtime_logging()` in
  `logging.py`.
- Wired runtime logging into `create_app()` and FastAPI `"startup"` (`main.py`),
  `run_server()` (`__main__.py`), and `main()` (`kb.py`, logging to `stderr` +
  redacting CLI errors), and updated Alembic `env.py`
  `fileConfig(..., disable_existing_loggers=False)`.

Files changed:

- `backend/app/core/logging.py`
- `backend/app/main.py`
- `backend/app/__main__.py`
- `backend/app/kb.py`
- `backend/app/migrations/env.py`
- `backend/tests/unit/test_logging.py`
- `backend/tests/integration/test_main.py`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `ruff check app tests` and `ruff format --check` on all 7 modified Python files
  passed; `mypy --no-incremental --config-file pyproject.toml app` passed with 0
  issues across 57 source files; focused pytest (`test_logging.py`, `test_main.py`,
  `test_errors.py`) passed (`33 passed in 28.33s`); full Windows pytest ran
  `268 passed, 3 skipped, 1 failed` (the 1 failure is the known Windows Application
  Control block on `psycopg_binary` DLL in `test_database.py`).
- Live Docker verification (`2026-12-20`, disposable `pgvector/pgvector:pg16`,
  `redis:7`, and rebuilt `backend/` API image on `audit-p4-net`):
  - All Uvicorn and application log lines emitted structured JSON with
    `request_id` correlation and zero tracebacks or leaked secrets.
  - `app.kb list` succeeded with `[]` JSON stdout and redacted
    `SuperSecretPass123` from stderr on a forced connection failure (`exit 1`)
    -> `PASS`.

Remaining work:

- None for `AUDIT-027` scope.

Blockers: Native Windows Psycopg DLL loading remains blocked by Windows
Application Control.

Next action: Continue remaining authorized pre-Phase 7 audit fixes.

### AUDIT-DOC-SYNC-002 — Update audit reports with Phase 1–4 verification findings

Status: Complete for documentation.

Phase: Audit documentation for Phases 1–4 and the Phase 7 and 8 checks

Last updated: 2026-12-17 (IST)

Completed work:

- Reconciled `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md` and
  `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md` against
  `docs/reports/PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md`.
- Added `AUDIT-041` (persistent local PostgreSQL volume collation-version mismatch
  `2.41` vs `2.36`) and `AUDIT-042` (real AI-provider connectivity and
  generated-answer quality untested), added Dec 9 Windows elevated `pytest`
  temp-directory permission and SDK runner assertion notes to historical
  verification context, restored interleaved sections from commit `7d6c66f`, and
  updated relative file paths inside the `docs/reports/audit/` folder and the
  `STATUS.md` `AUDIT-032` reference.

Files changed:

- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/agent-context/STATUS.md`

Verification:

- Python markdown-link, heading-anchor, line-anchor-bounds, and unique
  `AUDIT-001`–`AUDIT-042` ID validation across both audit files and `STATUS.md`,
  plus `git diff --check`. No code or test suites were run for this documentation
  update.

Remaining work:

- Track `AUDIT-041` under Pre-Phase 7 local DB maintenance and `AUDIT-042` under
  Pre-Phase 8 live verification; external references to the moved
  `IMPLEMENTATION_AUDIT_2026-12-08.md` in non-audit documents
  (`MASTER_IMPLEMENTATION_PLAN.md`, `README.md`, `PROJECT.md`,
  `phase-3.3-knowledge-base-design.md`, and historical reports) remain at their
  prior paths until a broader docs link pass is authorized.

Blockers: None for audit documentation.

Next action: Proceed only when the next audit remediation, Phase 7, or doc
link-update task is authorized.

### DOC-SYNC-001 — Align project documentation with Phase 6.3

Status: Complete for documentation.

Phase: Documentation through Phase 6.3

Last updated: 2026-12-18 (IST)

Completed work:

- Aligned the project overview, phase checklists, API and SDK examples, setup guides
  and verification instructions with `9184211`. Distinguished historical results
  from current checks.
- Clarified streaming scope in `AUDIT-022` and recorded the live runner mismatch in
  `AUDIT-032`.
- On 2026-12-18, added separate entries for the Phase 6.1 exports and 6.2 build,
  moved the existing 6.3 demo entry after them and linked all three from the
  verification summary and `AUDIT-024`. The Phase 6 file lists use one path per
  bullet, as in Phase 4.3.
- The linked `PRE-DEMO-001` entry covers the earlier hardening work. Paths reflect
  the original commits. The
  [implementation audit](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md) moved
  into `docs/reports/audit/` in `0b10660`.
- The 2026-12-18 Phase 6 update touched only `docs/agent-context/STATUS.md`
  and `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `README.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`
- `docs/guides/local-development-commands.md`
- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/guides/phase-2.11-operator-setup.md`
- `docs/guides/phase-2.12-rate-limiting.md`
- `docs/guides/phase-2.3-database-setup.md`
- `docs/guides/phase-3.3-knowledge-base-design.md`
- `docs/guides/phase-3.3-testing-guide.md`
- `docs/guides/postgresql-redis-docker-setup.md`
- `docs/guides/windows-uvicorn-redis-troubleshooting.md`
- `docs/planning/CHATBOT_SDK_IMPLEMENTATION_PLAN.md`
- `docs/planning/CHAT_IMPLEMENTATION_DISCUSSION_SUMMARY.md`
- `docs/planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/MVP_REMAINING_ISSUES_REPORT.md`
- `docs/reports/PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md`
- `docs/reports/README.md`
- `docs/reports/TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md`
- `project-structure.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`

Verification:

- On 2026-12-16, checked 249 local Markdown references across 34 tracked files.
  Parsed 36 PowerShell blocks. Type-checked all four README and plan examples
  against SDK source with bundler resolution and built declarations with NodeNext
  resolution.
- Checked npm scripts, lockfiles, test paths, JSON examples, migration definitions
  and audit IDs. Compose configuration confirmed services, health checks, loopback
  bindings and the API migration command across the default, API and demo profiles.
- `git diff --check` passed. No services, application tests or live acceptance flows
  were run for this documentation edit.
- On 2026-12-18, checked unique task IDs, phase order, required fields, local links
  in this record and `AUDIT-024`, and the original Phase 6 commits. Compared file
  names and change types with Git for all five commits in `7bcad15..9184211`.
- The package, demo and Docker commits touched 39 paths. Including pre-demo work,
  the lists match all 69 distinct tracked paths (20 added, 49 modified). These
  checks and `git diff --check` passed.
- Phase 6 retains the original implementation dates and test results.

Remaining work:

- None for documentation. The Phase 1–4 backend runner still asserts the old
  revision and table count.

Blockers: None for documentation. `AUDIT-032` blocks a current Phase 1–4 rerun.

Next action: When test changes are authorized, align the runner with Alembic
head and verify the expected tables on a fresh disposable database.

### LOCAL-REPLIES-001 — Temporary replies for the local demo bot

Status: Complete and enabled locally.

Phase: 6.3 Local demo replies

Last updated: 2026-12-15 (IST)

Completed work:

- Traced the demo's HTTP 502 to the model configuration and located the reply step
  after session, ownership and rate-limit checks.
- Added `DEMO_REPLIES` for the configured demo bot. Enabled it in the local root
  settings and disabled it for the opt-in live test runner.
- Added greeting, fallback, bot isolation and stored retry tests and documented the
  switch back to the configured provider.
- The local switch was set in the ignored root `.env`.

Files changed:

- `.env`
- `.env.example`
- `backend/.env.example`
- `backend/app/core/config.py`
- `backend/app/services/startup_service.py`
- `backend/app/services/chat_service.py`
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_chat_service.py`
- `backend/tests/live/phase_1_to_4.py`
- `README.md`
- `docs/agent-context/STATUS.md`

Verification:

- 122 tests passed across the integration and selected unit suites. The opt-in
  PostgreSQL concurrency test was skipped. Ruff passed. Windows blocked mypy DLLs,
  so the pinned Linux check ran in a disposable container and passed for 57 source
  files.
- All four services were healthy. Chrome sent five messages on each demo origin,
  verified the replies and ordered history, and ended both sessions without AI
  provider calls.

Remaining work:

- None for sample replies.

Blockers: None for the Docker demo.

Next action: When switching to real replies, configure the provider,
set `DEMO_REPLIES=false` and restart the API.

### LOCAL-DEMO-001 — Start the four local services together

Status: Complete for both local frontend addresses.

Phase: 6.3 Local demo services

Last updated: 2026-12-15 (IST)

Completed work:

- Added the demo profile, two-stage Node build, runtime secret and internal API
  route. The browser uses the loopback address. Switched port 5173 from host Vite to
  Docker and documented both startup paths. Added localhost and 127.0.0.1 as
  explicit demo origins.
- Kept the Host and Origin checks paired and bound host Vite to IPv4 loopback.
- The change to the ignored root `.env` was limited to demo origins.

Files changed:

- `docker-compose.yml`
- `demo/Dockerfile`
- `demo/Dockerfile.dockerignore`
- `demo/vite.config.mjs`
- `demo/server/session.mjs`
- `demo/tests/session.test.mjs`
- `backend/tests/integration/test_local_compose.py`
- `.env`
- `.env.example`
- `backend/.env.example`
- `README.md`
- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/agent-context/STATUS.md`

Verification:

- Ruff, 69 backend integration tests including both Compose checks and three Redis
  tests passed. Docker built the SDK and demo from lockfiles with Vite 6.4.6. The
  runtime secret was readable and absent from browser assets.
- Native config loading resolved Vite's temporary-file permission error. All four
  services reported healthy. Chrome verified the built page, session exchange,
  conversation creation, history, editable input, mobile layout and End chat. No AI
  calls were made.
- After the origin update, five Node tests and 15 API and Compose tests passed. The
  API preflight returned 200 on both origins and mismatched session requests
  returned 403.
- Chrome verified session creation, history, editable input, mobile layout and End
  chat on both URLs.

Remaining work:

- None for the two local demo addresses.

Blockers: None.

Next action: Use `docker compose up -d --build --wait demo` for local startup.

### LOCAL-API-001 — Run the demo backend in Docker Compose

Status: Complete for local development.

Phase: 6.3 Local demo backend

Last updated: 2026-12-15 (IST)

Completed work:

- Added an opt-in API service with a loopback port, health checks, startup
  migrations and a read-only settings mount. The non-root Linux image uses pinned
  runtime dependencies. Selected asyncio after the Redis health check failed with
  uvloop.
- Documented both startup paths and added a Compose configuration test.

Files changed:

- `backend/Dockerfile`
- `backend/.dockerignore`
- `docker-compose.yml`
- `backend/tests/integration/test_local_compose.py`
- `README.md`
- `docs/agent-context/STATUS.md`

Verification:

- Compose configuration, image build, pip check, Ruff, 68 integration tests, three
  Redis unit tests and three demo tests passed. Confirmed the configured operator
  and upgraded the local database from `20261203_03` to `20261211_04`.
- Compose reported three healthy services. The host health probe returned 200.
  Chrome verified startup and recovery via Try again with Vite 6.4.6, session
  issuance, conversation creation, history, editable input and End chat. No AI
  requests were sent.

Remaining work:

- None for the local API setup. Generated replies were outside this check.

Blockers: None for Compose. The Windows host driver remains blocked.

Next action: Use `docker compose up -d --build --wait api` for local startup.

### PRE-DEMO-001 — Harden auth, knowledge, history and the SDK before Phase 6.3

Status: Complete. All eight requested groups, follow-up fixes, and live Redis/PostgreSQL verification checks passed.

Phase: Hardening before Phase 6.3

Last updated: 2026-12-15 (IST)

Completed work:

- Added refresh limits and a fixed anonymous deadline (using consistent simulated
  timestamps during expired-session cleanup), login limits and threaded bcrypt, and
  forward progress for oversized FAQs.
- Authenticated and bounded knowledge uploads (including negative content-length
  rejection) before parsing.
- Deferred provider setup with whitespace model fallback, locked bot writes
  (including locked rename checks), rechecked quotas, and handled stale documents
  and filename conflicts.
- Removed the unused SDK identity option, preserved widget state across
  same-document moves while recreating cleanly across documents, guarded null
  `defaultView` on Escape, canceled pending fetches and `token_provider` calls on
  destroy, paged history, and bounded model input.
- Commit `349952c` contains the hardening changes. The verification follow-up in
  `1e6db46` updated only the status and audit reports.

Files changed:

- `docs/agent-context/STATUS.md`
- `README.md`
- `docs/agent-context/DECISIONS.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `.env.example`
- `backend/.env.example`
- `backend/app/api/v1/auth.py`
- `backend/app/api/v1/conversations.py`
- `backend/app/api/v1/knowledge.py`
- `backend/app/core/config.py`
- `backend/app/core/security.py`
- `backend/app/database/repositories/message_repository.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/chat_service.py`
- `backend/app/services/conversation_service.py`
- `backend/app/services/knowledge_chunking.py`
- `backend/app/services/knowledge_service.py`
- `backend/app/services/llm_service.py`
- `backend/app/services/rate_limit_service.py`
- `backend/tests/integration/test_auth_api.py`
- `backend/tests/integration/test_conversations_api.py`
- `backend/tests/integration/test_knowledge_api.py`
- `backend/tests/unit/test_auth_service.py`
- `backend/tests/unit/test_chat_service.py`
- `backend/tests/unit/test_conversation_service.py`
- `backend/tests/unit/test_knowledge_chunking.py`
- `backend/tests/unit/test_knowledge_service.py`
- `backend/tests/unit/test_rate_limit_service.py`
- `backend/tests/unit/test_repositories.py`
- `backend/tests/unit/test_security.py`
- `sdk/src/client.ts`
- `sdk/src/transport.ts`
- `sdk/src/types.ts`
- `sdk/src/ui/chat_widget.ts`
- `sdk/src/ui/message_input.ts`
- `sdk/tests/browser/chat_widget.pw.ts`
- `sdk/tests/client.test.ts`
- `sdk/tests/transport.test.ts`

Verification:

- Windows automated runs passed 252 backend tests with one PostgreSQL-only skip
  (`tests/unit/test_chat_service.py:327`), Ruff, mypy (57 files), SDK
  `tsc --noEmit`, 91 Vitest tests, `tsup` build, `test:package`, and 29 Chrome
  Playwright tests (`PLAYWRIGHT_CHANNEL=chrome`).
- Live verification against Docker `redis:7` and a disposable migrated
  `pgvector/pgvector:pg16` (`chatbot_live_test_*`) database passed all 20 tests in
  `tests/unit/test_chat_service.py` (`0` skips, including
  `test_simultaneous_first_attempts_choose_one_postgresql_lease`), live Redis
  `_LOGIN_SCRIPT` and `_REFRESH_SESSION_SCRIPT` window/deadline checks, live
  PostgreSQL `SELECT ... FOR UPDATE` concurrent
  ingestion/update/rename/delete/reindex races,
  `uq_knowledge_documents_bot_filename` constraint translation, and PostgreSQL
  `(created_at, id)` cursor pagination.

Remaining work:

- None for `PRE-DEMO-001` (Tier 2 hardening items `AUDIT-027`–`AUDIT-031` remain
  tracked for Phase 7).

Blockers: None.

Next action: See [P6.3-DEMO-001](#p63-demo-001--run-the-public-sdk-against-a-local-backend) for demo acceptance.

### AUDIT-015 — Make the live acceptance guide fail fast

Status: Complete

Phase: Live acceptance tooling

Last updated: 2026-12-13 (IST)

Completed work:

- Scoped terminating native and PowerShell errors to each guide block. Environment
  settings and directory changes are restored on failure. Unique resource names keep
  cleanup scoped to the disposable run.

Files changed:

- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/agent-context/STATUS.md`

Verification:

- Ran the guide blocks with stubbed services. Real nonzero native exits stopped
  setup, backend checks, SDK checks, and the browser check at the failing command.
- The checks covered environment and directory restoration, partial cleanup, and the
  simulated success path.

Remaining work:

- None for failure handling.

Blockers: None.

Next action: Use the updated guide for future acceptance runs.

### AUDIT-020 — Make repository dependency installs reproducible

Status: Complete

Phase: Repository dependency management

Last updated: 2026-12-13 (IST)

Completed work:

- Generated SDK and demo lockfiles from clean manifests and universal backend
  runtime and development constraints. The SDK and backend pins use the previously
  verified toolchain and package versions where available.
- CI consumes the locked dependencies and verifies the demo install.

Files changed:

- `sdk/package-lock.json`
- `demo/package-lock.json`
- `backend/constraints.txt`
- `.github/workflows/ci.yml`
- `README.md`
- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/agent-context/STATUS.md`

Verification:

- Two clean SDK installs and two clean demo installs resolved identical dependency
  trees without rewriting the lockfiles. The clean SDK passed 89 unit tests, 29
  Chrome widget tests, TypeScript checking, builds, and package tests.
- Two constrained installs matched on Python 3.12 Linux and two matched on Python
  3.13 Windows. Dependency checks, Ruff, and mypy passed on both platforms. The
  Linux suite passed 229 tests with one expected skip for the PostgreSQL-only
  concurrency test.
- The Windows suite had 228 passes, the same skip, and one failure from the known
  Psycopg DLL policy restriction.

Remaining work:

- None for reproducible repository installs.

Blockers: None for the audit. Native Windows Psycopg verification remains
restricted by Application Control.

Next action: Keep the locked installs used in [Phase 6.3](#p63-demo-001--run-the-public-sdk-against-a-local-backend).

### AUDIT-024 — Expose the SDK package API

Status: Phase 6 complete locally. Public release remains open for Phase 8.

Phase: 6.1–6.3 SDK package and demo, 8.2 and 8.4 public release

Last updated: 2026-12-18 (IST)

Completed work:

- The private SDK exposes its public API at the package root. The demo uses that
  same entry point.
- See [Phase 6.1](#p61-sdk-exports-001--export-the-public-sdk-api) and
  [Phase 6.2](#p62-sdk-build-001--build-and-verify-the-sdk-package) for the SDK and
  package test files.

Files changed:

- `.github/workflows/ci.yml`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `README.md`
- `docs/agent-context/STATUS.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `sdk/package.json`
- `sdk/src/index.ts`
- `sdk/tests/package/consumer.cts`
- `sdk/tests/package/consumer.mts`
- `sdk/tests/package/exports.mjs`
- `sdk/tsconfig.json`

Verification:

- The installed tarball passed the package checks on 2026-12-13.
  [Phase 6.3](#p63-demo-001--run-the-public-sdk-against-a-local-backend) passed
  local demo acceptance on 2026-12-15.

Remaining work:

- Prepare and publish the public package, verify the registry install, tag the
  release and complete the installation guide.

Blockers: None for Phase 6.

Next action: Use the [AUDIT-024 release checklist](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-024--package-root-api-public-release-and-installation-guide)
when Phase 8 release work is authorized.

### AUDIT-005 — Make chat sends atomic and safe to retry

Status: Complete

Phase: Cross-phase chat persistence and SDK retries

Last updated: 2026-12-11 (IST)

Completed work:

- Added conversation-scoped request IDs, expiring attempt leases, atomic
  user/assistant writes, completed-result replay, and SDK retry support.
- The chat test fixture now substitutes the knowledge service before construction so
  the tests run without deployment settings.

Files changed:

- `backend/app/api/v1/chat.py`
- `backend/app/core/errors.py`
- `backend/app/database/repositories/conversation_repository.py`
- `backend/app/database/repositories/message_repository.py`
- `backend/app/migrations/versions/20261211_04_add_chat_requests.py`
- `backend/app/models/__init__.py`
- `backend/app/models/chat_request.py`
- `backend/app/schemas/chat.py`
- `backend/app/schemas/common.py`
- `backend/app/services/chat_service.py`
- `backend/app/services/conversation_service.py`
- `backend/pyproject.toml`
- `backend/tests/integration/test_chat_api.py`
- `backend/tests/unit/test_chat_service.py`
- `backend/tests/unit/test_conversation_service.py`
- `backend/tests/unit/test_database.py`
- `docs/agent-context/STATUS.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `requirements.txt`
- `sdk/src/client.ts`
- `sdk/src/conversation_store.ts`
- `sdk/src/transport.ts`
- `sdk/src/types.ts`
- `sdk/tests/client.test.ts`
- `sdk/tests/transport.test.ts`

Verification:

- Database-backed SQLite tests passed for failed writes, replay, conflicts,
  overlapping attempts, lease expiry, and anonymous cleanup. The same regressions
  and the simultaneous first-attempt test passed on disposable PostgreSQL 16.
- Alembic upgraded from empty, downgraded to `20261203_03`, and re-upgraded to
  `20261211_04`. The full Windows backend suite passed 222 tests with the
  PostgreSQL-only race case skipped. The Linux backend suite passed all 223 tests
  with PostgreSQL configured.
- SDK unit tests, typecheck, widget tests, and package builds passed.
- Hosted
  [CI #131](https://github.com/Nikul0602/chatbot_sdk/actions/runs/48787803665)
  failed eight chat tests on `ad50d31` because the real knowledge service
  constructor loaded required settings.
- With deployment variables and dotenv loading disabled, the focused suite
  reproduced all eight failures before the fixture change and passed 11 tests
  afterward with the PostgreSQL-only test skipped. Ruff and mypy passed.
- The broader Windows run had 221 passes, one skip, and one failure because
  Application Control blocked the Psycopg DLL. The run outside the sandbox still hit
  that DLL failure and two pytest temporary-directory permission errors.

Remaining work:

- Existing installations need migration `20261211_04` before using the updated
  backend. A process crash before the commit can repeat provider work when the
  request is retried.

Blockers: The Windows environment cannot complete the full backend suite because
of the Psycopg DLL restriction.

Next action: Verify the fixture change in the next hosted CI run.

### AUDIT-006 — Release database connections during chat provider calls

Status: Complete

Phase: Cross-phase knowledge retrieval and chat generation

Last updated: 2026-12-12 (IST)

Completed work:

- Split the knowledge reads around the embedding call and kept generation outside
  the history transaction.
- Added a retrieval deadline inside the existing chat deadline, set an explicit
  OpenAI timeout with retries disabled, and moved local model initialization for
  chat queries off the event loop.

Files changed:

- `backend/app/integrations/openai_provider.py`
- `backend/app/services/chat_service.py`
- `backend/app/services/knowledge_service.py`
- `backend/tests/unit/test_ai_provider.py`
- `backend/tests/unit/test_chat_service.py`
- `backend/tests/unit/test_knowledge_service.py`
- `docs/agent-context/STATUS.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`

Verification:

- 52 focused Windows tests passed with one PostgreSQL-only case skipped. All 230
  backend tests passed on Linux using disposable PostgreSQL 16. Pool events
  confirmed zero checked-out connections while either provider was paused and a
  second chat still completed.
- Tests covered both timeout paths, cancellation, session revocation, and deletion
  during generation. Ruff, mypy, and `git diff --check` passed.

Remaining work:

- None for AUDIT-006.

Blockers: None.

Next action: None recorded for this update.

### AUDIT-010 — Bound SDK token-provider waits

Status: Complete

Phase: SDK token acquisition

Last updated: 2026-12-11 (IST)

Completed work:

- Bounded host token acquisition with `request_timeout_ms` and added fake-timer
  regressions for shared waiters, late completion, and SDK recovery.

Files changed:

- `sdk/src/transport.ts`
- `sdk/src/types.ts`
- `sdk/tests/client.test.ts`
- `sdk/tests/transport.test.ts`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/agent-context/STATUS.md`

Verification:

- 88 SDK unit tests, 12 headless Chrome widget tests, SDK typecheck, and ESM, CJS,
  and declaration builds passed.

Remaining work:

- None for AUDIT-010.

Blockers: None.

Next action: None recorded for this update.

Next action: None recorded for this update.

### AUDIT-011 — Apply CORS to unexpected API errors

Status: Complete

Phase: Backend middleware and error handling

Last updated: 2026-12-11 (IST)

Completed work:

- Moved request IDs and CORS outside FastAPI's error middleware.

Files changed:

- `backend/app/main.py`
- `backend/tests/integration/test_main.py`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/agent-context/STATUS.md`

Verification:

- Focused HTTP checks passed for permitted, untrusted, and absent origins,
  preflights, and request IDs. Ruff, mypy, and the full Windows backend suite passed
  with one PostgreSQL-only case skipped.

Remaining work:

- None for AUDIT-011.

Blockers: None for focused tests.

Next action: None recorded for this update.

### AUDIT-013 — Require a conversation-bound token when resuming chat

Status: Complete

Phase: SDK session resumption

Last updated: 2026-12-11 (IST)

Completed work:

- Required a matching token binding for a named conversation and kept unbound host
  tokens available for new conversations.

Files changed:

- `sdk/src/client.ts`
- `sdk/src/transport.ts`
- `sdk/tests/client.test.ts`
- `sdk/tests/transport.test.ts`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/agent-context/STATUS.md`

Verification:

- SDK unit tests covered missing and mismatched bindings, correctly scoped
  resumption, and new chat and reset flows. All 88 SDK unit tests, 12 widget tests,
  typecheck, and package builds passed.

Remaining work:

- None for AUDIT-013.

Blockers: None.

Next action: None recorded for this update.

### CTX-STATUS-001 — Universal implementation-status tracking

Status: Complete

Phase: Repository workflow configuration

Last updated: 2026-12-18 (IST)

Completed work:

- Defined one stable status entry per task or phase on 2026-11-03.
- Defined cumulative updates to the same entry after meaningful implementation
  progress.
- Removed completion percentages from the required status format.
- Required explicit remaining work for every task or phase.
- Applied the rule to shared workflow guidance and supported repository entry
  points.
- On 2026-12-18, standardized the 62 work items in `STATUS.md` and documented
  the shared template in `WORKFLOW.md`. Each file has its own bullet.
- Replaced the line reference in `AUDIT-041` with a link to the Phase 4.4
  database checks so it follows the entry when other records change.

Files changed:

- `AGENTS.md`
- `CLAUDE.md`
- `GEMINI.md`
- `.agents/rules/00-repository-context.md`
- `.agents/skills/repository-context/SKILL.md`
- `.github/copilot-instructions.md`
- `.github/instructions/backend.instructions.md`
- `.github/instructions/sdk.instructions.md`
- `docs/agent-context/README.md`
- `docs/agent-context/WORKFLOW.md`
- `docs/agent-context/STATUS.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`

Verification:

- The rule was reviewed for consistent wording across the shared workflow and
  supported entry points.
- `git diff --check` passed.
- On 2026-12-18, checked all 62 entries against the nine fields in the
  workflow template. Each file list has one path per bullet and no duplicates.
  Compared the original and reformatted entries to confirm that headings,
  order and verification evidence were preserved.
- Of 185 distinct paths, 184 appear in Git or its history, including moved
  and deleted files. Git ignores the remaining path, the local `.env`.
  Local links in this record, audit references to this record and
  `git diff --check` passed. No application tests ran for the format update.

Remaining work:

- None for the shared format.

Blockers: None.

Next action: Use the [workflow template](WORKFLOW.md#universal-status-protocol)
when creating or updating a work item.

### P1.3 — Backend project configuration

Status: Complete

Phase: 1.3 Backend project config

Last updated: 2026-11-03 (IST)

Completed work:

- Added runtime and development dependency ranges to `backend/pyproject.toml`
  and mirrored them in the root `requirements.txt`.
- Configured Ruff and mypy in `backend/pyproject.toml`.
- Installed all declared runtime and development dependencies in the repository
  root virtual environment.
- Verified all declared requirements satisfy their configured version ranges.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Repository root virtual environment Python 3.12.9 `pip check`: passed.
- All 26 declared dependency modules imported successfully in the virtual
  environment and satisfy the `pyproject.toml` version constraints.
- Ruff 0.17.3: `ruff check app` passed.
- Mypy 1.20.2: `mypy app` passed with no issues in 15 source files.
- pytest 8.4.2 and pre-commit 4.7.0 version commands succeeded.
- `git diff --check` passed.
- No files changed for this verification update.

Remaining work:

- None for Phase 1.3.

Blockers: None.

Next action: Wait for approval before starting another implementation
sub-phase.

### P1.4 — SDK project configuration

Status: Complete; SDK dependencies, typecheck, tests and build verified

Phase: 1.4 SDK project config

Last updated: 2026-12-09 (IST)

Completed work:

- Located existing SDK package, TypeScript, and tsup configuration files.
- Located the demo package manifest with a local SDK dependency.
- Confirmed the manifests contain all Phase 1.4 dependencies and expected
  scripts/configuration.

Files changed:

- `docs/agent-context/STATUS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`

Verification:

- Python JSON parsing and assertions passed for both package manifests.
- Confirmed SDK dev dependencies include tsup, TypeScript, Vitest, and
  `@playwright/test`; checked SDK scripts, strict TypeScript options, tsup entry
  and output formats, demo scripts, and the local SDK dependency.
- At the time of Phase 1.4, the demo manifest defined `vite build` but the
  HTML and application source were still pending.
- `git diff --check` passed.
- Initially Node.js/npm were unavailable on PATH, so installation/build checks
  were deferred. On 2026-12-09, the existing dependencies and Node executable in
  `venv/Scripts` passed SDK typecheck, all 79 tests, and CJS/ESM/declaration builds.

Remaining work:

- None for Phase 1.4 configuration or SDK build verification.

Blockers: None for Phase 1.4.

Next action: See [Phase 6.3](#p63-demo-001--run-the-public-sdk-against-a-local-backend) for the completed demo build.

### P1.5 — Define shared API contracts

Status: Complete

Phase: 1.5 Define all contracts

Last updated: 2026-11-03 (IST)

Completed work:

- Existing SDK public types and backend Pydantic schema modules were inspected
  against the Phase 1.5 checklist.
- Auth request email fields now use Pydantic `EmailStr` with the existing length
  constraints.
- Backend `ErrorDetail.code` now uses the same fixed code set as the SDK's
  `ChatbotErrorCode` union.

Files changed:

- `docs/agent-context/STATUS.md`
- `backend/app/schemas/auth.py`
- `backend/app/schemas/common.py`
- `MASTER_IMPLEMENTATION_PLAN.md`

Verification:

- Contract modules and their names/fields were inspected against the master
  plan and current SDK types.
- Ruff passed for `backend/app/schemas`.
- Mypy passed for `backend/app/schemas` with no issues in 6 source files.
- Python compilation passed for `backend/app/schemas`.
- Pydantic schema checks confirmed email format metadata and the backend error
  code enum match the expected contract.
- `git diff --check` passed.

Remaining work:

- None for the Phase 1.5 contract checklist.

Blockers: None.

Next action: Wait for approval before starting another implementation
sub-phase.

### P1.6 — CI skeleton

Status: Complete

Phase: 1.6 CI skeleton

Last updated: 2026-11-03 (IST)

Completed work:

- Added backend Ruff, mypy, and pytest steps and SDK npm test/build steps to the
  GitHub Actions workflow.
- Backend pytest is skipped with an explicit message while no test files exist;
  it runs normally once standard pytest files are added.
- SDK Vitest runs with `--passWithNoTests`, so it accepts the current empty test
  suite while still failing on actual test failures.

Files changed:

- `.github/workflows/ci.yml`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Workflow parsed successfully as YAML and static assertions confirmed both
  jobs and required commands.
- Backend Ruff passed for `app tests`.
- Backend mypy passed with no issues in 15 source files.
- Backend pytest was run locally and collected zero tests (exit code 5); the CI
  workflow now skips this command until test files exist.
- The Vitest no-tests flag is supported by the project's Vitest 2 CLI.
- `git diff --check` passed.
- Node.js/npm and actionlint are unavailable locally, so the SDK job and GitHub
  Actions workflow were not executed end to end.

Remaining work:

- No CI skeleton checklist items remain. Observe an actual GitHub Actions run
  when the workflow is triggered in the repository.

Blockers: End-to-end workflow execution requires GitHub Actions; SDK execution
also requires Node.js/npm, which are unavailable locally.

Next action: Review the result of a GitHub Actions run when available; do not
start another implementation sub-phase without approval.

### P2.1 — App configuration

Status: Complete

Phase: 2.1 App configuration

Last updated: 2026-11-04 (IST)

Completed work:

- Added the Pydantic Settings class with all fields specified in the master
  plan.
- Added optional `SecretStr` settings for the OpenAI, Gemini, Anthropic, and
  OpenRouter keys, using each provider's conventional environment variable.
- Added optional provider-specific model settings to match the selected
  provider integration.
- Marked tokens as `SecretStr`; JWT secrets require at least 32 characters.
- Configured root and backend dotenv files, environment variable loading, and
  cached access through `get_settings()`.
- Changed the example `ALLOWED_ORIGINS` values to JSON list syntax for the
  `list[str]` setting.

Files changed:

- `backend/app/core/config.py`
- `backend/tests/test_config.py`
- `.env.example`
- `backend/.env.example`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/STATUS.md`

Verification:

- `ruff check app tests` passed.
- `mypy app` passed with no issues in 16 source files.
- Python compilation passed for the backend app package.
- `git diff --check` passed.
- Loaded settings from both `.env.example` files successfully.
- A runtime environment check confirmed provider-specific key/model mapping,
  JSON origin parsing, secret masking, and `get_settings()` caching.
- An initial mismatch between the generic model field and provider-specific
  model variables was corrected by adding the four optional model settings and
  aligning the backend example.
- `pytest -p no:cacheprovider tests/test_config.py -q`: 5 passed. The tests
  cover both example files, provider-specific environment names, secret masking,
  JWT length validation, and settings caching.

Remaining work:

- None for the Phase 2.1 checklist.

Blockers: None.

Next action: Keep this entry as the Phase 2.1 record; Phase 2.2 is tracked in its
own entry below.

### P2.2 — Structured logging

Status: Complete

Phase: 2.2 Structured logging

Last updated: 2026-11-04 (IST)

Completed work:

- Added a JSON formatter with UTC timestamps, severity, logger name, message,
  request ID, and sanitized exception details.
- Added request ID context helpers using `ContextVar`; IDs are constrained to
  safe ASCII characters and a bounded length.
- Added root logger configuration that emits one JSON object per line.
- Redacted common provider key, bearer token, JWT, password, and secret patterns
  from messages and exceptions. Arbitrary extra log fields are not serialized.

Files changed:

- `backend/app/core/logging.py`
- `backend/tests/test_logging.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Ruff passed for `app` and `tests`.
- Mypy passed with no issues in 17 backend source files.
- Python compilation passed for the backend app package.
- `git diff --check` passed.
- `pytest -p no:cacheprovider tests/test_logging.py -q`: 9 passed.
- Full backend suite, `pytest -p no:cacheprovider -q`: 14 passed.
- Tests cover JSON fields, request ID context and validation, credential/JWT
  redaction, exception redaction, omission of extra fields, and logger setup.

Remaining work:

- None for the Phase 2.2 checklist. Connect the request ID helpers to request
  middleware in Phase 2.6.

Blockers: None.

Next action: Wait for approval before starting Phase 2.3.

### P2.3 — Database setup

Status: Complete

Phase: 2.3 Database setup

Last updated: 2026-11-22 (IST)

Completed work:

- Began the approved Phase 2.3 implementation.
- Confirmed the model requirements and required indexes in the master plan.
- Confirmed Docker/PostgreSQL runtime verification remains deferred by the user.
- Added the shared SQLAlchemy declarative base and cached async engine/session
  factory with a request-scoped `get_session` dependency.
- Added User, Bot, Conversation, and Message models, relationships, constraints,
  JSONB fields, timestamps, and all required indexes.
- Added the async Alembic environment, configuration, migration template, and
  initial schema migration.
- Made the online migration runner use a selector event loop, which is
  compatible with Psycopg's async driver on Windows.
- Applied the initial schema and external-session migrations to the live local
  PostgreSQL service; Alembic reports revision `20261116_02` as head.
- Added focused tests for model metadata, fake session lifecycle, async engine
  configuration without connecting, and offline migration SQL generation.

Files changed:

- `docs/agent-context/STATUS.md`
- `backend/app/database/base.py`
- `backend/app/database/session.py`
- `backend/app/database/__init__.py`
- `backend/app/models/__init__.py`
- `backend/app/models/user.py`
- `backend/app/models/bot.py`
- `backend/app/models/conversation.py`
- `backend/app/models/message.py`
- `backend/alembic.ini`
- `backend/app/migrations/env.py`
- `backend/app/migrations/script.py.mako`
- `backend/app/migrations/versions/20261104_01_initial_schema.py`
- `backend/tests/test_database.py`

Verification:

- Pre-implementation context and worktree review completed.
- `pytest -p no:cacheprovider tests/test_database.py -q`: 4 passed; tests cover
  model metadata/indexes, fake session lifecycle, engine configuration without
  connecting, and offline PostgreSQL migration SQL generation.
- Full backend suite, `pytest -p no:cacheprovider -q`: 18 passed.
- Ruff passed for `app tests`.
- Mypy passed for `app` with no issues in 23 source files.
- Python source compilation passed for the backend app package.
- `git diff --check` passed.
- Live `alembic upgrade head` completed, and `alembic current` reported
  `20261116_02 (head)`.
- `mypy app tests` reports existing errors in `tests/test_config.py` and
  `tests/test_logging.py`; these are outside the Phase 2.3 changes. The current
  app type check passes.

Remaining work:

- None. The migrations are applied to the local PostgreSQL service.

Blockers: None.

Next action: None for Phase 2.3.

### P2.4 — Security utilities

Status: Complete

Phase: 2.4 Security utilities

Last updated: 2026-11-16 (IST)

Completed work:

- User approved Phase 2.4 implementation.
- Loaded the Phase 2.4 plan, relevant durable context, current settings,
  schemas, dependency declarations, and test conventions.
- Implemented bcrypt password hashing and verification with an explicit guard
  against bcrypt's 72-byte input limit.
- Implemented platform JWT and SDK session-token creation and validation with
  distinct audiences, fixed HS256 signing, expiry checks, and required claims.
- Validated bot IDs, opaque session IDs, and the `anonymous` / `authenticated`
  session-kind values in SDK tokens.
- Constrained bcrypt to compatible 4.x releases because the installed Passlib
  1.7.4 backend fails with bcrypt 5.x; installed bcrypt 4.3.0 in the repository
  virtual environment.
- Corrected environment drift after bcrypt 5.0.0 was found installed despite
  both dependency manifests requiring `bcrypt>=4,<5`; restored bcrypt 4.3.0 in
  the repository virtual environment.
- Added focused security tests for hashing, malformed passwords and hashes,
  token claims and lifetimes, expiry, malformed tokens, wrong secrets, and
  platform/session token separation.
- Updated the Phase 2.4 acceptance criteria to document bcrypt's 72-byte UTF-8
  limit and the supported session-kind values.

Files changed:

- `docs/agent-context/STATUS.md`
- `backend/app/core/security.py`
- `backend/tests/test_security.py`
- `backend/pyproject.toml`
- `requirements.txt`
- `MASTER_IMPLEMENTATION_PLAN.md`

Verification:

- Pre-implementation context and worktree review completed.
- Confirmed Passlib 1.7.4 fails to hash with bcrypt 5.0.0; upgraded the repo
  virtual environment to bcrypt 4.3.0 after the sandbox blocked package access
  and escalation approval was granted.
- `pytest -p no:cacheprovider tests/test_security.py -q`: 32 passed.
- Latest `pytest -p no:cacheprovider -q`: 67 passed, including the password
  hashing/verification test that had failed under bcrypt 5.0.0.
- `ruff check app tests`: passed.
- `mypy app`: passed with no issues in 24 source files.
- `pip check`: passed (`No broken requirements found`).
- Confirmed the active virtual environment now has bcrypt 4.3.0, matching the
  declared `bcrypt>=4,<5` range.
- `git diff --check`: passed.

Remaining work:

- None for Phase 2.4. Anonymous session issuance and Redis revocation remain in
  the later Phase 2.9 scope; live PostgreSQL migration execution remains
  pending from Phase 2.3.

Blockers: None.

Next action: Wait for approval before starting Phase 2.5.

### P2.5 — Global error handler

Status: Complete

Phase: 2.5 Global error handler

Last updated: 2026-11-14 (IST)

Completed work:

- Added registration for normalized Starlette/FastAPI HTTP errors, request
  validation failures, and unexpected application exceptions.
- All responses use the shared `ErrorResponse` schema and existing SDK error
  codes, with stable public messages that omit submitted values and internal
  exception details.
- Unexpected exceptions are logged without their message or traceback; only
  their exception class is included in the log message.
- Added focused tests for HTTP errors, validation failures, hidden unexpected
  exceptions, default 404 responses, and rate-limit status mapping.

Files changed:

- `backend/app/core/errors.py`
- `backend/tests/test_errors.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Focused `tests/test_errors.py`: 4 passed.
- Full backend suite: 54 passed.
- `ruff check app tests`: passed.
- `python -m mypy app`: passed with no issues in 25 source files.
- `git diff --check`: passed.

Remaining work:

- None for Phase 2.5. Register these handlers on the FastAPI app in Phase 2.6.

Blockers: None.

Next action: None. Phase 2.6 registered the handlers; its entry follows.

### P2.6 — FastAPI app entry point

Status: Complete

Phase: 2.6 FastAPI app entry point

Last updated: 2026-11-14 (IST)

Completed work:

- User approved implementation of Phase 2.6.
- Loaded the required project context and inspected the Phase 2.6 scope,
  current settings, logging, errors, database setup, and tests.
- Added the FastAPI app factory and Uvicorn `app` entry point, CORS configuration
  from `Settings.allowed_origins`, request-ID middleware, API router mounting,
  startup hook registration, and global error-handler registration.
- Added the versioned API router and a startup hook placeholder. Default bot
  initialization remains Phase 2.7 work.
- Corrected error mapping so unknown routes return `INVALID_REQUEST`, while a
  404 from a matched conversation route returns `CONVERSATION_NOT_FOUND`.
- Added focused tests for router/startup wiring, CORS, request IDs, generic and
  conversation 404s, and sanitized server errors.

Files changed:

- `backend/app/core/errors.py`
- `backend/app/core/middleware.py`
- `backend/app/main.py`
- `backend/app/api/router.py`
- `backend/app/services/startup_service.py`
- `backend/tests/test_main.py`
- `backend/tests/test_errors.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Focused `tests/test_main.py tests/test_errors.py`: 9 passed.
- Full backend suite: 59 passed.
- `ruff check app tests`: passed.
- `python -m mypy app`: passed with no issues in 29 source files.
- `git diff --check`: passed.

Remaining work:

- None for Phase 2.6. Phase 2.7 has implemented the startup behavior called by
  the registered hook.

Blockers: None.

Next action: Phase 2.7 was approved and implemented; see its entry below.

### P2.7 — Startup service

Status: Complete

Phase: 2.7 Startup service

Last updated: 2026-11-26 (IST)

Completed work:

- User approved implementation of Phase 2.7.
- Loaded required project context and reviewed the startup hook, Bot/User
  models, database session, settings, migration, and existing test patterns.
- Added typed `DEFAULT_BOT_SYSTEM_PROMPT` configuration, already represented in
  both environment examples.
- Implemented startup creation of a default bot only when the bots table is
  empty. Existing bots are left unchanged.
- Created a disabled internal owner account to satisfy the required bot owner
  foreign key, and used the provider-neutral `default` model alias.
- Used stable owner/bot IDs and PostgreSQL conflict-safe inserts for repeated
  and concurrent startup attempts.
- Added mocked-session tests for default creation, existing-bot no-op behavior,
  idempotence, and insert conflict handling.

Files changed:

- `backend/app/core/config.py`
- `backend/app/main.py`
- `backend/app/services/startup_service.py`
- `backend/tests/test_config.py`
- `backend/tests/test_startup_service.py`
- `backend/tests/test_main.py`
- `docs/agent-context/DECISIONS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Focused `tests/test_startup_service.py tests/test_config.py tests/test_main.py`:
  13 passed.
- Full backend suite: 62 passed.
- `ruff check app tests`: passed.
- `python -m mypy app`: passed with no issues in 29 source files.
- `git diff --check`: passed.
- The Phase 2.11 live smoke flow started the application against local
  PostgreSQL and Redis and confirmed operator login, scoped SDK-token issuance,
  and conversation routes. The operator-owned default-bot behavior is recorded
  in P2.11.

Remaining work:

- None for Phase 2.7.

Blockers: None.

Next action: None. Phase 2.11 superseded the temporary startup ownership model.

### P2.8 — Health check

Status: Complete

Phase: 2.8 Health check

Last updated: 2026-11-22 (IST)

Completed work:

- User approved Phase 2.8 implementation.
- Reviewed the health-check acceptance criteria, API/error-handler wiring,
  database engine, Redis dependency, workflow, and current worktree.
- Added `GET /api/v1/health`, mounted under the versioned API router.
- The endpoint checks PostgreSQL with `SELECT 1` and Redis with `PING` in
  parallel, closes the Redis client after use, and returns `{"status":"ok"}`
  only when both checks succeed.
- Service failures produce a generic normalized 503 response; connection
  details are not returned or logged.
- Added focused tests for success, either dependency failing, and resource
  cleanup.

Files changed:

- `backend/app/api/v1/health.py`
- `backend/app/api/router.py`
- `backend/tests/test_health.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- `pytest -p no:cacheprovider tests/test_health.py -q`: 5 passed.
- `ruff check app tests`: passed.
- `mypy app`: passed with no issues in 30 source files.
- Full backend suite: 67 passed.
- `git diff --check`: passed.
- Live `GET /api/v1/health` returned HTTP 200 with `{"status":"ok"}` against
  the local PostgreSQL and Redis containers.

Remaining work:

- None for Phase 2.8.

Blockers: None.

Next action: None for Phase 2.8.

### P2.9 — Auth service and routes

Status: Complete

Phase: 2.9 Auth service and routes

Last updated: 2026-11-26 (IST)

Completed work:

- User approved Phase 2.9 implementation.
- Reviewed authentication schemas, security utilities, models, database,
  routers, anonymous-session decisions, and Phase 2.9 acceptance criteria.
- Implemented registration with normalized email, bcrypt password hashing,
  duplicate-email handling, and a response that omits the password hash.
- Implemented login with a generic invalid-credentials response and one-hour
  platform JWTs; inactive users cannot log in.
- Implemented bot-owner validation before issuing an SDK token. Anonymous
  session IDs are server-generated UUIDs stored as bot-scoped Redis keys with
  a 15-minute TTL and collision-safe creation.
- Implemented idempotent Redis revocation and validation of active anonymous
  sessions on SDK bearer-token dependencies.
- Added the platform-user and SDK-session bearer dependencies, all four auth
  routes, and a nullable `Conversation.external_session_id` model field.
- Added a forward Alembic migration for that column and its required index.
- Added focused service, route, dependency, password-contract, and offline
  migration tests with fake database/Redis behavior.

Files changed:

- `docs/agent-context/STATUS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `backend/app/schemas/auth.py`
- `backend/app/models/conversation.py`
- `backend/app/api/dependencies.py`
- `backend/app/api/router.py`
- `backend/app/api/v1/auth.py`
- `backend/app/services/auth_service.py`
- `backend/app/migrations/versions/20261116_02_add_external_session_id.py`
- `backend/tests/test_auth_service.py`
- `backend/tests/test_auth_dependencies.py`
- `backend/tests/test_auth_api.py`
- `backend/tests/test_database.py`

Verification:

- Focused Phase 2.9 tests, including offline Alembic generation:
  `pytest -p no:cacheprovider tests/test_auth_service.py tests/test_auth_dependencies.py tests/test_auth_api.py tests/test_database.py -q` — 24 passed.
- Full backend suite: 87 passed.
- `ruff check app tests`: passed.
- `mypy app`: passed with no issues in 33 source files.
- Python compilation and `pip check` passed.
- `git diff --check` passed.
- The Phase 2.3 and 2.9 migrations were applied to local PostgreSQL; Alembic
  reports `20261116_02 (head)`.
- The Phase 2.11 live smoke flow verified local PostgreSQL/Redis-backed token
  issuance, active anonymous-session revocation, and authenticated access.

Remaining work:

- None for Phase 2.9.

Blockers: None.

Next action: None. The current authentication and token flow is documented in
P2.11.

### P2.10 — Repository layer

Status: Complete

Phase: 2.10 Repository layer

Last updated: 2026-11-26 (IST)

Completed work:

- User approved Phase 2.10 implementation.
- Added async conversation persistence operations for creation and identity-
  scoped lookup. Lookups require a bot ID and at least one participant identity;
  supplied identity fields are combined as restrictive filters.
- Added async message persistence operations for creation and stable
  chronological listing within one conversation.
- Repositories flush changes but leave transaction commit/rollback to the
  calling service.
- Added focused mock-based tests for creation, persistence behavior, scoped
  lookups, missing-identity rejection, and message ordering.
- Deployment decision resolved 2026-11-20: use one operator per self-hosted
  installation.
- Phase 2.11 implements startup bootstrap, operator-only login, default-bot
  ownership, and a backend-only installation credential with overlapping
  current/previous keys for rotation. Host-site visitors remain chat users, not
  platform bot owners.

Files changed:

- `backend/app/database/repositories/conversation_repository.py`
- `backend/app/database/repositories/message_repository.py`
- `backend/tests/test_repositories.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Focused repository tests: 7 passed.
- Latest full backend suite: 94 passed.
- An earlier full-suite run encountered one Psycopg binary import failure in
  the existing engine setup test because Windows Application Control blocked
  the DLL; the subsequent full-suite run passed all 94 tests.
- `ruff check app tests`: passed.
- `mypy app`: passed with no issues in 35 source files.
- `git diff --check`: passed.
- The Phase 2.11 live API smoke flow exercised the repositories through
  PostgreSQL-backed conversation creation and chronological message-history
  reads.

Remaining work:

- None for Phase 2.10.

Blockers: None for Phase 2.10.

Next action: None. Phase 2.11 is complete; wait for user approval before
starting Phase 2.12.

### P2.11 — Single-operator bootstrap, bot allocation, and conversation routes

Status: Complete

Phase: 2.11 Single-operator bootstrap, bot allocation, and conversation routes

Last updated: 2026-11-27 (IST)

Completed work:

- User approved moving forward with Phase 2.11.
- Completed the required live PostgreSQL and Redis readiness gate.
- Provisioned the configured operator on first startup, migrated the legacy
  internal owner record, disabled other users, and assigned/configured the
  default bot for that operator.
- Removed public registration. Operator login is restricted to the configured
  operator email.
- Added current/previous installation keys with constant-time validation and
  a documented overlap-based rotation procedure. The key stays backend-only.
- Changed SDK token issuance to require the installation key and verify the
  bot belongs to the active installation operator. Tokens carry a host-verified
  external identity only when one is supplied by the trusted host backend.
- Removed `DEMO_SESSION_TOKEN` from settings and the environment examples.
- Implemented conversation creation, message persistence helpers, and history
  reads scoped to the token's bot plus anonymous session or external identity.
- Added the conversation create/history API routes; request bodies cannot
  select a bot or visitor identity.
- Updated anonymous session end to revoke the Redis session, delete its
  messages and conversations, and allow a repeated end request. Authenticated
  conversations remain available after visit end.
- Replaced Passlib's incompatible bcrypt-version detection with the declared
  `bcrypt` library directly, removing startup's version-warning traceback.
- Added operator bootstrap, credential authorization, claim validation,
  conversation isolation, and API tests; documented operator setup and key
  rotation.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `README.md`
- `.env.example`
- `backend/.env.example`
- `backend/pyproject.toml`
- `requirements.txt`
- `backend/app/api/dependencies.py`
- `backend/app/api/router.py`
- `backend/app/api/v1/auth.py`
- `backend/app/api/v1/conversations.py`
- `backend/app/database/repositories/conversation_repository.py`
- `backend/app/database/repositories/message_repository.py`
- `backend/app/core/config.py`
- `backend/app/core/security.py`
- `backend/app/migrations/env.py`
- `backend/app/schemas/auth.py`
- `backend/app/schemas/conversation.py`
- `backend/app/schemas/message.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/conversation_service.py`
- `backend/app/services/startup_service.py`
- `backend/tests/integration/test_auth_api.py`
- `backend/tests/integration/test_conversations_api.py`
- `backend/tests/integration/test_main.py`
- `backend/tests/unit/test_auth_dependencies.py`
- `backend/tests/unit/test_auth_service.py`
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_conversation_service.py`
- `backend/tests/unit/test_database.py`
- `backend/tests/unit/test_security.py`
- `backend/tests/unit/test_startup_service.py`
- `backend/tests/unit/test_repositories.py`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/STATUS.md`
- `docs/guides/phase-2.11-operator-setup.md`

Verification:

- Full backend test suite rerun on 2026-11-27: 110 passed in 3.47 seconds.
- Ruff: passed for `app` and `tests`.
- Mypy: passed for 37 application source files.
- `pip check`: no broken requirements.
- `git diff --check`: passed.
- Local PostgreSQL and Redis report healthy; Alembic is at
  `20261116_02 (head)`.
- Live API smoke check: health and operator login returned 200; anonymous and
  authenticated SDK token issuance and conversation create/history succeeded.
  Ending an anonymous session deleted its data and made its token return 401;
  repeating the end request returned 204. Ending an authenticated visit
  preserved access to its conversation.
- Read-only PostgreSQL check after the smoke flow confirmed zero anonymous
  smoke conversations and one retained authenticated conversation.
- On Windows, Uvicorn without `--reload` selects a Proactor event loop that
  Psycopg's async driver cannot use; the documented local `--reload` command
  starts successfully and selects a compatible loop.
- No schema migration was required for this phase.

Remaining work:

- None within Phase 2.11. AI message generation, the message-send API, and
  rate limiting remain in later phases.

Blockers: None for Phase 2.11.

Next action: Phase 2.12 is complete; wait for user approval before starting
Phase 2.13.

### P2.12 — Rate limiting

Status: Complete

Phase: 2.12 Rate limiting

Last updated: 2026-11-28 (IST)

Completed work:

- Added a shared Redis connection pool with bounded socket timeouts and
  application-shutdown cleanup.
- Added an atomic Lua-backed per-session sliding window, defaulting to 25
  accepted requests per 60 seconds. This is a configurable platform guardrail,
  not a provider-issued quota.
- Added an installation-wide daily counter shared across sessions, defaulting
  to 15,000 accepted session requests per UTC day. Both limits are configurable
  through environment settings and examples. The daily count is a platform
  request guardrail, not provider token, quota, or cost accounting; defaults
  are not derived from a provider or account.
- Applied the limits to conversation creation and history reads. Reaching a
  limit returns 429 with `Retry-After`; Redis failure fails closed with a
  normalized 503 response.
- The daily cap measures accepted request units, not provider dollars. Actual
  provider-cost accounting depends on AI provider usage data and remains future
  work.

Files changed:

- `docs/agent-context/STATUS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/guides/phase-2.12-rate-limiting.md`
- `.env.example`
- `backend/.env.example`
- `backend/app/api/dependencies.py`
- `backend/app/api/v1/conversations.py`
- `backend/app/core/config.py`
- `backend/app/integrations/__init__.py`
- `backend/app/integrations/redis_client.py`
- `backend/app/main.py`
- `backend/app/services/rate_limit_service.py`
- `backend/tests/integration/test_conversations_api.py`
- `backend/tests/unit/test_auth_dependencies.py`
- `backend/tests/unit/test_rate_limit_service.py`
- `backend/tests/unit/test_redis_client.py`

Verification:

- Focused Phase 2.12 suite after updating the defaults: 22 passed in 1.52 seconds.
- Full backend suite after updating the defaults: 122 passed in 2.51 seconds.
- `ruff check app tests`: passed.
- `mypy app`: passed with no issues in 39 application source files.
- `git diff --check`: passed.
- The first focused run exposed a list-versus-tuple expectation in a new test;
  the assertion was corrected and the focused suite passed on rerun.
- Live Redis execution of the Lua limiter was initially blocked on 2026-11-28,
  then verified against live Docker Redis on 2026-11-29 (IST):
  `enforce_request_limits` allowed 2 requests and raised `RateLimitExceeded` on
  the 3rd.

Remaining work:

- No implementation work remains for Phase 2.12. Review the platform guardrail
  values against the selected provider/account limits when provider integration
  is configured. Provider token/quota/cost accounting remains future work until
  provider usage information is available.

Blockers: None.

Next action: Phase 2.13 is complete below.

### P2.13 — Session renewal, authenticated resumption, and anonymous cleanup

Status: Complete

Phase: 2.13 Session renewal, authenticated resumption & anonymous cleanup

Last updated: 2026-11-29 (IST)

Completed work:

- User approved Phase 2.13 implementation.
- Extended `security.py` and `SessionClaims` to carry server-verified platform
  `user_id`, trusted host `external_user_id`, optional resumption `conversation_id`,
  and per-token `jti` while rejecting mixed actors or anonymous resumption.
- Extended `POST /api/v1/auth/session_token` via `get_session_token_caller` to
  accept either the rotatable installation credential or a verified platform
  JWT, verify bot ownership and requested existing `conversation_id` ownership,
  and store active state for both anonymous and authenticated sessions in Redis.
- Added `POST /api/v1/auth/session_token/refresh` backed by an atomic Redis Lua
  check-and-extend script (`_REFRESH_SESSION_SCRIPT`) plus DB ownership checks,
  preserving bot, actor, session, and conversation scope while never reviving
  expired or revoked sessions.
- Updated `get_session_claims` and `DELETE /api/v1/auth/session` (`end_session`)
  to validate and revoke authenticated access sessions in Redis while
  preserving authenticated conversations and immediately deleting anonymous
  conversations.
- Enforced `conversation_id` scoping in `conversation_service.py` (restricting
  reads/writes to the resumed conversation and rejecting `POST /conversations`
  with 403 `FORBIDDEN` when a token is scoped to an existing conversation) and
  added `user_id` actor support.
- Added Redis expiry tracking (`chatbot:anonymous-session-expiries`) and a
  DB fallback (`ConversationRepository.list_stale_anonymous_sessions`),
  `cleanup_expired_anonymous_sessions`, and `AnonymousSessionCleanupRunner`
  registered on FastAPI startup/shutdown to delete abandoned anonymous
  conversations and messages when their inactivity timeout expires.
- Resolved the Windows runtime limitations documented in
  `docs/guides/windows-uvicorn-redis-troubleshooting.md` (user-approved scope):
  - Added `create_event_loop()` in `app/main.py` and the `backend/app/__main__.py`
    launcher so `python -m app` (and `uvicorn --loop app.main:create_event_loop`)
    uses `SelectorEventLoop` on Windows without requiring `--reload`.
  - Unified Redis access via `app/integrations/redis_client.py`
    (`create_redis_client()` and cached `get_redis_client()`), migrating
    `auth_service.py` off per-request `_open_redis()` / `aclose()` calls onto
    the shared pool and aligning `health.py` (`_check_redis()`) with the same
    bounded timeouts (`5.0`s connect, `2.0`s socket) and `0.25`s Happy Eyeballs
    dual-stack fallback.
  - Synced `.env.example`, `backend/.env.example`,
    `docs/guides/postgresql-redis-docker-setup.md`,
    `docs/guides/phase-2.12-rate-limiting.md`, and
    `docs/guides/windows-uvicorn-redis-troubleshooting.md`.
- Added and updated focused unit and integration tests for token claims,
  repository stale-session queries, service issuance/resumption/renewal/cleanup,
  dependencies, API routes, conversation scoping, startup/shutdown wiring,
  Windows selector-loop selection, and unified Redis/health client behavior.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`
- `.env.example`
- `backend/.env.example`
- `docs/guides/postgresql-redis-docker-setup.md`
- `docs/guides/phase-2.12-rate-limiting.md`
- `docs/guides/windows-uvicorn-redis-troubleshooting.md`
- `backend/app/__main__.py`
- `backend/app/core/security.py`
- `backend/app/schemas/auth.py`
- `backend/app/database/repositories/conversation_repository.py`
- `backend/app/integrations/redis_client.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/conversation_service.py`
- `backend/app/api/dependencies.py`
- `backend/app/api/v1/auth.py`
- `backend/app/api/v1/conversations.py`
- `backend/app/api/v1/health.py`
- `backend/app/main.py`
- `backend/tests/unit/test_security.py`
- `backend/tests/unit/test_repositories.py`
- `backend/tests/unit/test_conversation_service.py`
- `backend/tests/unit/test_auth_dependencies.py`
- `backend/tests/unit/test_auth_service.py`
- `backend/tests/unit/test_redis_client.py`
- `backend/tests/integration/test_auth_api.py`
- `backend/tests/integration/test_conversations_api.py`
- `backend/tests/integration/test_health.py`
- `backend/tests/integration/test_main.py`

Verification:

- Full backend suite on 2026-11-29 (IST): `148 passed in 10.05s` (mocked DB and
  Redis; executed outside sandbox because Windows sandbox restricts asyncio
  loopback `socketpair()`).
- `ruff check backend/app backend/tests`: passed (`All checks passed!`).
- `mypy --config-file backend/pyproject.toml backend/app`: passed (`Success: no
  issues found in 44 source files`).
- `python -m compileall -q backend/app backend/tests`: passed.
- `python -m app --help` and `uvicorn.config.Config('app.main:app', loop='app.main:create_event_loop').get_loop_factory()`:
  passed.
- `git diff --check`: passed.
- Earlier 2026-11-28 live run hit HTTP 503 on `POST /api/v1/auth/session_token`,
  subsequently diagnosed in `docs/guides/windows-uvicorn-redis-troubleshooting.md`
  as Redis `localhost` IPv6 fallback timing out against the 2.0s connect timeout.
- Live Docker PostgreSQL 16 and Redis 7 verification passed on 2026-11-29 (IST):
  - `docker compose ps` showed `sdk-postgres-1` and `sdk-redis-1` healthy,
    `redis-cli ping` returned `PONG`, and `alembic current` reported
    `20261116_02 (head)`.
  - Starting the backend without `--reload` via `python -m app` on Windows
    started cleanly with no `ProactorEventLoop` error and returned `200`
    (`{"status": "ok"}`) from `GET /api/v1/health`.
  - `POST /api/v1/auth/login` returned `200`; anonymous session issuance
    (`200`), conversation creation (`201`), history read (`200`), refresh
    (`200`), idempotent end (`204`, `204`), revoked read/refresh rejection
    (`401`, `401`), and immediate PostgreSQL conversation deletion all passed.
  - Host-authenticated session issuance (`200`), refresh (`200`), session end
    (`204`) with rejected read/refresh (`401`, `401`) and preserved PostgreSQL
    conversation, conversation-scoped resumption (`200`), `POST /conversations`
    block on resumed tokens (`403`), cross-user isolation (`404`), and
    platform-user issuance/resumption (`200`) all passed.
  - `cleanup_expired_anonymous_sessions` deleted expired anonymous conversation
    records from live PostgreSQL and removed their expiry index entry from Redis.
  - Starting the backend with `REDIS_URL=redis://localhost:6379/0` on Windows
    completed health (`200`), `POST /api/v1/auth/session_token` (`200`), and
    `DELETE /api/v1/auth/session` (`204`) in `2.57s` without returning `503`.

Remaining work:

- None for Phase 2.13.

Blockers: None.

Next action: Phase 3.1 implementation is tracked in the P3.1 entry below.

### P3.1 — AI provider adapter

Status: Complete

Phase: 3.1 AI provider adapter

Last updated: 2026-12-01 (IST)

Completed work:

- Defined the typed `LLMProvider` async contract and normalized chat message
  roles in `app/integrations/ai_provider.py`.
- Implemented adapters for OpenAI, Gemini, Anthropic, and OpenRouter. OpenRouter
  uses its documented OpenAI-compatible endpoint through the async OpenAI SDK.
- Read each provider's key and model from `Settings`; missing or placeholder
  configuration raises a safe configuration error.
- Normalized system instructions and conversation history for provider request
  formats; exposed async client cleanup on each adapter.
- Wrapped SDK request failures without preserving SDK error details that might
  expose credentials, and added mocked tests using fake keys.

Files changed:

- `AGENTS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`
- `backend/app/integrations/ai_provider.py`
- `backend/app/integrations/openai_provider.py`
- `backend/app/integrations/gemini_provider.py`
- `backend/app/integrations/anthropic_provider.py`
- `backend/app/integrations/openrouter_provider.py`
- `backend/tests/unit/test_ai_provider.py`

Verification:

- Focused provider tests: `7 passed` (all SDK clients mocked; no live provider
  calls).
- Full backend suite: `155 passed` on 2026-12-01 (IST), including the seven new
  provider tests. The first sandboxed attempt hit a Windows temp-directory
  permission error; the approved rerun passed.
- Backend Ruff (`ruff check app tests`): passed.
- Backend mypy (`mypy --config-file pyproject.toml app`): passed with no issues
  in 45 source files.
- No Docker services or live provider calls were used in this sub-phase.
- Node.js/npm were not needed for this backend-only phase.

Remaining work:

- None for Phase 3.1.

Blockers: None.

Next action: Phase 3.2 implementation is complete; see the P3.2 entry below.

### P3.2 — LLM service

Status: Complete

Phase: 3.2 LLM service

Last updated: 2026-12-03 (IST)

Completed work:

- User approved implementation of Phase 3.2.
- Implemented `LLMService` around the injected `LLMProvider` contract. It
  normalizes system/history messages, composes bot instructions with grounding
  rules, JSON-quotes retrieved context as untrusted reference data, and enforces
  the decided 6,000-character context bound.
- Added a no-match grounding instruction that still permits natural greetings
  and conversation while preventing unsupported factual claims.
- Normalizes unexpected provider exceptions to the safe `AIProviderError` and
  maps that exception to HTTP 502 `AI_PROVIDER_ERROR` without exposing details.
- Added async client cleanup delegation and focused mocked tests.

Files changed:

- `docs/agent-context/STATUS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `backend/app/integrations/ai_provider.py`
- `backend/app/core/errors.py`
- `backend/app/services/llm_service.py`
- `backend/tests/unit/test_llm_service.py`

Verification:

- Focused LLM service and Phase 3.1 provider regression tests (`tests/unit/test_llm_service.py tests/unit/test_ai_provider.py`): `13 passed in 4.68s`.
- Full backend suite (`pytest -p no:cacheprovider -q`): `161 passed in 5.45s`.
- Backend Ruff (`ruff check app tests`): passed.
- Backend mypy (`mypy --config-file pyproject.toml app`): passed with no issues
  in 46 source files.
- Live Docker PostgreSQL 16, Redis 7, and FastAPI smoke flow (2026-12-03):
  `GET /api/v1/health` (`200`), `AIProviderError` 502 handler registration,
  `POST /api/v1/auth/session_token`, `POST /api/v1/conversations`,
  `GET /api/v1/conversations/{id}/messages`,
  `POST /api/v1/auth/session_token/refresh`, `DELETE /api/v1/auth/session`
  (`204`), and revoked-token rejection (`401`) all passed.
- No provider key/model pair is configured for any adapter in `.env`, so no
  live LLM API call was made.

Remaining work:

- None for Phase 3.2 implementation.

Blockers: None for Phase 3.2 (no live LLM provider credentials are configured).

Next action: Wait for separate user approval before starting Phase 3.3.

### PLAN-ANON-SESSION-001 — Anonymous external-session lifecycle

Status: In progress

Phase: Cross-phase security design for 2.4, 2.9, 2.11, 2.13, 3.4, 4, 5, and 7

Last updated: 2026-11-28 (IST)

Completed work:

- Recorded the user-approved anonymous external-session policy in the master
  plan and durable decisions.
- Defined server-generated, Redis-backed anonymous session IDs; explicit
  idempotent revocation; automatic expiry; and conversation authorization
  scoped to the active bot and session.
- Implemented signed anonymous session issuance and Redis revocation, including
  deleting an explicitly ended session's messages and conversations in Phase
  2.11.
- Implemented active-session token refresh (`POST /api/v1/auth/session_token/refresh`)
  and automatic cleanup of abandoned expired anonymous conversations and
  messages in Phase 2.13.
- Kept registered platform users and authenticated host-application users out
  of this anonymous-session rule.
- Added `Conversation.external_session_id` in the Phase 2.3 schema;
  `external_user_id` remains for trusted host identities.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/STATUS.md`
- `backend/app/api/dependencies.py`
- `backend/app/api/v1/auth.py`
- `backend/app/database/repositories/conversation_repository.py`
- `backend/app/database/repositories/message_repository.py`
- `backend/app/main.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/conversation_service.py`
- `backend/tests/unit/test_repositories.py`
- `backend/tests/unit/test_conversation_service.py`
- `backend/tests/unit/test_auth_service.py`
- `backend/tests/integration/test_auth_api.py`

Verification:

- Full backend suite: 144 passed; explicit anonymous deletion, session refresh,
  expiry cleanup, and authenticated conversation preservation are covered with
  mocked DB/Redis.
- Earlier Phase 2.11 live API smoke check confirmed anonymous end deletion,
  repeated end returning 204, and revoked-token rejection.
- `git diff --check` passed.

Remaining work:

- Add SDK and browser coverage for anonymous end-chat behavior in Phase 7.

Blockers: SDK/browser integration remains for Phase 7.

Next action: Continue the remaining lifecycle work only in its approved later
phase; do not start another phase without user approval.

### CTX-TEST-001 — Universal per-sub-phase mock testing rule

Status: Complete

Phase: Shared agent workflow

Last updated: 2026-11-04 (IST)

Completed work:

- Required agents to add or update focused automated behavior tests after each
  approved implementation phase or sub-phase and run them before marking the
  work complete.
- Required mocks or fakes for external services where appropriate, fake
  credentials, and status tracking when tests cannot run.
- Connected Codex, Claude, Gemini/Antigravity, and Copilot entry points to the
  shared rule in `AGENTS.md` and `docs/agent-context/WORKFLOW.md`.

Files changed:

- `AGENTS.md`
- `docs/agent-context/WORKFLOW.md`
- `CLAUDE.md`
- `GEMINI.md`
- `.agents/rules/00-repository-context.md`
- `.agents/skills/repository-context/SKILL.md`
- `.github/copilot-instructions.md`
- `.github/instructions/backend.instructions.md`
- `.github/instructions/sdk.instructions.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed the shared mock-testing rule and the supported agent entry-point
  references with `rg`.
- The Phase 2.1 and 2.2 focused tests pass: 5 settings tests and 9 logging
  tests; the full backend suite reports 14 passed.
- `git diff --check` passed.

Remaining work:

- Apply the rule to future approved implementation sub-phases.

Blockers: None.

Next action: Use this rule for the next approved implementation sub-phase.

### PLAN-KB-MVP-001 — Include bot-scoped knowledge bases in the MVP

Status: Implementation and live PostgreSQL verification complete; hosted backend CI passed

Phase: MVP scope / Phase 3.3 Knowledge-base ingestion and retrieval

Last updated: 2026-12-09 (IST)

Completed work:

- Recorded the decision that the MVP includes an operator-managed knowledge
  base for each bot and uses relevant bot-scoped content in chat responses.
- Added a Phase 3.3 planning gate for the operator workflow, formats, embedding
  model/provider, storage/index, retrieval, and document lifecycle decisions.
- Added planned knowledge-base testing and isolation criteria to the master
  plan.
- Completed and recorded the approved Phase 3.3 technical design (`2026-11-29`):
  protected operator HTTP API + thin local CLI (`python -m app.kb`),
  PostgreSQL `pgvector` storage (`pgvector/pgvector:pg16`),
  `EmbeddingProvider` (`openai`, `gemini`, and open-source
  `Qwen/Qwen3-Embedding-0.6B` via `qwen3_local` or `openai_compatible` at
  `Vector(1024)`), `.txt`/`.md`/`.pdf`/`.json` ingestion and size limits,
  structure-aware chunking, cosine similarity retrieval, LLM grounding on
  no-match, and transactional update/delete/reindex semantics.
- Implemented Phase 3.3 (`2026-12-03`, user-approved):
  - Updated `docker-compose.yml` to `pgvector/pgvector:pg16`, added `pgvector`
    and `pypdf` runtime dependencies (plus optional `[local-embeddings]` extra),
    installed `pgvector` and `pypdf` into the repository `venv`, and added KB
    and embedding settings to `Settings` and both `.env.example` files.
  - Added `KnowledgeDocument` and `KnowledgeChunk` (`Vector(1024)` + cosine HNSW
    index) models, `backend/app/schemas/knowledge.py`, Alembic migration
    `20261203_03_add_knowledge_base_tables.py`, and `KnowledgeRepository`
    (with `hnsw.iterative_scan` and strict `bot_id` filtering).
  - Implemented `EmbeddingProvider` (`OpenAIEmbeddingProvider`,
    `GeminiEmbeddingProvider`, `OpenAICompatibleEmbeddingProvider`, and
    `Qwen3LocalEmbeddingProvider`) standardized on 1024 dimensions with Qwen3
    query instruction framing and safe error handling.
  - Implemented `.txt`, `.md`, `.pdf` (`pypdf`), and `.json` validation and
    structure-aware chunking in `app/services/knowledge_chunking.py`.
  - Implemented `KnowledgeService`, `get_operator_user`, protected HTTP routes
    (`/api/v1/bots/{bot_id}/knowledge/...`), and `python -m app.kb` CLI.
  - Added focused unit and integration tests for embedding providers,
    chunking/validation, service/repository/CLI behavior, and operator API
    isolation; updated `test_database.py` and `test_config.py`.
  - Corrected malformed `AsyncMock`/`SimpleNamespace` nesting in the
    embedding-provider dimension-validation test.
  - Resolved the five CI Mypy errors by removing an obsolete `type: ignore`
    and explicitly typing the repository's selected result rows.
  - Fixed two backend test failures involving the fake document's `chunk_count`
    and a SQLAlchemy-version-specific bind parameter name.

Files changed:

- `docker-compose.yml`
- `backend/pyproject.toml`
- `requirements.txt`
- `.env.example`
- `backend/.env.example`
- `backend/app/core/config.py`
- `backend/app/models/__init__.py`
- `backend/app/models/bot.py`
- `backend/app/models/knowledge.py`
- `backend/app/schemas/knowledge.py`
- `backend/app/migrations/versions/20261203_03_add_knowledge_base_tables.py`
- `backend/app/database/repositories/knowledge_repository.py`
- `backend/app/integrations/embedding_provider.py`
- `backend/app/services/knowledge_chunking.py`
- `backend/app/services/knowledge_service.py`
- `backend/app/api/dependencies.py`
- `backend/app/api/router.py`
- `backend/app/api/v1/knowledge.py`
- `backend/app/kb.py`
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_database.py`
- `backend/tests/unit/test_embedding_provider.py`
- `backend/tests/unit/test_knowledge_chunking.py`
- `backend/tests/unit/test_knowledge_service.py`
- `backend/tests/integration/test_knowledge_api.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Installed `pgvector` (0.5.1) and `pypdf` (7.2.0) into `venv`; `pip check`
  passed (`No broken requirements found`).
- CI Ruff command, `ruff check app tests`: passed.
- Mypy 1.20.2, `mypy --no-incremental app`: passed with no issues in 54 source
  files. The temporary Python 3.12 environment used Mypy's source distribution
  because Windows Application Control blocked the compiled wheel.
- Backend test suite, `pytest -q`: 186 passed.
- `git diff --check`: passed.
- The supplied GitHub run screenshot showed the SDK job passing and the backend
  Mypy job failing with the five errors now fixed; the hosted workflow has not
  been rerun against these changes.
- Re-verified locally on 2026-12-05 (non-Docker automated checks): focused Phase
  3.3 tests (`35 passed in 4.45s`), full backend suite (`186 passed in 7.17s`),
  `ruff check app tests` (`All checks passed!`),
  `mypy --config-file pyproject.toml app` (`54` source files, no issues),
  `compileall -q app tests`, `python -m app.kb --help`, and `git diff --check`
  all passed.
- Live Docker verification on 2026-12-05: `docker compose up -d postgres redis`
  started `pgvector/pgvector:pg16` and Redis 7; both reported healthy.
  `alembic upgrade head` applied `20261203_03`, and `alembic current` reported
  `20261203_03 (head)`. PostgreSQL reported pgvector 0.8.7, both knowledge-base
  tables, and `ix_knowledge_chunks_embedding_hnsw`.
- A live `KnowledgeRepository.search_similar_chunks` check returned only each
  of two bots' own temporary chunks. PostgreSQL `EXPLAIN` selected the HNSW
  index. Fixture rows were rolled back; no embedding API was called.
- PostgreSQL emitted a collation-version mismatch warning for the existing
  database volume (created with 2.41; current OS provides 2.36). The database
  setting was left unchanged; migration and retrieval checks passed.
- GitHub Actions [CI run 47823819386](https://github.com/Nikul0602/chatbot_sdk/actions/runs/47823819386)
  on pushed commit `a2c83cbd7ceaab5ea3b10db94cae98d49eba02e0`
  (2026-12-07) passed the backend dependency install, Ruff, mypy, and tests.
  The overall workflow failed because the SDK Tests step failed; the SDK Build
  step was skipped. This run is later than the Phase 3.3 implementation and
  corrections recorded above.
- The later [CI run 47997087433](https://github.com/Nikul0602/chatbot_sdk/actions/runs/47997087433)
  on commit `3d473b8a070b25a3dbcad21d5ea57fb02dce1d7b`
  (2026-12-08) passed both backend and SDK jobs, including backend Ruff, mypy,
  and tests plus SDK tests and build.
- The consolidated knowledge/chat HTTP acceptance flow also passed on
  2026-12-09 with real PostgreSQL/pgvector and Redis and mocked AI boundaries;
  ingestion/update/reindex/delete and strict cross-bot retrieval were verified.

Remaining work:

- None for Phase 3.3 implementation, focused checks, live PostgreSQL retrieval,
  hosted backend CI, or the consolidated Phase 3 acceptance gate. The combined
  Phase 3/4 live run passed on 2026-12-09; see `P4.4-SDK-CHATBOT-CLIENT-001`.

Blockers: None for this knowledge-base task. The latest backend CI job passes;
the earlier SDK failure is also resolved by passing SDK checks. The consolidated
Phase 3 live-stack test passed on 2026-12-09. Knowledge-base audit findings
are recorded separately in the implementation audit.

Next action: Await the next approved task. Phase 3.3 and the consolidated
live knowledge/chat acceptance gate are verified; audit work remains separate.

### P3.4-CHAT-001 — Implement chat orchestration service

Status: Complete

Phase: 3.4 Chat service (orchestrator)

Last updated: 2026-12-09 (IST)

Completed work:

- Validates that the SDK session remains active and the requested conversation
  belongs to the token's bot and verified actor or anonymous session.
- Applies the shared session and installation request limits after access
  validation and before writing messages or calling providers.
- Persists the user message and loads full history, retrieves relevant content
  from the current bot's knowledge base, and invokes the injected `LLMService`
  with the history, bot system prompt, and bounded retrieved context.
- Persists the assistant response and returns both message records. Provider
  selection remains at the backend call site through the injected service.

Files changed:

- `backend/app/services/chat_service.py`
- `backend/app/services/conversation_service.py`
- `backend/tests/unit/test_chat_service.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Focused chat and conversation service tests: 17 passed.
- Full backend suite: 193 passed.
- `ruff check app tests`: passed; Ruff formatting check passed for all three
  changed Python files. The repository-wide formatting check reports existing
  formatting differences in eight untouched files.
- Mypy (`--no-incremental --config-file pyproject.toml app`): passed with no
  issues in 55 source files.
- Backend compilation, root-venv `pip check`, and `git diff --check`: passed.
- Tests used mocked embedding/LLM services; no live provider calls were made.
- At implementation time the consolidated Phase 3 live test was deferred.
  It passed on 2026-12-09 in the combined Phase 1–4 acceptance run.

Remaining work:

- None for Phase 3.4 implementation.

Blockers: None.

Next action: Await the next approved task. Consolidated Docker knowledge/chat
acceptance passed on 2026-12-09; see the Phase 1–4 verification report.

### P3.5-CHAT-ROUTE-001 — Add chat message API route

Status: Implemented; Phase 3.5 correction complete; downstream test hardening pending

Phase: 3.5 Chat route

Last updated: 2026-12-09 (IST)

Completed work:

- Added `POST /api/v1/conversations/{conversation_id}/messages`, wired to
  `ChatService` with active session claims and the existing 4,000-character
  request schema.
- Mapped conversation, session, rate-limit, and provider failures to the
  platform's normalized safe HTTP error responses; preserved `Retry-After`.
- Selected `OpenAIProvider` at the backend call site and closed its client at
  request teardown. No runtime provider-selection setting was added.
- Registered the route and added mocked API coverage for the success response,
  invalid payloads, safe service errors, and provider cleanup.
- Reviewed the route and chat-service boundary and confirmed that the original
  dependency eagerly constructed `OpenAIProvider` before session, ownership,
  and rate-limit checks. Replaced it with a lazy provider wrapper: settings and
  the OpenAI client are created only when `LLMService.generate_response()` is
  reached, after those checks and knowledge retrieval. Request teardown closes
  the provider only if it was initialized.
- Added route regression tests proving conversation-not-found (404) and
  rate-limited (429) requests do not load provider settings, plus a lifecycle
  test proving successful generation initializes once and teardown closes the
  provider.
- Confirmed the original 1-character minimum accepted whitespace-only content.
  Phase 3.6 now rejects blank content and tests the 4000-character valid and
  4001-character invalid boundaries.
- Confirmed the current chat API tests replace the route's auth and service
  dependencies together, and the chat-service tests lack knowledge-retrieval
  `AIProviderError` coverage. Recorded route-to-service coverage under Phase
  7.2 and retrieval failure coverage under Phase 7.1.

Files changed:

- `docs/agent-context/STATUS.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `backend/app/api/v1/chat.py`
- `backend/app/api/router.py`
- `backend/tests/integration/test_chat_api.py`

Verification:

- Focused route and chat-service tests: 18 passed.
- Latest focused chat API tests: 13 passed using the root `venv`.
- Latest full backend suite: 206 passed using the root `venv`.
- `ruff check app tests`: passed; changed route files pass Ruff formatting.
- Mypy (`--no-incremental --config-file pyproject.toml app`): passed with no
  issues in 56 source files.
- Ruff format check, root-venv mypy, and `git diff --check`: passed after the
  provider-initialization change.
- Initial provider and database interactions were mocked; the consolidated
  live-stack test was deferred. The real-database HTTP flow passed on 2026-12-09.
- No live provider or Docker/database test was run.

Remaining work:

- Add a real route-to-`ChatService`/`LLMService` integration test with database,
  Redis, and provider SDK boundaries mocked; cover missing auth, malformed UUID,
  a valid 4000-character message, and a 4001-character 422 under Phase 7.2.
- Under Phase 7.1, verify knowledge-retrieval `AIProviderError` stops before
  LLM generation and assistant-message persistence.

Blockers: None.

Next action: Complete the remaining Phase 7.1/7.2 hardening when approved.
The consolidated Docker/live-database chat flow passed on 2026-12-09.

### P3.6-MESSAGE-LIMITS-001 — Validate chat content and request body size

Status: Complete

Phase: 3.6 Message length & body size limits

Last updated: 2026-12-09 (IST)

Completed work:

- User approved Phase 3.6 implementation.
- Confirmed the existing `SendMessageRequest` maximum length is 4000 characters.
- Selected a route-scoped 64 KiB ASGI middleware limit for chat-message POST
  requests so valid messages fit while larger knowledge-document uploads remain
  governed by their existing 5 MiB document limit.
- Added a Pydantic field validator rejecting whitespace-only message content
  without trimming valid messages.
- Added an ASGI request-body limit that rejects oversized chat-message POSTs
  before FastAPI parses the body. It checks declared content length and streamed
  chunks, returns the normalized 413 error, and leaves other paths unaffected.
- Added API and middleware tests for blank content, the 4000-character valid
  boundary, oversized declared and streamed bodies, normalized errors, request
  IDs, and non-chat request bodies.
- Recorded user-selected follow-up scope: generalize
  `ChatRequestBodySizeLimitMiddleware` into a path-aware JSON body limiter
  (capping `/api/v1/auth/*`, `POST /api/v1/conversations`, and other non-upload
  JSON routes while keeping `/knowledge/documents` governed by
  `kb_max_document_bytes`) under Phase 7.5, and add exact `65,536` / `65,537`
  byte-boundary and `Access-Control-Allow-Origin` on `413` assertions in
  `test_main.py` under Phase 7.2.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`
- `backend/app/schemas/chat.py`
- `backend/app/core/middleware.py`
- `backend/app/main.py`
- `backend/tests/integration/test_chat_api.py`
- `backend/tests/integration/test_main.py`

Verification:

- Focused chat API and application middleware tests: 27 passed using the root
  `venv`.
- Full backend suite: 212 passed using the root `venv`.
- Ruff checks and format check passed for all changed Python files.
- Mypy (`--no-incremental --config-file pyproject.toml app`): passed with no
  issues in 56 source files.
- `git diff --check`: passed.
- Manual TestClient boundary check (not a committed regression test): an
  authorized 65,536-byte chat body passed the middleware and reached schema
  validation (422); a 65,537-byte body returned 413. The 413 included the
  configured `Access-Control-Allow-Origin` and `X-Request-ID` headers. The
  original mocked suite lacks explicit assertions for those exact boundary and
  CORS cases; the opt-in live runner added on 2026-12-09 now asserts them.
- No live provider call or consolidated Docker/live-database test was made, per
  the user's direction at implementation time. Docker Compose inspection showed no test
  containers running; no services were left running.
- Consolidated Phase 3/4 acceptance passed on 2026-12-09: the running Docker
  HTTP backend retrieved bot-scoped knowledge from real pgvector, persisted
  user/assistant pairs, and returned history. Explicit live assertions passed
  for 4000 Unicode characters, 4001-character/blank rejection, 65,536-byte
  acceptance, 65,537-byte rejection, CORS and request IDs on 413, and sanitized
  provider failures. AI boundaries used test doubles; see the verification report.

Remaining work:

- None for Phase 3.6 implementation or consolidated Phase 3 live acceptance.
- Under Phase 7.5, generalize `ChatRequestBodySizeLimitMiddleware` into a
  path-aware request-body limiter covering non-upload JSON routes (such as
  `/api/v1/auth/*` and `POST /api/v1/conversations`) while leaving
  `/knowledge/documents` governed by `kb_max_document_bytes`, and update
  `test_main.py`.
- Under Phase 7.2, add exact `65,536`-byte accepted / `65,537`-byte `413`
  boundary tests and `Access-Control-Allow-Origin` on `413` assertions in
  `test_main.py`.

Blockers: None.

Next action: Complete the scheduled body-limit generalization and mocked
boundary/CORS tests in Phase 7.2/7.5 when those phases are approved.

### P4.1-SDK-API-CLIENT-001 — Implement SDK API client

Status: Implemented and CI verified; audit follow-up pending

Phase: 4.1 SDK transport (`ApiClient`)

Last updated: 2026-12-09 (IST)

Completed work:

- User approved Phase 4.1 implementation.
- Reviewed the backend endpoint contracts, session refresh behavior, SDK types,
  and Phase 4.1 acceptance criteria.
- Added `ApiClient` methods for conversation creation, sending messages, loading
  message history, and ending the current session.
- Added bearer authorization, a configurable request timeout (30-second
  default), network/timeout handling, and typed HTTP error normalization using
  the backend error code with HTTP-status fallbacks.
- Added pre-expiry session refresh using the current SDK token. Expired
  authenticated tokens use the asynchronous host token provider with bot and
  conversation context; expired anonymous sessions are not revived. Ending a
  session does not request a replacement token.
- Added mocked Vitest cases for request construction, authorization, methods,
  token refresh/provider behavior, timeouts, and error normalization.
- Installed Node.js v26.14.0 and npm 11.21.3 into the repository-root `venv`
  using its existing `nodeenv`; installed SDK dependencies without changing
  package manifests or creating a lockfile.
- Fixed strict-nullability errors in HTTP error normalization found by the
  TypeScript check.
- Moved the timeout test's rejection assertion before advancing fake timers so
  its rejection handler is attached before the abort fires.

Files changed:

- `docs/agent-context/STATUS.md`
- `sdk/src/types.ts`
- `sdk/src/transport.ts`
- `sdk/src/index.ts`
- `sdk/tests/transport.test.ts`
- `backend/app/api/dependencies.py`
- `backend/app/api/v1/auth.py`
- `backend/app/api/v1/chat.py`
- `backend/app/core/errors.py`
- `backend/app/core/security.py`
- `backend/app/schemas/common.py`
- `backend/tests/integration/test_auth_api.py`
- `backend/tests/integration/test_chat_api.py`
- `backend/tests/unit/test_security.py`
- `docs/agent-context/DECISIONS.md`

Verification:

- Earlier `npm run typecheck`: passed, including `src` and `tests` TypeScript
  files, before the current token-recovery changes.
- `npm test`: blocked at Vitest startup because Windows Application Control
  rejected `rollup.win32-x64-msvc.node`; the same block occurred on an elevated
  retry. No test cases ran.
- `npm run build`: blocked at startup by the same Windows Application Control
  rejection of `rollup.win32-x64-msvc.node`.
- `venv\Scripts\python.exe -m json.tool sdk/package.json`: passed.
- Dependency installation reported six audit vulnerabilities (3 moderate,
  1 high, 2 critical); no audit fix or dependency upgrade was applied.
- At the earlier 2026-12-07 attempt, `sdk/node_modules` was absent.
  `npm install --no-package-lock` failed with `ECONNRESET` while fetching
  `@playwright/test`, and `npm ping` failed with `ECONNRESET` for the registry
  ping endpoint after removing the placeholder proxy environment values.
  `Test-NetConnection registry.npmjs.org -Port 443` succeeded, but this did not
  restore npm registry requests.
- GitHub Actions CI run [47846877521](https://github.com/Nikul0602/chatbot_sdk/actions/runs/47846877521)
  on commit `3e9d8f51e9ef63ddaf01bce4207da6d8cc13e656` (2026-12-07) passed
  backend dependency installation, Ruff, mypy, and backend tests. The SDK
  dependency install passed, but its Tests step failed on one unhandled
  `ChatbotError: The request timed out` rejection from
  `tests/transport.test.ts`'s timeout case. Vitest reported 14 passing tests
  and one unhandled error, so the Tests step failed. The SDK Build step was
  skipped.
- The timeout test correction has not been run locally: `sdk/node_modules` is
  absent and npm registry requests fail with `ECONNRESET`. The CI run above
  predates this change.

Remaining work:

- Find an allowed way to execute the mocked Vitest suite and SDK build, then
  resolve any failures before completing Phase 4.1.
- Verify that the timeout test correction removes the unhandled rejection in
  focused Vitest and the full SDK CI suite; the SDK build is still pending.
- Review/harden two observed `ApiClient` (`sdk/src/transport.ts`) edge cases if
  needed in Phase 4/7: (1) an authenticated `401` before client-decoded `exp`
  (clock skew or early server revocation) does not fall back to `tokenProvider`
  or retry, and (2) tokens lacking a numeric `exp` claim return early in
  `ensureFreshToken()` without consulting `tokenProvider`.

Blockers: None for verification; local SDK dependencies and all checks pass.
`AUDIT-010` was tracked separately and is now resolved in its audit entry.

Next action: Run the focused timeout test, SDK suite, typecheck, and build when
dependencies are available, then confirm the correction in a new CI run after
the change is committed and pushed under separate authorization. Phase 4.1
remains incomplete until its verification passes.

### P4.2-SDK-EVENT-EMITTER-001 — Implement typed SDK event emitter

Status: Complete

Phase: 4.2 Event emitter

Last updated: 2026-12-09 (IST)

Completed work:

- Added a typed `EventEmitter` using the shared `ChatbotEventMap` for `open`,
  `close`, `message`, `conversation_created`, and `error` events.
- Added `on(event, handler)` subscriptions with idempotent unsubscribe
  functions. Repeated registrations of the same handler remain independent.
- Added focused Vitest cases for typed payloads, payload-free events,
  unsubscribe behavior, and duplicate subscriptions.
- Phase 4.4 adds `removeAllListeners()` for client destruction and protects
  newer subscriptions from old unsubscribe functions after listener removal.
  Its Node smoke check passed initially; the Vitest regression also passed
  in the complete local SDK run on 2026-12-09.
- Added `npm run typecheck` to the `sdk` job in `.github/workflows/ci.yml` so
  hosted CI typechecks both `sdk/src` and `sdk/tests`.

Files changed:

- `sdk/src/event_emitter.ts`
- `sdk/tests/event_emitter.test.ts`
- `.github/workflows/ci.yml`
- `docs/agent-context/STATUS.md`

Verification:

- Node.js TypeScript-stripping smoke check for event dispatch, event isolation,
  and idempotent unsubscribe: passed.
- `git diff --check`: passed.
- GitHub Actions run [47846877521](https://github.com/Nikul0602/chatbot_sdk/actions/runs/47846877521)
  on commit `3e9d8f5` ran the EventEmitter suite: all 5 EventEmitter tests
  passed. The overall SDK Tests step failed due to the unhandled timeout
  rejection in `tests/transport.test.ts`; the SDK Build step was skipped.
- Locally, Vitest and TypeScript typecheck were not run because SDK dependencies
  are absent and npm registry access fails with `ECONNRESET`.

Remaining work:

- Run the focused Vitest suite and SDK typecheck when npm dependencies are
  available; resolve the transport timeout unhandled rejection and rerun CI so
  the whole SDK suite and build complete successfully.

Blockers: npm registry requests fail locally with `ECONNRESET`, preventing
local SDK dependency installation and focused automated checks. The remote
CI run exposed an unhandled timeout rejection in the existing transport test.

Next action: Await the next approved task; Phase 4 automated/live checks pass.

### P4.3-SDK-CONVERSATION-STORE-001 — Implement SDK conversation store

Status: Complete; local SDK typecheck, 79 tests, and builds verified

Phase: 4.3 Conversation store

Last updated: 2026-12-09 (IST)

Completed work:

- User approved Phase 4.3 implementation.
- Reviewed persistence, authenticated actor scoping, anonymous cleanup, and
  current SDK types and event conventions.
- Added `ConversationStore` with in-memory messages, conversation switching,
  history replacement, message append, and change subscriptions with idempotent
  unsubscribe functions. Input and output message copies prevent callers or
  subscribers from mutating the stored state.
- Added authenticated conversation ID persistence/restore scoped by API
  endpoint, bot, actor kind, and actor ID. Explicit authenticated IDs override
  saved hints; the backend must authorize every use of a restored ID. Messages
  and credentials are never persisted.
- Anonymous stores never access browser storage and start without a saved ID.
  `clearSession()` clears messages and the local conversation reference; for
  authenticated stores it also removes that scope's saved ID without deleting
  backend history. Phase 4.4 adds an explicit `preserveConversation` option to
  clear visit memory while retaining an authenticated resumption hint, with a
  regression case. Phase 4.4 now wires expiry/rejection/end outcomes to the store.
- Added optional storage injection and safe in-memory fallback when browser
  storage is missing, disabled, full, or blocked.
- Added focused Vitest cases for persistence isolation, explicit IDs, anonymous
  state, clearing, browser/storage failures, history changes, notifications,
  input/output mutation protection, and invalid actor scopes.
- Corrected the invalid-actor negative-test fixture to use
  `as unknown as ConversationStoreOptions`, explicitly marking the intentionally
  invalid input while preserving the production type and runtime validation.

Files changed:

- `docs/agent-context/STATUS.md`
- `sdk/src/conversation_store.ts`
- `sdk/tests/conversation_store.test.ts`

Verification:

- Eleven focused automated Node test-runner checks using native TypeScript
  stripping passed against the implementation: persistence/restore, backend/
  bot/actor isolation, endpoint normalization and explicit-ID override,
  anonymous temporary state, scoped clearing, history/append/switching,
  defensive snapshots, subscriptions/unsubscribe, missing/blocked/disabled
  browser storage, storage operation failures, and invalid scopes.
- Node strip-types syntax checks passed for the store and new Vitest file.
- `npm install --offline --no-package-lock --ignore-scripts --no-audit
  --no-fund --logs-max=0`: failed with `ENOTCACHED` for `@playwright/test`.
  Online installation outside the sandbox also failed with `ECONNRESET`.
  Package manifests and lockfiles were not changed.
- `npm test -- tests/conversation_store.test.ts`: could not start because
  `vitest` is unavailable; no Vitest cases ran. Typecheck and build could not
  be run without SDK dependencies. Node checks do not replace those checks.
- `git diff --check`: passed. No external APIs or live services were called.
- Hosted [CI run 48294617842](https://github.com/Nikul0602/chatbot_sdk/actions/runs/48294617842)
  on current commit `51f370e31277614022ec42f8f273904d54dedf36` (2026-12-09)
  passed backend checks and SDK dependency installation. SDK typecheck failed
  with TS2352 at `tests/conversation_store.test.ts:189`: the deliberately mixed/
  missing actor fixture cannot be cast directly to `ConversationStoreOptions`.
  The fixture needs an explicit `unknown` intermediate cast. SDK Tests and
  Build were skipped; this is not an observed runtime failure of the store.
- After the cast correction, Node strip-types syntax checking and all three
  invalid-actor runtime checks passed, as did `git diff --check`.
  `npm run typecheck` could not start locally because `tsc` is unavailable
  without SDK dependencies; the corrected Vitest/typecheck/build still need
  observed results. The hosted failure above predates this correction.
- Local verification on 2026-12-09 now passes with the existing installed SDK
  dependencies: TypeScript `tsc --noEmit`, all 79 Vitest tests (26 store,
  29 client, 18 transport, 6 emitter), and CJS/ESM/declaration builds. Commands
  used the Node executable in the root `venv/Scripts`; no dependency install
  or manifest changes were needed. The fixture correction and authenticated
  preservation/client integration are covered by this passing suite.

Remaining work:

- None for Phase 4.3 implementation or automated verification.

Blockers: None. The recorded hosted failure predates the passing local checks.

Next action: Await the next approved task. Consolidated Docker acceptance also
passed under Phase 4.4; no commit or push is authorized.

### P4.4-SDK-CHATBOT-CLIENT-001 — Implement headless Chatbot client

Status: Complete; automated SDK checks and consolidated Phase 1–4 live acceptance passed

Phase: 4.4 Headless Chatbot client

Last updated: 2026-12-09 (IST)

Completed work:

- User approved proceeding to Phase 4.4 while local SDK verification remains
  pending for Phase 4.3.
- Reviewed backend conversation-scoped tokens, authenticated resumption,
  anonymous expiry/end rules, and transport/store/emitter integration.
- Added the headless `Chatbot` class with typed event subscriptions, read-only
  conversation/message snapshots, initialization, message validation/send,
  conversation reset, explicit end, and idempotent destruction.
- Initialization restores authenticated conversation hints using token actor
  claims, obtains a fresh host token, and loads server-authorized history.
  Authenticated clients require the host token provider. Replacement hints
  must match bot, actor, and requested conversation scope. Browser-supplied
  external-user options never establish the actor.
- Serialized initialization/send/reset operations, avoided optimistic message
  writes, preserved state on transient request failures, and ignored results
  arriving after end/destroy. Reset obtains an unbound authenticated token
  before creating a new conversation and clears prior messages after success.
- Anonymous expiry timers re-read the current token expiry so pre-expiry
  refresh keeps an active session alive. Expiry and terminal session rejection
  clear anonymous state; End chat issues DELETE without renewal, clears local
  state even on network failure, and prevents further use of the client.
- Authenticated end/destroy clear visit memory while preserving the local
  conversation hint for future backend-authorized resumption. A missing or
  inaccessible conversation is forgotten instead of silently creating another.
- Added listener removal and protected completed message sends from subscriber
  exceptions. Destroy removes timers/listeners and clears local state; it does
  not issue a server request.
- Added focused Vitest lifecycle tests and store/emitter cleanup regressions.
  Phase 4 used `sdk/src/client.ts` directly. [Phase 6.1](#p61-sdk-exports-001--export-the-public-sdk-api)
  later exposed the class at the package root.
- User authorized consolidated Phase 1–4 live verification on 2026-12-09.
  Added opt-in backend/SDK acceptance runners and a reproduction guide, ran
  automated and live checks successfully, and removed disposable test resources.

Files changed:

- `docs/agent-context/STATUS.md`
- `sdk/src/client.ts`
- `sdk/tests/client.test.ts`
- `sdk/src/transport.ts`
- `sdk/src/conversation_store.ts`
- `sdk/tests/conversation_store.test.ts`
- `sdk/src/event_emitter.ts`
- `sdk/tests/event_emitter.test.ts`
- `backend/tests/live/phase_1_to_4.py`
- `sdk/tests/live/phase_4.mjs`
- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/reports/PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md`

Verification:

- Native TypeScript-strip syntax checks passed for all seven affected SDK
  source/test files. Node resolver hooks handled the existing extensionless
  imports when executing source without a bundler.
- Initial focused Node test-runner checks: 18 passed, 2 failed on reset history
  when a mock returned the same conversation ID. Reset was corrected to clear
  history explicitly after successful creation, with a Vitest regression added.
- Six follow-up Node checks passed: queued Unicode sends/reset, authenticated
  reset scope, late send after end, authenticated hint preservation, malformed
  replacement values, and destroyed-client rejection. Earlier passing checks
  also covered resumption, failure preservation, anonymous expiry/refresh,
  session rejection, late history/host tokens, and listener cleanup.
- `npm test -- tests/client.test.ts tests/conversation_store.test.ts
  tests/event_emitter.test.ts`: could not start because `vitest` is unavailable;
  no Vitest cases ran. Typecheck/build remain unavailable without dependencies;
  the earlier online install failed with `ECONNRESET` outside the sandbox.
- `git diff --check`: passed. API responses and host token providers were
  mocked; no live AI-provider calls or Docker acceptance run occurred.
- Hosted [CI run 48294617842](https://github.com/Nikul0602/chatbot_sdk/actions/runs/48294617842)
  on `51f370e` includes this client implementation but fails SDK typecheck on
  the ConversationStore negative-test cast tracked under Phase 4.3. SDK Tests
  and Build were skipped, so the client Vitest suite has not yet run in CI.
- Local verification on 2026-12-09 passes: SDK `tsc --noEmit`, all 79 Vitest
  tests (including all 29 headless-client tests), and CJS/ESM/declaration builds.
  The consolidated live checks used a disposable PostgreSQL
  database, a dedicated Redis container, and an HTTP backend in a temporary
  Python Linux container. Windows Application Control blocks Psycopg even
  outside the sandbox; it does not block the observed local SDK checks.
- Consolidated acceptance on 2026-12-09 passed all ten backend and six SDK
  groups using the new opt-in runners. Real services covered fresh migrations,
  idempotent bootstrap, health/CORS/request IDs, operator and installation
  authentication, bot/actor isolation, knowledge ingestion/update/reindex/delete,
  pgvector retrieval, grounded chat/history persistence, sanitized failures,
  message/body limits, refresh/resumption/revocation, anonymous deletion/expiry
  cleanup, concurrent Redis Lua limits and the installation cap. SDK source
  created/reset conversations, exchanged queued Unicode messages, emitted events,
  renewed a short-lived signed token, restored authenticated history with fresh
  host authorization, handled typed errors/revocation and destroyed clients.
- The first SDK live run stopped on a runner assertion expecting
  `SESSION_INACTIVE` from an explicitly ended local client. Existing client
  behavior correctly returns `UNAUTHORIZED`; server revocation returns
  `SESSION_INACTIVE`. The runner was corrected, rebuilt, and all six groups
  passed. No production source changes were needed.
- Full Linux backend suite: 213 passed in 14.46s; Linux Ruff, mypy (56 source
  files), and `pip check` passed. All three migrations applied to an empty
  disposable database, reaching `20261203_03 (head)`.
- Existing application DB read-only checks confirmed the same head, pgvector
  `0.8.7`, and seven tables. Its pre-existing collation warning (`2.41` versus
  `2.36`) remains; no metadata rebuild or application data changes were made.
- Temporary Python/Redis test containers and the disposable acceptance database
  were removed after success. Regular Compose PostgreSQL and Redis remain healthy.

Remaining work:

- None for Phase 4.4 implementation, automated checks, or the consolidated
  Phase 1–4 live acceptance gate.
- The callback deadline was implemented and verified separately under
  [AUDIT-010](#audit-010--bound-sdk-token-provider-waits).

Blockers: None for acceptance. Native Windows Psycopg remains blocked by
Application Control; the documented Linux test-container workflow passes.
The observed existing-database collation warning remains a separate local
maintenance finding; no collation remediation was performed.

Next action: Await the next approved task. No commit, push, Phase 5
implementation, or audit remediation is authorized by this increment.

### P5.1-SDK-WIDGET-ROOT-001 — Implement the widget custom element

Status: Complete

Phase: 5.1 Web Component root

Last updated: 2026-12-10 (IST)

Completed work:

- Confirmed user approval and reviewed the headless client and widget-root criteria.
- Added the `<chatbot-widget>` element, Shadow DOM, launcher, and collapsible
  panel. The assigned `Chatbot` initializes on open. Collapsing the panel
  preserves the session, and repeated opens while initialization is pending
  share the pending work.
- Preserved host `[hidden]` visibility rules alongside `:host` layout CSS and
  added pre-upgrade `.client` property promotion so assignments before
  `registerChatWidget()` take effect on upgrade.
- Added focused browser checks using the installed Playwright dependency,
  sharing the fixture bundle per worker, and wired `test:widget` with Chromium
  setup into `.github/workflows/ci.yml`.

Files changed:

- `docs/agent-context/STATUS.md`
- `.github/workflows/ci.yml`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `sdk/src/ui/chat_widget.ts`
- `sdk/package.json`
- `sdk/playwright.config.mjs`
- `sdk/tests/browser/chat_widget.pw.ts`
- `sdk/tests/browser/fixtures/chat_widget.ts`

Verification:

- `npm run test:widget -- --workers=1` and `npm run test:widget` with
  `PLAYWRIGHT_CHANNEL=chrome` passed all six focused browser tests with mocked
  API calls. The tests exercise real custom element registration and Shadow DOM,
  host `hidden` attribute handling, keyboard and click toggling, history
  loading through the real headless client, pre-upgrade `.client` assignment,
  session preservation, duplicate-open handling, and retry after initialization
  failure.
- `npm run typecheck`, `npm test` (79 Vitest tests), and `npm run build`
  passed. The package build produced CJS, ESM, and declarations. The widget
  source also bundled once per worker for the browser tests.
- Python YAML parsing succeeded for `.github/workflows/ci.yml`.
- Hosted [CI #124](https://github.com/Nikul0602/chatbot_sdk/actions/runs/48607247774)
  passed on `082b511` on 2026-12-10 (IST), including Chromium installation,
  SDK typecheck, 81 Vitest tests, all 12 widget browser tests, and package builds.
- `git diff --check` passed.

Remaining work:

- None for Phase 5.1. The message list is Phase 5.2. The consolidated Phase 5
  live acceptance run follows completion of Phases 5.2–5.7.

Blockers: None for Phase 5.1.

Next action: See the Phase 5.2 entry for message-list implementation and verification.

### P5.2-SDK-MESSAGE-LIST-001 — Render the widget conversation history

Status: Complete

Phase: 5.2 Message list

Last updated: 2026-12-10 (IST)

Completed work:

- User approved Phase 5.2. Reviewed the existing widget, conversation store, and
  headless client lifecycle. Preserved the working-tree Phase 5.1 fixes.
- Added a scrollable list of plain-text message bubbles and a separate polite
  live region. Bound the widget to conversation snapshots for history,
  appends, resets, session cleanup, and reconnects.
- Rendered the user and assistant on opposite sides, preserving line breaks
  and wrapping long text. Scrolling is confined to the transcript.
- Batched each user/assistant pair into one store update. Widget subscriptions
  release on detach or client replacement and suppress replies from a client
  that was removed during a notification.
- Encapsulated the widget subscription, UI options (`placeholder`,
  `welcome_message`, `initially_open`, `theme`), pending/error callbacks, and
  shared Unicode code-point message validation inside a leaf `WeakMap` module
  (`sdk/src/client_bridge.ts`) so `Chatbot` exposes no internal methods and
  avoids circular imports ahead of Phase 5.7.
- Scoped launcher, panel, and title styles to classes (`.chat-launcher`,
  `.chat-panel`, `.chat-title`) and updated `.chat-panel` / `.chat-transcript`
  to a flex column layout while preserving `[hidden]` precedence.
- Observed the host `hidden` attribute on `<chatbot-widget>` to clear
  announcements when hidden and scroll to the latest message when unhidden
  while open.
- Added `tabindex="0"` to the transcript only when messages exist and
  constrained `:host`, panel, and transcript widths for narrow containers.
- Added store, client-bridge, validation, layout, and Chrome regression tests
  using mocked API responses.
- Identified a queue-order regression when a busy listener synchronously
  starts a second operation. The user approved the fix and regression test.
- Queued each operation before notifying busy listeners so a synchronously
  submitted follow-up waits its turn.

Files changed:

- `docs/agent-context/STATUS.md`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `sdk/src/ui/message_list.ts`
- `sdk/src/ui/chat_widget.ts`
- `sdk/src/client_bridge.ts`
- `sdk/src/client.ts`
- `sdk/src/conversation_store.ts`
- `sdk/tests/client.test.ts`
- `sdk/tests/conversation_store.test.ts`
- `sdk/tests/browser/chat_widget.pw.ts`

Verification:

- The focused regression reproduced reversed requests before the fix. It now
  verifies that requests follow submission order and the client stays busy
  until both sends finish.
- `npm test`: all 81 SDK tests passed, including coverage for complete transcript
  snapshots, live replies, `client_bridge` UI options, busy/error callbacks,
  code-point validation, batched store updates, and subscriber cleanup.
  `npm run typecheck` and `npm run build` passed.
- `PLAYWRIGHT_CHANNEL=chrome` with `npm run test:widget -- --fully-parallel
  --workers=2`: all 12 checks passed with mocked API calls. The checks verified
  scoped launcher/panel classes and flex layout, bubble alignment (including
  centered system messages), plain-text rendering, narrow-container wrapping,
  dynamic transcript `tabindex`, history and live replies, ARIA live region
  updates, scroll position (including host `hidden` toggling), reset and end
  cleanup, clean resubscription, and client removal during a send.
- Hosted [CI #124](https://github.com/Nikul0602/chatbot_sdk/actions/runs/48607247774)
  passed on `082b511` on 2026-12-10 (IST). All 81 SDK tests, 12 Chromium widget
  tests, typecheck, and package builds passed; the backend job also passed Ruff,
  mypy, and all 213 tests. Every workflow step completed successfully.
- `git diff --check` passed.

Remaining work:

- None for Phase 5.2. Phases 5.3–5.7 and the consolidated Phase 5 live run
  remain scheduled.

Blockers: None for Phase 5.2.

Next action: See the Phase 5.3 entry for message input.

### P5.3-SDK-MESSAGE-INPUT-001 — Add the widget message composer

Status: Complete

Phase: 5.3 Message input

Last updated: 2026-12-12 (IST)

Completed work:

- Added the textarea and Send button. Enter sends, Shift+Enter inserts a newline,
  and composition keystrokes stay with the input method.
- The composer validates message length in Unicode code points, uses the client's
  placeholder, and disables both controls with a spinner while a send is pending.
- Successful sends clear the draft. A failed send in an active session keeps the
  draft and request ID for resubmission. The widget clears the draft when its client
  changes or ends. A late reply from the old client cannot clear a new draft.

Files changed:

- `sdk/src/ui/message_input.ts`
- `sdk/src/ui/chat_widget.ts`
- `sdk/src/client_bridge.ts`
- `sdk/src/client.ts`
- `sdk/src/transport.ts`
- `sdk/tests/browser/chat_widget.pw.ts`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Four focused Chrome tests passed with mocked API responses. The full Playwright
  suite passed all 16 tests with two workers. All 88 Vitest tests passed, along with
  SDK typecheck and ESM, CommonJS, and declaration builds. `git diff --check`
  passed.

Remaining work:

- None for Phase 5.3. Phases 5.4–5.7 and the consolidated Phase 5 live acceptance
  run remain scheduled.

Blockers: None.

Next action: See the Phase 5.4 entry for widget loading and error states.

### P5.4-SDK-WIDGET-FEEDBACK-001 — Add loading, error, retry, and End chat controls

Status: Complete

Phase: 5.4 Loading and error states

Last updated: 2026-12-13 (IST)

Completed work:

- Added progress for loading history, sending, and ending a chat, plus an error
  banner that retries the failed operation. The SDK emits its existing error event
  and reuses the draft's request ID on a send retry.
- Added End chat for anonymous and authenticated visitors. The control clears the
  local visit and calls the session revocation endpoint. Collapsing the widget
  preserves the session.
- Fixed AUDIT-014 by releasing a rejected End chat promise so revocation can be
  retried without renewing the token or restoring local state.
- Host-initiated history loading now updates the visible status and live region, and
  a busy composer uses a tinted background with full-opacity text and focus.

Files changed:

- `sdk/src/client.ts`
- `sdk/src/ui/chat_widget.ts`
- `sdk/src/ui/message_input.ts`
- `sdk/tests/client.test.ts`
- `sdk/src/client_bridge.ts`
- `sdk/src/ui/styles.ts`
- `sdk/tests/browser/chat_widget.pw.ts`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/agent-context/STATUS.md`

Verification:

- All 19 Chrome widget tests with mocked API responses and all 88 SDK unit tests
  passed.
- The browser checks covered retrying history and sends, preserving drafts and
  request IDs, retrying a failed revocation, ignoring replies and queued loads after
  End chat, and authenticated resumption.
- SDK typecheck and ESM, CommonJS, and declaration builds passed. All 19 tests in
  the backend auth API and conversation-service suites passed. `git diff --check`
  passed.
- The follow-up passed five focused Chrome tests, the full 29-test Chrome suite, all
  89 SDK unit tests, type checking, and ESM, CommonJS, and declaration builds. The
  consolidated Phase 5 rerun passed on isolated Docker services.

Remaining work:

- None for Phase 5.4 or the feedback follow-up.

Blockers: None.

Next action: See Phase 5.6 for the remaining manual accessibility check.

### P5.5-SDK-WIDGET-THEME-001 — Apply the widget theme

Status: Complete

Phase: 5.5 Theming

Last updated: 2026-12-12 (IST)

Completed work:

- Added the six theme defaults and applied client options to the widget instance.
  Connected the theme to the panel, controls, and message bubbles. Supported
  explicit corner placement while keeping inline placement as the default.
- Bounded the panel to the viewport and container width. Client replacement clears
  its previous theme overrides. The host page can override the CSS custom properties
  independently.

Files changed:

- `sdk/src/ui/styles.ts`
- `sdk/src/ui/chat_widget.ts`
- `sdk/src/ui/message_list.ts`
- `sdk/tests/browser/chat_widget.pw.ts`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- All 22 Chrome widget tests with mocked API responses and all 88 SDK unit tests
  passed.
- Browser checks covered rendered defaults and overrides, cross-widget isolation,
  invalid values, client replacement and reconnects, host CSS overrides, and
  viewport and container sizing.
- SDK typecheck, ESM/CommonJS/declaration builds, and `git diff --check` passed.

Remaining work:

- None for Phase 5.5. Phases 5.6–5.7 and the consolidated Phase 5 live acceptance
  run remain scheduled.

Blockers: None.

Next action: See the Phase 5.6 entry for widget accessibility.

### P5.6-SDK-WIDGET-ACCESSIBILITY-001 — Improve widget accessibility

Status: Complete

Phase: 5.6 Accessibility

Last updated: 2026-12-13 (IST)

Completed work:

- Added accessible control names, Escape handling, visible focus rings, and focus
  retention during sends. The composer becomes read-only while busy to keep the
  visitor's place.
- Progress and errors use persistent live regions that stay quiet while the panel is
  collapsed or the host is hidden. Placeholders and focus indicators follow the
  theme colors.

Files changed:

- `sdk/src/ui/chat_widget.ts`
- `sdk/src/ui/message_input.ts`
- `sdk/src/ui/message_list.ts`
- `sdk/src/ui/styles.ts`
- `sdk/tests/browser/chat_widget.pw.ts`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- All 25 Chrome widget tests with mocked API responses passed, including three
  focused accessibility tests.
- They covered keyboard navigation, focus on retries and End chat, progress and
  error roles in Chrome's accessibility tree, forced-colors focus, and measured
  contrast in the default and representative dark themes.
- The evaluated text met 4.5:1 and evaluated control indicators met 3:1. All 88 SDK
  unit tests, TypeScript checking, and ESM, CommonJS, and declaration builds passed.
- On 2026-12-13, the user reported that Windows Narrator spoke the send status and
  provider error after a failed send, and announced that the message input was
  enabled again.

Remaining work:

- Verify spoken loading, successful assistant replies, and End chat confirmation.
  Check that replies stay quiet while collapsed.

Blockers: None.

Next action: Send a successful message with Narrator on and check that the
new assistant reply is announced once.

### P5.7-SDK-WIDGET-MOUNT-001 — Mount and manage the browser widget

Status: Complete

Phase: 5.7 Mounting and widget lifecycle

Last updated: 2026-12-13 (IST)

Completed work:

- Added synchronous mounting by selector or HTMLElement, visibility controls and
  events, initial widget options, and widget teardown. Mounting reuses the widget
  within a document and registers it in the target document for iframe mounts.
- Importing the client still works in Node. Added a loopback host fixture and a
  separate opt-in Phase 5 acceptance test using the existing fake provider server
  and live backend services.

Files changed:

- `sdk/src/client.ts`
- `sdk/src/client_bridge.ts`
- `sdk/src/ui/chat_widget.ts`
- `sdk/src/ui/styles.ts`
- `sdk/tests/browser/chat_widget.pw.ts`
- `sdk/tests/browser/fixtures/chat_widget.ts`
- `sdk/tests/client.test.ts`
- `sdk/playwright.live.config.mjs`
- `sdk/tests/live/phase_5.pw.ts`
- `sdk/tests/live/phase_5_host.mjs`
- `README.md`
- `docs/guides/phase-1-to-4-live-tests.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- All 89 SDK unit tests and 28 Chrome widget tests passed, as did TypeScript
  checking and the ESM, CJS, and declaration builds.
- The consolidated Chrome flow passed against disposable Docker services with real
  PostgreSQL and Redis after migration to `20261211_04` and a successful HTTP CORS
  preflight.
- It verified anonymous sends, provider failure and retry, panel state, session
  revocation, and authenticated resumption. PostgreSQL confirmed zero anonymous
  conversations, one saved authenticated conversation, two messages, and one
  idempotency record.
- The first run used an intercepted host page that Chrome classified outside
  loopback. Serving the page over loopback resolved the error. All disposable
  containers and their network were removed.
- The follow-up reran the Chrome flow and PostgreSQL checks on 2026-12-13 after the
  widget feedback changes. The default API port was occupied, so the runner used an
  alternate loopback port through `CHATBOT_LIVE_PORT`.
- All checks passed at migration `20261211_04`. The rerun removed its disposable
  Docker resources.

Remaining work:

- None for Phase 5.7 or the consolidated Phase 5 flow.

Blockers: None.

Next action: See [Phase 6.1](#p61-sdk-exports-001--export-the-public-sdk-api) for the package entry point.

### P6.1-SDK-EXPORTS-001 — Export the public SDK API

Status: Complete

Phase: 6.1 Package exports

Last updated: 2026-12-13 (IST)

Completed work:

- Exported `Chatbot` alongside `ApiClient` at the package root in `9838611`.
  The public types cover options, themes, messages, errors, events, responses
  and token providers.
- Kept the conversation store, event emitter and widget registration internal.
  Added tests for the runtime exports and TypeScript imports.
- Phases 6.1 and 6.2 share commit `9838611` and the package tests.

Files changed:

- `docs/agent-context/STATUS.md`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `sdk/package.json`
- `sdk/src/index.ts`
- `sdk/tests/package/consumer.cts`
- `sdk/tests/package/consumer.mts`
- `sdk/tests/package/exports.mjs`

Verification:

- The package tests confirmed that `Chatbot` and `ApiClient` were the only
  runtime exports. Both ESM and CommonJS rejected deep imports.
- The TypeScript tests checked the public API in both module formats and
  rejected imports of internal symbols in the ESM consumer.

Remaining work:

- None for Phase 6.1. [AUDIT-024](#audit-024--expose-the-sdk-package-api)
  tracks the public release in Phase 8.

Blockers: None for Phase 6.1.

Next action: See [Phase 6.2](#p62-sdk-build-001--build-and-verify-the-sdk-package)
for the build and installation checks.

### P6.2-SDK-BUILD-001 — Build and verify the SDK package

Status: Complete

Phase: 6.2 SDK build

Last updated: 2026-12-13 (IST)

Completed work:

- Paired the ESM and CommonJS entry points with their respective TypeScript
  declarations in `9838611`. The existing tsup configuration built both formats.
- Added `npm run test:package` to CI to check the built package and NodeNext
  type resolution. The package consumers run separately from SDK type checking.
- The same commit updated the live guide for [AUDIT-015](#audit-015--make-the-live-acceptance-guide-fail-fast)
  and added lockfiles and backend constraints for
  [AUDIT-020](#audit-020--make-repository-dependency-installs-reproducible).

Files changed:

- `docs/agent-context/STATUS.md`
- `.github/workflows/ci.yml`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/guides/phase-1-to-4-live-tests.md`
- `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `backend/constraints.txt`
- `demo/package-lock.json`
- `sdk/package-lock.json`
- `sdk/package.json`
- `sdk/tests/package/consumer.cts`
- `sdk/tests/package/consumer.mts`
- `sdk/tests/package/exports.mjs`
- `sdk/tsconfig.json`

Verification:

- The ESM, CommonJS and declaration builds passed. The package checks passed
  in the repository and in a clean project that installed the SDK tarball.
  Both NodeNext consumers resolved the expected declarations.
- Chrome mounted the widget from the installed ESM bundle and loaded mocked
  history.

Remaining work:

- None for Phase 6.2. The package remains private pending Phase 8.

Blockers: None for Phase 6.2.

Next action: See [Phase 6.3](#p63-demo-001--run-the-public-sdk-against-a-local-backend)
for the demo using this package.

### P6.3-DEMO-001 — Run the public SDK against a local backend

Status: Complete

Phase: 6.3 Demo application

Last updated: 2026-12-15 (IST)

Completed work:

- Added the demo in `4002bcd`. The Vite host checks Host and Origin and uses
  the server-side installation key to issue anonymous sessions through
  `POST /demo/session` in development and preview.
- Imported `Chatbot` from `@chatbot-platform/sdk` and mounted it on `#chatbot`.
  Added retry, session tests, a [live browser check](../guides/phase-1-to-4-live-tests.md#phase-6-demo-acceptance),
  setup instructions and demo build verification in CI.
- Added Compose services for the API and demo, loopback origin checks and
  optional sample replies in `9184211`. The local setup also used the ignored
  root `.env` file, which Git does not track.
- [PRE-DEMO-001](#pre-demo-001--harden-auth-knowledge-history-and-the-sdk-before-phase-63)
  covers the earlier hardening changes.

Files changed:

- `docs/agent-context/STATUS.md`
- `.github/workflows/ci.yml`
- `README.md`
- `docs/guides/phase-1-to-4-live-tests.md`
- `.env.example`
- `backend/.env.example`
- `docker-compose.yml`
- `backend/.dockerignore`
- `backend/Dockerfile`
- `backend/app/core/config.py`
- `backend/app/services/chat_service.py`
- `backend/app/services/startup_service.py`
- `backend/tests/integration/test_local_compose.py`
- `backend/tests/live/phase_1_to_4.py`
- `backend/tests/unit/test_chat_service.py`
- `backend/tests/unit/test_config.py`
- `demo/Dockerfile`
- `demo/Dockerfile.dockerignore`
- `demo/index.html`
- `demo/package.json`
- `demo/server/session.mjs`
- `demo/src/main.ts`
- `demo/src/style.css`
- `demo/tests/session.test.mjs`
- `demo/tsconfig.json`
- `demo/vite.config.mjs`
- `sdk/playwright.demo.config.mjs`
- `sdk/tests/live/phase_6.pw.ts`

Verification:

- Three Node tests, SDK and demo type checks, builds and SDK package checks
  passed. The demo build contained no test installation key.
- Chrome verified development mode at four widths from 320 to 1320 pixels.
  The preview test covered retry, session issuance, send, reply, End chat
  and revoked-token rejection against local FastAPI, PostgreSQL/pgvector,
  Redis and fake AI providers. PostgreSQL showed zero conversations, messages
  and chat requests afterward. Both disposable containers were removed.
- The initial local checks used Vite 5.4.21 from the SDK with TypeScript 5.9.3.
  After removal of the two temporary dependency links, Chrome also verified
  the built preview against a mock API at all four widths.
- The Docker build used the locked Vite 6.4.6 dependencies. Chrome verified
  both loopback origins, sample replies, history and End chat. See
  [LOCAL-API-001](#local-api-001--run-the-demo-backend-in-docker-compose),
  [LOCAL-DEMO-001](#local-demo-001--start-the-four-local-services-together) and
  [LOCAL-REPLIES-001](#local-replies-001--temporary-replies-for-the-local-demo-bot)
  for the individual runs.

Remaining work:

- None for Phase 6.3 or consolidated local acceptance. Hosted CI was not inspected.

Blockers: None for Phase 6.3.

Next action: Keep the locked demo build in SDK CI. Phase 7 has not started.

### DOC-CLEANUP-001 — Remove superseded standalone decision and review documents

Status: Complete

Phase: Documentation maintenance

Last updated: 2026-11-20 (IST)

Completed work:

- Removed the standalone revised project review, default-bot decision, and
  deployment-model decision documents at the user's request.
- Kept the active product and implementation decisions in `MASTER_IMPLEMENTATION_PLAN.md`
  and `docs/agent-context/DECISIONS.md`.
- Marked the earlier review-document reference in the knowledge-base status
  entry as subsequently removed.

Files changed:

- `Chatbot SDK Revised Project Review and Next Steps.md`
- `Default Bot Final Decision.md`
- `deployment-model-decision.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed the three target files existed before removal.
- Searched the Markdown files; remaining mentions only document this removal in
  the status history, and no active links point to the removed files.
- `git diff --check` passed.

Remaining work:

- None.

Blockers: None.

Next action: Wait for the next approved repository task.

### TEST-STRUCTURE-001 — Organize backend tests by test scope

Status: Complete

Phase: Repository test organization

Last updated: 2026-11-21 (IST)

Completed work:

- Moved isolated service, configuration, database-metadata, logging,
  repository, security, and startup tests into `backend/tests/unit/`.
- Moved FastAPI endpoint, error-response, health-route, and app-wiring tests
  into `backend/tests/integration/`.
- Updated the repository-root and backend-root path calculations affected by
  the move.
- Updated the master-plan repository tree and project layout description.
- Moved eight test modules to `backend/tests/unit/` and four to
  `backend/tests/integration/`.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `backend/tests/integration/test_auth_api.py`
- `backend/tests/integration/test_errors.py`
- `backend/tests/integration/test_health.py`
- `backend/tests/integration/test_main.py`
- `backend/tests/unit/test_auth_dependencies.py`
- `backend/tests/unit/test_auth_service.py`
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_database.py`
- `backend/tests/unit/test_logging.py`
- `backend/tests/unit/test_repositories.py`
- `backend/tests/unit/test_security.py`
- `backend/tests/unit/test_startup_service.py`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed pytest's `testpaths = ["tests"]`, CI's recursive test discovery,
  and Ruff's `app tests` target include nested test directories.
- Confirmed the moved config test resolves the repository root and the database
  test resolves the backend root from their new locations.
- Automated tests were not run; this task only reorganized test files.
- `git diff --check` passed.

Remaining work:

- None for file organization.

Blockers: None.

Next action: Use the unit and integration folders for future backend tests.

### INFRA-READY-001 — Establish live PostgreSQL and Redis before Phase 2.11

Status: Complete

Phase: Infrastructure readiness gate before Phase 2.11

Last updated: 2026-11-22 (IST)

Completed work:

- Added `docs/guides/postgresql-redis-docker-setup.md` with local Docker,
  environment, migration, and connection-check instructions.
- Started Docker Desktop and the repository's PostgreSQL 16 and Redis 7
  Compose services. Both containers are bound to loopback and report healthy.
- Created the ignored root `.env` from `.env.example` because no root or backend
  `.env` existed. Set local database and Redis URLs and generated distinct local
  signing secrets without displaying their values.
- Applied the initial and anonymous-session migrations to live PostgreSQL.
- Verified the database is at revision `20261116_02 (head)` and contains the
  `users`, `bots`, `conversations`, `messages`, and `alembic_version` tables.
- Verified PostgreSQL with `pg_isready`, Redis with `PING`, and the FastAPI
  health endpoint with a live HTTP request.

Files changed:

- `docs/guides/postgresql-redis-docker-setup.md`
- `backend/app/migrations/env.py`
- `.env`
- `docs/agent-context/STATUS.md`

Verification:

- `docker compose ps`: PostgreSQL and Redis report `healthy`.
- `docker compose exec -T postgres pg_isready -U postgres -d chatbot`:
  accepting connections.
- `docker compose exec -T redis redis-cli ping`: `PONG`.
- Alembic `upgrade head` succeeded; `alembic current` reports
  `20261116_02 (head)`.
- `docker compose exec -T postgres psql -U postgres -d chatbot -c '\dt'`:
  expected application tables and `alembic_version` are present.
- `GET /api/v1/health`: HTTP 200 with `{"status":"ok"}` using the live
  PostgreSQL and Redis services.
- `pytest -p no:cacheprovider tests/unit/test_database.py -q`: 4 passed.
- `ruff check app/migrations/env.py tests/unit/test_database.py`: passed.
- The first migration attempt exposed Psycopg's incompatibility with the
  Windows Proactor event loop. The Alembic runner now uses a selector loop;
  rerunning the live migration succeeded.

Remaining work:

- None for the Phase 2.11 readiness gate. Phase 2.11 live authentication and
  conversation-flow evidence is recorded in the P2.11 entry above.

Blockers: None for infrastructure readiness.

Next action: Reuse these local services only for a later approved task that
needs live PostgreSQL or Redis verification.

### DOC-LOCATION-001 — Place the Phase 2.3 guide in its documentation location

Status: Complete

Phase: Documentation organization

Last updated: 2026-11-21 (IST)

Completed work:

- Moved the Phase 2.3 database explanation from `explaination.md` to
  `docs/guides/phase-2.3-database-setup.md`.
- Replaced machine-specific absolute links with repository-relative links.
- Added `docs/guides/` to the documented repository layout.
- Confirmed both root and backend `.env.example` files are specified by the
  master plan and configuration tests, so they remain in place.

Files changed:

- `explaination.md`
- `docs/guides/phase-2.3-database-setup.md`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed the destination exists and the root-level source no longer exists.
- Checked the guide's referenced source files resolve from its new location.
- `git diff --check` passed.

Remaining work:

- None.

Blockers: None.

Next action: Wait for the next approved repository task.
