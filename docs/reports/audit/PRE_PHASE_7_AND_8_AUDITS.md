# Pre-Phase 7 and Pre-Phase 8 Audit Gate

## 1. Audits That Should Get Fixed Before Starting Phase 7

Fix the open code, configuration, SDK, knowledge-base, logging, and live-runner audits first so Phase 7's automated tests, browser E2E checks, live acceptance run, and security review verify final behavior once rather than testing unstable behavior:

### Audit Phase 1 — Security, Config & API Contracts
- [x] **[AUDIT-017](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-017--conversation-metadata-and-other-json-routes-lack-dedicated-body-limits)** *(Medium, Master Plan Phase 7.5 — Fixed & automated-verified 2026-12-18; live check tracked below)* — Generalized `RequestBodySizeLimitMiddleware` (`65_536` bytes) across non-upload HTTP routes while preserving pre-auth multipart KB uploads (`POST`/`PUT .../knowledge/documents`), and added `4_096`-byte / depth-`5` / string-key / finite-JSON bounds on `CreateConversationRequest.metadata`.
- [x] **[AUDIT-019](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-019--cors-settings-accept-wildcard-origins-with-credentials-enabled)** *(Medium, Master Plan Phase 7.5 — Fixed & unit-verified 2026-12-18; settings validation N/A for separate live run)* — Added `validate_explicit_cors_origins` on `Settings.allowed_origins` to strip entries and reject `*` wildcards, non-`http(s)` schemes, userinfo, paths, queries, fragments, and missing/invalid hosts (empty `[]` remains tracked in `AUDIT-038`).
- [x] **[AUDIT-038](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-038--settings-accepts-whitespace-only-secrets-required-strings-and-empty-allowed_origins)** *(Low — Fixed & unit-verified 2026-12-18; settings validation N/A for separate live run)* — Reject whitespace-only, edge-padded, and newline secrets/URLs, reject empty `allowed_origins` (`[]`), trim/validate bot & model text fields (preserving prompt newlines), and enable `hide_input_in_errors=True` on `Settings` (`embedding_model` remains scoped to `AUDIT-030`).
- [x] **[AUDIT-040](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-040--unused-get_installation_credential-dependency-remains-in-auth-dependencies)** *(Low — Fixed & unit-verified 2026-12-18; dead-code cleanup N/A for separate live run)* — Removed unused `get_installation_credential` and its isolated tests while retaining `installation_api_key_previous` rotation and non-ASCII key rejection coverage on `get_session_token_caller`.
- [x] **[AUDIT-016](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-016--openapi-advertises-a-different-validation-error-schema-from-the-api)** *(Medium — Fixed, automated-verified & live-API-verified 2026-12-18)* — Aligned OpenAPI `422` schemas across routes with `ErrorResponse` (dropping `HTTPValidationError`/`ValidationError`), added OpenAPI/runtime/SDK-parity regression tests in `test_errors.py`, and documented normalized error mappings and `X-Request-ID` correlation in [api-error-contract.md](../../guides/api-error-contract.md).

### Audit Phase 2 — SDK Client & Demo Host
- [x] **[AUDIT-033](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-033--concurrent-apiclient-calls-share-an-unscoped-tokenupdate-slot)** *(High — Fixed & mocked-verified 2026-12-17; live check tracked below)* — Fixed shared/unscoped `tokenUpdate` race, returned scoped tokens directly, and removed dead `this.conversationId` in `ApiClient`.
- [x] **[AUDIT-036](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-036--chatbot-leaks-typeerror-on-blank-conversation_id-and-ignores-anonymous-scope-apiclient-omits-bot_idtoken-checks)** *(Medium — Fixed & SDK-verified 2026-12-18; Phase 7 browser live check tracked below)* — Trimmed and validated `endpoint`, `bot_id`, `token`, and `conversation_id` (rejecting blank values and anonymous conversation resumption with `ChatbotError("INVALID_REQUEST")`) across `Chatbot` and `ApiClient`.
- [x] **[AUDIT-035](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-035--demo-host-settings-normalization-route-matching-unused-tls-dep-and-container-node_modules)** *(Medium — Fixed & Compose-live-verified 2026-12-18)* — Normalized demo settings cleanly in `vite.config.mjs` and `session.mjs` (validating `DEMO_BOT_ID` UUID, trimming keys, supporting `/demo/session?...` queries and `[::1]` / `https:` loopback origins), removed unused `@vitejs/plugin-basic-ssl`, moved runtime `vite` to `dependencies` cleanly in `package.json`/`package-lock.json`, and pruned `devDependencies` + removed dangling `@chatbot-platform/sdk` symlink in `demo/Dockerfile`.

