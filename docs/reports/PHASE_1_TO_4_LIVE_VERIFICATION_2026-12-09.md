# Phase 1–4 verification — 2026-12-09 (IST)

This report preserves the December 9 results at migration `20261203_03`.
For the current schema and the prerequisite for rerunning these checks, see
the [live guide](../guides/phase-1-to-4-live-tests.md) and `AUDIT-032` in
the [implementation audit](audit/IMPLEMENTATION_AUDIT_2026-12-08.md).

Scope: the implemented repository/contracts, backend foundation, knowledge/chat
flow, and headless SDK. No Phase 5 implementation, audit remediation, deployment,
commit, or push is included.

Result: all automated checks and all 16 consolidated live acceptance groups
passed. Real AI-provider connectivity and generated-answer quality were not tested.

Application baseline: `92e62d43bf5454da7f5ae4085ee877d25549ae02`. This verification
adds opt-in test runners and documentation; production source is unchanged.

## Environment and boundaries

- Repository Compose services: healthy PostgreSQL 16 (`pgvector/pgvector:pg16`)
  and Redis 7, exposed only on loopback.
- Existing `chatbot` database: revision `20261203_03`, pgvector `0.8.7`, and all
  seven expected tables confirmed by read-only SQL.
- Acceptance database: disposable `chatbot_live_test_20261209_d9a4`, created
  from `template0`; application data was not used as a test fixture.
- Acceptance Redis: separate `sdk-live-test-redis` container.
- Backend: temporary `sdk-live-test-python` container using `python:3.12-slim`,
  with dependencies installed from `backend/pyproject.toml` and real HTTP
  exposed on `127.0.0.1:18080`.
- SDK: existing Windows Node `v26.14.0`, TypeScript/Vitest/tsup/esbuild
  dependencies, and the repository's TypeScript source. The package-root
  `Chatbot` export remains scheduled for Phase 6.
- Only LLM and embedding provider boundaries are replaced with deterministic
  test doubles. Authentication, authorization, database repositories,
  transactions, pgvector searches, Redis Lua scripts, HTTP transport, and SDK
  state/events use their real implementations. No live AI-provider calls occur.
- All acceptance credentials are explicitly fake fixtures. Deployment `.env`
  files, package manifests, and lockfiles are unchanged.

## Automated checks

| Check | Observed result |
|---|---|
| Linux full backend suite, `python -m pytest -p no:cacheprovider --basetemp /tmp/chatbot-pytest -q` | 213 passed in 14.46s |
| Windows SDK `tsc --noEmit` | Passed |
| Windows SDK `vitest run` | 79 passed: 18 transport, 6 emitter, 26 store, 29 client |
| Windows SDK tsup build | CJS, ESM, source maps, and declaration builds passed |
| Windows backend `ruff check app tests` | Passed |
| Windows backend mypy | Passed; 56 source files |
| Windows backend `pip check` | No broken requirements |
| Linux backend Ruff / mypy / `pip check` | All passed; mypy checked 56 source files |
| Fresh-database Alembic upgrade | All three migrations applied; `20261203_03 (head)` |
| Live HTTP health | HTTP 200, `{"status":"ok"}` |
| Backend live acceptance | All 10 groups passed in 5.74s |
| SDK live acceptance | All 6 groups passed |
| Changed Python runner Ruff/format and `git diff --check` | Passed |

## Consolidated live acceptance

| Group | Verified behavior |
|---|---|
| Backend 1 | Fresh migration head, pgvector HNSW index, real Redis, repeated operator/default-bot bootstrap |
| Backend 2 | HTTP health, CORS, request IDs, valid/invalid login, installation authentication |
| Backend 3 | Conversation bot/actor isolation and rejection of SDK/installation credentials on operator knowledge routes |
| Backend 4 | Knowledge upload, real vector retrieval scoped to each bot, chat JSON, user/assistant persistence and HTTP history |
| Backend 5 | Full chat history, no-match grounding, sanitized embedding and generation errors |
| Backend 6 | Blank/4001-character rejection, 4000 Unicode characters, exactly 65,536 bytes accepted, 65,537 rejected, CORS/request ID on 413 |
| Backend 7 | Failed knowledge replacement preserves prior data; successful replacement, reindex and cascading chunk deletion |
| Backend 8 | Session refresh scope, authenticated end/revocation, fresh-token history resumption, wrong-actor rejection, platform-user sessions |
| Backend 9 | Idempotent anonymous end, conversation/message deletion and expired-session cleanup using real databases |
| Backend 10 | Concurrent Redis Lua enforcement: 29 history requests accepted after one create, five rejected, Retry-After and shared installation cap |
| SDK 1 | Headless initialization, real HTTP send, retrieved-context markers, store updates and typed events |
| SDK 2 | Serialized concurrent sends, 4000 Unicode characters, local validation, reset and event unsubscribe |
| SDK 3 | Typed 404/502/401 handling, failed-send state preservation, anonymous end and terminal local client behavior |
| SDK 4 | A correctly signed token with 20 seconds remaining renews through the real refresh endpoint before a request |
| SDK 5 | Only authenticated conversation ID is persisted; fresh host authorization restores real history; reset obtains an unbound token |
| SDK 6 | Server-revoked anonymous session clears local state; errors are emitted; destroy is idempotent and terminal |

The initial SDK live attempt passed its first two groups, then stopped on an
incorrect runner assertion: an explicitly ended local client returns
`UNAUTHORIZED`, while a server-revoked session returns `SESSION_INACTIVE`.
After correcting the runner to match the existing API, it was rebuilt and all
six SDK groups passed. Production code was unchanged.

## Local environment findings

Native Windows Psycopg loading is blocked by Windows Application Control, even
outside the Codex sandbox. The first Windows suite had 212 passes and one DLL
import failure; the elevated run additionally encountered two pytest temporary
directory permission errors. These are local tooling failures. The same backend
suite passes in the Linux test container.

The existing PostgreSQL volume reports a collation-version mismatch: stored
version `2.41`, current image library version `2.36`. Existing database collation
metadata and indexes have not been rebuilt or altered. Fresh acceptance data is
isolated in the database created from `template0`.

Open findings in `IMPLEMENTATION_AUDIT_2026-12-08.md`, including `AUDIT-010`,
remain separate work; this verification does not close them.

## Cleanup and handoff

Removed the temporary Python container, dedicated Redis container, and disposable
acceptance database after success. Final `docker compose ps` shows the regular
PostgreSQL and Redis containers healthy. The Python image remains cached for
future local tests. The regular application database and deployment configuration
were preserved.

Only the status record, this report, the reproduction guide, and two opt-in
acceptance runners changed. No application failure required a production fix.

## Reproduction

See [the opt-in live-test guide](../guides/phase-1-to-4-live-tests.md),
[backend acceptance runner](../../backend/tests/live/phase_1_to_4.py), and
[SDK acceptance runner](../../sdk/tests/live/phase_4.mjs).