### Audit Phase 3 — Knowledge Base, Embeddings & CLI
- [ ] **[AUDIT-008](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-008--retrieval-can-mix-incompatible-embedding-models)** *(Medium)* — Prevent mixing incompatible embedding models during query retrieval via version/model fingerprinting.
- [ ] **[AUDIT-012](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-012--local-qwen-models-initialize-repeatedly-during-requests)** *(Medium)* — Cache local `Qwen3` embedding initialization cleanly with concurrency/lifecycle bounds.
- [ ] **[AUDIT-029](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-029--sync-pypdftext-extraction-blocks-event-loop-embedding-http-clients-lack-timeouts)** *(Medium)* — Offload sync `pypdf`/text parsing off the event loop and configure embedding client HTTP timeouts/retries/deadlines.
- [ ] **[AUDIT-030](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-030--blank-embedding_model-bypasses-fallback-in-adapters-windows-backslash-filenames)** *(Low)* — Strip whitespace `embedding_model` in `Settings`/adapters and handle Windows `\` path prefixes on Linux.
- [ ] **[AUDIT-037](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-037--operator-kb-cli-appkb-loads-embeddings-eagerly-reads-unbounded-files-and-lacks-tests)** *(Medium)* — Make `app.kb` construct embeddings lazily, bound file reads before parsing, and add CLI unit/integration tests.
- [ ] **[AUDIT-039](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-039--utf-8-bom-ufeff-breaks-json-kb-uploads-and-skips-first-line-markdown-headings)** *(Low)* — Decode UTF-8 KB uploads with `"utf-8-sig"` so BOM does not break JSON or first-line Markdown headings.

### Audit Phase 4 — Runtime, Providers, Logging & Cleanup
- [x] **[AUDIT-027](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-027--configure_logging-json-formatting-and-credential-redaction-unused-at-runtime)** *(High — Fixed & unit/integration-verified 2026-12-17; live check tracked below)* — Wired `configure_runtime_logging()` (JSON correlation, Uvicorn propagation, stderr CLI logging, and credential redaction) into `main.py`, `__main__.py`, and `kb.py` while keeping pytest capture isolated.
- [ ] **[AUDIT-034](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-034--non-openai-llm-adapters-omit-http-timeouts-and-max_retries0)** *(Medium)* — Set explicit HTTP timeouts and `max_retries=0` across `AnthropicProvider`, `OpenRouterProvider`, and `GeminiProvider`.
- [ ] **[AUDIT-028](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-028--anonymous-session-cleanup-holds-db-transactions-open-across-redis-calls)** *(Medium)* — Scope DB queries/deletes inside `cleanup_expired_anonymous_sessions()` separately from Redis network calls.
- [ ] **[AUDIT-021](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-021--readiness-has-no-overall-deadline-or-separate-liveness-probe)** *(Medium)* — Add an explicit overall deadline to `/api/v1/health` readiness checks and decide on a separate liveness endpoint.
- [ ] **[AUDIT-031](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-031--chat-rate-limits-charged-before-completed-replay-or-409-in-progress-checks)** *(Low)* — Finalize retry-quota ordering/policy for completed idempotent replays and `409 MESSAGE_IN_PROGRESS`.

### Audit Phase 5 — Live Runner & Local Database Maintenance (Required Before Phase 7 Live Verification)
- [ ] **[AUDIT-032](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-032--phase-14-live-runner-expects-the-previous-schema)** *(Blocker)* — Update `backend/tests/live/phase_1_to_4.py` for Alembic head `20261211_04` and 7 tables + `alembic_version`.
- [ ] **[AUDIT-041](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-041--existing-local-postgresql-volume-collation-version-mismatch-241-vs-236)** *(Low, Local Infra)* — Reindex and refresh collation version on the persistent local `chatbot` PostgreSQL volume (`2.41` -> `2.36`), or recreate the local Compose volume.

---

## 2. Audits That Should Get Fixed Before Starting Phase 8

Before entering Phase 8 (production cloud deployment and public npm publishing), complete every Phase 7 audit gate above plus the remaining live verification and release-readiness items:

### Complete & Live-Verify All Pre-Phase 7 & Phase 7 Audits
- [ ] **All Section 1 items above** (`AUDIT-008`, `012`, `016`, `017`, `019`, `021`, `027`–`041`, with `016`, `017`, `019`, `027`, `033`, `035`, `036`, `038`, and `040` already implemented and automated-verified) are implemented, unit/integration tested, and verified in Phase 7 (including Phase 7.5 security sign-off for `AUDIT-017`, `AUDIT-019`, and `AUDIT-038`).
- [ ] **[AUDIT-018](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-018--bootstrap-has-no-concurrent-postgresql-acceptance-test)** *(Verification gap)* — Run the concurrent PostgreSQL operator/default-bot bootstrap acceptance check against disposable PostgreSQL.
- [ ] **[AUDIT-042](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-042--real-ai-provider-connectivity-and-generated-answer-quality-untested)** *(Verification gap)* — Perform one authorized bounded live smoke run against real configured LLM/embedding provider endpoint(s) on disposable data to verify connectivity, grounded answer quality, no-match behavior, and clean client shutdown.
- [ ] **Close pending `[ ] Live tests verified` checkboxes on previously fixed audits:**
  - **[AUDIT-001](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-001--oversized-faq-entries-can-hang-the-api-worker)** *(oversized FAQ chunking through live HTTP upload)*
  - **[AUDIT-002](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-002--unauthenticated-uploads-consume-resources-before-rejection)** *(pre-auth / bounded multipart upload against live Docker FastAPI)*
  - **[AUDIT-010](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-010--sdk-token-provider-callbacks-can-wait-indefinitely)** *(SDK `token_provider` timeout against live stack)*
  - **[AUDIT-011](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-011--unexpected-500-responses-lack-cors-headers)** *(CORS headers on unexpected 500 responses on live API)*
  - **[AUDIT-013](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-013--authenticated-resumption-accepts-a-token-without-a-conversation-binding)** *(resumption conversation-binding rejection on live stack)*
  - **[AUDIT-014](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-014--end-chat-cannot-retry-after-a-transient-request-failure)** *(End chat failure recovery retry in live browser flow)*
  - **[AUDIT-015](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-015--the-live-test-guide-can-continue-after-a-prerequisite-or-check-fails)** *(full live acceptance guide run at current schema head after `AUDIT-032`)*
  - **[AUDIT-017](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-017--conversation-metadata-and-other-json-routes-lack-dedicated-body-limits)** *(pre-auth multipart KB upload ceiling on live Docker FastAPI; `64 KiB` non-upload `413` limit + CORS header and `metadata` depth limit already verified on live Docker FastAPI)*
  - **[AUDIT-027](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-027--configure_logging-json-formatting-and-credential-redaction-unused-at-runtime)** *(JSON formatted/redacted Uvicorn and `app.kb` CLI output on live stack)*
  - **[AUDIT-033](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-033--concurrent-apiclient-calls-share-an-unscoped-tokenupdate-slot)** *(concurrent `ApiClient` scope isolation against live stack)*
  - **[AUDIT-036](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-036--chatbot-leaks-typeerror-on-blank-conversation_id-and-ignores-anonymous-scope-apiclient-omits-bot_idtoken-checks)** *(Phase 7 browser/E2E session scope and constructor validation against live API)*

### Phase 8 Scope (Completed During Phase 8 Before Production/Public Release)
- [ ] **[AUDIT-023](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-023--production-api-container-readiness-and-service-security)** *(Planned, Phase 8.1)* — Production secrets management, cloud managed PostgreSQL/Redis TLS & isolation, migrations, and readiness/liveness verification.
- [ ] **[AUDIT-024](IMPLEMENTATION_AUDIT_2026-12-08.md#audit-024--package-root-api-public-release-and-installation-guide)** *(Planned, Phase 8.2 & 8.4)* — Public package configuration, registry release (`npm publish --access public`), release docs, and `v0.1.0` tag.
