# Current Repository Status

Last updated: 2026-12-25 (IST)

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
  pending in [`P5.6-SDK-WIDGET-ACCESSIBILITY-001`](../archive/STATUS_HISTORY_2026-12.md#p56-sdk-widget-accessibility-001--improve-widget-accessibility).
- **Phase 6 — Public API, package exports and demo**
  - [6.2 SDK build](#p62-sdk-build-001--build-and-verify-the-sdk-package)
  - [6.2 SDK build](../archive/STATUS_HISTORY_2026-12.md#p62-sdk-build-001--build-and-verify-the-sdk-package)
  - [6.3 Demo application](#p63-demo-001--run-the-public-sdk-against-a-local-backend)
  - [6.3 Demo application](../archive/STATUS_HISTORY_2026-12.md#p63-demo-001--run-the-public-sdk-against-a-local-backend)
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
security checklist review are complete. Per the 2026-12-25 decision, the project
will be published publicly on GitHub rather than cloud-deployed or published to
npm, so Phase 8 was trimmed to local Docker packaging (already done), PR/push CI
(optional coverage), `sdk/README.md`, and an optional `v0.1.0` Git tag.
`AUDIT-042` (real AI-provider smoke check) is optional before real-provider
usage and not a blocker for publishing source code. Further repository cleanup
or documentation changes require separate approval.

## Tracked work items

### PUB-DOCS-001 — Polish documentation for public GitHub readers (item 4)

Status: Complete (`2026-12-25`).

Phase: Public GitHub release documentation

Last updated: 2026-12-25 (IST)

Completed work:

- Created `sdk/README.md` with local build/consumption instructions, a 5-line
  widget quick-start, headless `ApiClient` usage, and full API reference for
  `ChatbotOptions`, `ChatbotTheme`, `Chatbot`, `ApiClient`, events, and error
  codes.
- Updated `README.md` to fix the generalized `64 KiB` non-upload body-limit and
  conversation metadata-bound summary, add a Verification Scope Note disclosing
  provider-double/`DEMO_REPLIES` testing, and link `sdk/README.md`, `LICENSE`,
  `SECURITY.md`, `CONTRIBUTING.md`, `docs/archive/`, and renamed guides.
- Renamed 5 phase-numbered reference guides under `docs/guides/` to topic names
  (`database-setup.md`, `operator-setup.md`, `rate-limiting.md`,
  `knowledge-base-design.md`, `knowledge-base-testing.md`) and updated active
  links.
- Archived completed historical entries from `STATUS.md` into
  `docs/archive/STATUS_HISTORY_2026-12.md`, fixing stale
  `docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md` paths inside the archive and
  updating inbound `#anchor` links.
- Updated `AUDIT-024`, `MASTER_IMPLEMENTATION_PLAN.md` Phase 8.4,
  `PRE_PHASE_7_AND_8_AUDITS.md`, `docs/guides/post-MVP-guide.md`, and
  `docs/reports/README.md` to reflect `sdk/README.md` completion.

Files changed:

- `sdk/README.md`
- `README.md`, `project-structure.md`, `MASTER_IMPLEMENTATION_PLAN.md`
- Renamed 5 files in `docs/guides/` and updated internal cross-links
- `docs/reports/README.md`, `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`, `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`
- `docs/guides/post-MVP-guide.md`
- `docs/agent-context/STATUS.md`, `docs/archive/STATUS_HISTORY_2026-12.md`

Verification:

- Pending link/anchor validation and `git diff --check`.
- Verified all 29 active and archived markdown files (zero broken local links
  passed `git diff --check`.

Remaining work:

- Optional `v0.1.0` Git tag / GitHub Release (`AUDIT-024`).
- Optional PR CI backend coverage reporting (`MASTER_IMPLEMENTATION_PLAN.md` Phase 8.3).
- Optional pre-production checks (`AUDIT-042`, real `[local-embeddings]` `AUDIT-012`, manual Narrator checks in archived `P5.6-SDK-WIDGET-ACCESSIBILITY-001`).

Blockers: None.

Next action: Commit/review changes and publish the repository on GitHub (optionally tag `v0.1.0`).

### PUB-DEAD-CODE-001 — Remove unused aliases, helpers, and redundant files (item 2)

Status: Complete (`2026-12-25`).

Phase: Public GitHub release cleanup

Last updated: 2026-12-25 (IST)

Completed work:

- Removed unused `CHAT_MESSAGE_BODY_LIMIT_BYTES` and
  `ChatRequestBodySizeLimitMiddleware` aliases from
  `backend/app/core/middleware.py`.
- Removed superseded `_add_message`, `add_user_message`, and
  `add_assistant_message` (and unused `Literal` import) from
  `backend/app/services/conversation_service.py`, along with their test and
  unused `_MessageRepo.created`/`create` stub in
  `backend/tests/unit/test_conversation_service.py`.
- Deleted unreferenced `chatbot_build_and_delivery_pipeline.png` and redundant
  `backend/app/migrations/versions/.gitkeep`.

Files changed:

- `backend/app/core/middleware.py`
- `backend/app/services/conversation_service.py`
- `backend/tests/unit/test_conversation_service.py`
- Deleted `chatbot_build_and_delivery_pipeline.png`
- Deleted `backend/app/migrations/versions/.gitkeep`
- `docs/agent-context/STATUS.md`

Verification:

- Backend `ruff check app tests`, `mypy app` (`57 source files`), and focused
  `pytest` (`test_conversation_service.py`, `test_main.py`,
  `test_chat_service.py`) passed (`62 passed, 1 skipped in 5.31s`).
- Subsequent full backend run after item 3 passed (`378 passed, 1 skipped`).

Remaining work: None.

Blockers: None.

Next action: See `PUB-MANIFESTS-001` below.

### PUB-MANIFESTS-001 — Remove duplicate requirements.txt and backend/.env.example (item 3)

Status: Complete (`2026-12-25`).

Phase: Public GitHub release cleanup

Last updated: 2026-12-25 (IST)

Completed work:

- Removed manually mirrored root `requirements.txt` (`backend/pyproject.toml`
  and `backend/constraints.txt` remain the single source of truth used by
  `backend/Dockerfile` and `.github/workflows/ci.yml`).
- Removed byte-for-byte duplicate `backend/.env.example`, keeping root
  `.env.example` as the single template (host runtime loading of `backend/.env`
  in `config.py` remains unchanged).
- Updated `backend/tests/unit/test_config.py`,
  `.github/instructions/backend.instructions.md`, `README.md`, and
  `MASTER_IMPLEMENTATION_PLAN.md` current layout tree.

Files changed:

- Deleted `requirements.txt`
- Deleted `backend/.env.example`
- `backend/tests/unit/test_config.py`
- `.github/instructions/backend.instructions.md`
- `README.md`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/STATUS.md`

Verification:

- Backend `ruff check app tests` (`All checks passed!`), `ruff format --check`
  on the 4 modified Python files (`4 files already formatted`), `mypy app`
  (`Success: no issues found in 57 source files`), full `pytest -p no:cacheprovider -rs -q`
  (`378 passed, 1 skipped in 11.78s`; skipped `test_chat_service.py:417: requires PostgreSQL`),
  and `git diff --check` all passed.

Remaining work: Item 4 (documentation polish / `sdk/README.md` / `README.md` wording / `STATUS.md` archiving) awaits approval.

Blockers: None.

Next action: Confirm whether to apply item 4 next.

### PUB-HYGIENE-001 — Public GitHub repository hygiene (item 1)

Status: Complete (`2026-12-25`; CI `backend` and `sdk` passed; `.gitleaks.toml` updated for duplicate commit `da295697dbee`; CI `secret-scan` rerun pending push; GitHub Secret Scanning remains manual after publishing).

Phase: Public GitHub release preparation

Last updated: 2026-12-25 (IST)

Completed work:

- Added Apache License 2.0 `LICENSE` at the repository root (`Copyright 2026 Nikul Prajapati`, fetched verbatim from `https://www.apache.org/licenses/LICENSE-2.0.txt`) and SPDX `Apache-2.0` metadata in `sdk/package.json`, `demo/package.json`, and `backend/pyproject.toml`.
- Added `SECURITY.md` documenting private vulnerability reporting and
  self-hosted secret boundaries.
- Added concise `CONTRIBUTING.md` aligned with `.github/workflows/ci.yml`
  commands, mock-provider rules, and repo-relative link conventions.
- Note: Broken `file:///d:/YT/SDK/...` links in `docs/guides/post-MVP-guide.md`
  were already fixed under `P8-GITHUB-RELEASE-CLEANUP-001`.
- Ran a custom Python full-history secret scan across all `235` commits
  (`git log --all -p`), checking sensitive filenames, common secret/token/PEM
  patterns, and hardcoded secret env-var assignments.
- Added a narrow `.gitleaks.toml` allowlist (`[[allowlists]]`, `condition = "AND"`)
  covering only the two exact fake test fixtures in `test_logging.py` and the
  single historical prose commit/path in `MASTER_IMPLEMENTATION_PLAN.md`
  recorded in Verification below, and added a `secret-scan` job to
  `.github/workflows/ci.yml` running `ghcr.io/gitleaks/gitleaks:v8.30.1` over
  full history (`fetch-depth: 0`) with `--redact`.

Files changed:

- `LICENSE`
- `SECURITY.md`
- `CONTRIBUTING.md`
- `.gitleaks.toml`
- `.github/workflows/ci.yml`
- `sdk/package.json`, `demo/package.json`, `backend/pyproject.toml`
- `docs/agent-context/STATUS.md`

Verification:

- `git ls-files .env backend/.env`: no output (not tracked).
- Sensitive filenames in full git history (`.env`, `.pem`, `.key`, `.p12`,
  `.pfx`, `id_rsa`, `id_ed25519`, `credentials.json`, `secrets.json`): `none`.
- Pattern scan across `235` commits: 1 match (`[openai_key]` in commit
  `89adf2cf0a`, `backend/tests/unit/test_logging.py`), confirmed to be fake
  redaction test strings (a dummy `sk-proj-*` placeholder and
  `"sk-proj-" + "z" * 24`).
- Hardcoded secret env-var assignment scan across `235` commits: `none` outside
  `backend/tests/`.
- `gitleaks detect --source . --log-opts="--all" --redact` (run by user on
  `2026-12-25`): `93` commits scanned (`5.18 MB`), `9` alerts — all verified
  false positives: `1` dummy `api_key` (`sk-proj-*` placeholder) in
  `test_logging.py:167` (`89adf2cf0a`), `1` prose/docs match in
  `MASTER_IMPLEMENTATION_PLAN.md:77` (`7e3432ae06`), and `7` commits referencing
  a fake unsigned test JWT (`alg=none`, `fake-signature`) in
  `test_logging.py:49`. Zero real secrets found.
- Verified local links in `CONTRIBUTING.md` and ran `git diff --check`.
- Validated `.gitleaks.toml` with Python `tomllib` and `re.compile` (3
  `condition = "AND"` allowlist entries: 2 path+secret rules for
  `test_logging.py` and 1 commit+path rule for `MASTER_IMPLEMENTATION_PLAN.md`
  at `7e3432ae06aec9fbde58d5c33ece2772afca3002`; negative path check rejected
  `other.py`), validated `.github/workflows/ci.yml` with `yaml.safe_load`
  (`jobs = ['backend', 'sdk', 'secret-scan']`, `fetch-depth: 0`), and ran
  `git diff --check` (clean).
- `gitleaks git --config .gitleaks.toml --log-opts="--all" --redact` (run by
  user on `2026-12-25`): `93` commits scanned (`5.18 MB`), `no leaks found`.
  (`gitleaks dir --config .gitleaks.toml .gitleaks.toml --redact` reported
  `scanned ~0 bytes (0)` and `no leaks found`, so `.gitleaks.toml` itself will
  be scanned as part of the commit diff in CI `secret-scan`.)
- GitHub Actions run `51748442984` on `9b962fe252a37b8e8d066f53bee594fac59c9c30`:
  `backend` passed (`1m20s`), `sdk` passed (`56s`), and `secret-scan` failed
  with `leaks found: 2` (`73` commits scanned, `2.30 MB`). The two new matches
  were the verbatim fake test-fixture strings quoted above in
  `docs/agent-context/STATUS.md` (which had been uncommitted during the earlier
  local scan). Replaced those verbatim strings in the current `STATUS.md`,
  added a commit+path+secret `[[allowlists]]` entry in `.gitleaks.toml` for
  `9b962fe252a37b8e8d066f53bee594fac59c9c30`, and added `--verbose` (still with
  `--redact`) to `secret-scan` in `.github/workflows/ci.yml`.
- `gitleaks git --config .gitleaks.toml --log-opts="--all" --redact --verbose`
  (run by user on `2026-12-25`): `94` commits scanned (`5.44 MB`),
  `no leaks found` (includes `9b962fe252a37b8e8d066f53bee594fac59c9c30`).
- GitHub Actions runs `51751384785` (`41ca79f`) and `51751740550` (`7624f3a`):
  `secret-scan` (`--redact --verbose`) identified the exact remaining `2`
  findings, both on duplicate/merged commit
  `da295697dbeeae19a260869d7e56eb12bc9d491a` (identical tree to
  `9b962fe252a37b8e8d066f53bee594fac59c9c30`): `docs/agent-context/STATUS.md:275`
  (`jwt`) and `docs/agent-context/STATUS.md:272` (`generic-api-key`). Added
  `da295697dbeeae19a260869d7e56eb12bc9d491a` to the existing commit+path+secret
  `[[allowlists]]` entry in `.gitleaks.toml`.
- Pending: rerun of CI `secret-scan` after committing and pushing this fix.

Remaining work:

- Enable GitHub Secret Scanning & Push Protection in repository settings after
  flipping the repository public.

Blockers: None.

Next action: Move/delete `Nikul_Prajapati_CV.pdf` from the repo root, save
`LICENSE` if unsaved, commit/push to verify CI (including `secret-scan`), then
merge to `main` and publish (optionally tag `v0.1.0`).

### P8-GITHUB-RELEASE-CLEANUP-001 — Trim Phase 8 to public GitHub release scope

Status: Complete for documentation scope cleanup (`2026-12-25`).

Phase: Phase 8 — Public GitHub Release

Last updated: 2026-12-25 (IST)

Completed work:

- Recorded the 2026-12-25 decision in `docs/agent-context/DECISIONS.md` to
  publish the repository publicly on GitHub rather than deploy to cloud
  infrastructure or publish to npm.
- Trimmed Phase 8 in `MASTER_IMPLEMENTATION_PLAN.md` to retain local Docker
  packaging (`8.1`), final build check + optional `v0.1.0` Git tag (`8.2`),
  existing CI + optional backend coverage (`8.3`), and `sdk/README.md` / docs
  (`8.4`); removed cloud deployment, secrets manager rollout, npm publishing,
  and tag-triggered CD deploy/publish workflows.
- Updated `Definition of Done (MVP)` in `MASTER_IMPLEMENTATION_PLAN.md` to
  reflect source/GitHub release and observed Phase 7 evidence (with provider
  doubles).
- Aligned `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`,
  `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md` (`AUDIT-023`,
  `AUDIT-024`, `AUDIT-042`), `docs/guides/post-MVP-guide.md` (also replacing
  local `file:///d:/YT/SDK/...` links with repo-relative links),
  `docs/reports/MVP_REMAINING_ISSUES_REPORT.md`, and `AUDIT-024` below.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/STATUS.md`
- `docs/guides/post-MVP-guide.md`
- `docs/reports/MVP_REMAINING_ISSUES_REPORT.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md`

Verification:

- Searched remaining `Phase 8`, `npm publish`, `AUDIT-023`, `AUDIT-024`, and
  `file:///` references across active Markdown docs, verified local markdown
  links in the edited docs, and ran `git diff --check`. No application source
  code, Dockerfiles, or CI workflows were changed, so test suites were not
  re-run.

Remaining work:

- `sdk/README.md` (API reference and local usage) and optional `v0.1.0` Git tag
  (`AUDIT-024`).
- Optional PR CI backend coverage (`pytest --cov=app`).
- Separate cleanup items (dead-code removal, `LICENSE`, `SECURITY.md`,
  `requirements.txt` / `.env.example` consolidation, `README.md` wording, and
  `STATUS.md` archiving) await user approval.

Blockers: None.

Next action: Confirm the next cleanup batch to apply for the public GitHub
release.

### P7-TESTING-HARDENING-001 — Phase 7 testing, live acceptance, and security review

Status: Implemented, verified, and live-verified with provider doubles (`2026-12-22`).

Phase: Phase 7 — Testing & Hardening

Last updated: 2026-12-25 (IST)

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

### AUDIT-024 — Expose the SDK package API

Status: Phase 6 complete locally. Public npm publishing removed from scope (2026-12-25); `sdk/README.md` is complete; only optional `v0.1.0` Git tag remains.

Phase: 6.1–6.3 SDK package and demo, 8.2 and 8.4 public GitHub release

Last updated: 2026-12-25 (IST)

Completed work:

- The private SDK exposes its public API at the package root. The demo uses that
  same entry point.
- See [Phase 6.1](#p61-sdk-exports-001--export-the-public-sdk-api) and
  [Phase 6.2](#p62-sdk-build-001--build-and-verify-the-sdk-package) for the SDK and
- `README.md`
- `docs/agent-context/STATUS.md`
- `docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md`
- `sdk/package.json`
- `sdk/src/index.ts`
- `sdk/tests/package/consumer.cts`
- `sdk/tests/package/consumer.mts`
- `sdk/tests/package/exports.mjs`
- `sdk/tsconfig.json`

Verification:

- The installed tarball passed the package checks on 2026-12-13.
  [Phase 6.3](#p63-demo-001--run-the-public-sdk-against-a-local-backend) passed
  [Phase 6.3](../archive/STATUS_HISTORY_2026-12.md#p63-demo-001--run-the-public-sdk-against-a-local-backend) passed
  local demo acceptance on 2026-12-15.

Remaining work:

- Optionally tag `v0.1.0` in Git / create a GitHub Release (`sdk/README.md` completed under `PUB-DOCS-001`; `npm publish` dropped on 2026-12-25, `sdk/package.json` stays `"private": true`).


Next action: Optionally tag `v0.1.0` when publishing on GitHub.


## Archived history

Completed Phase 1–6 entries and resolved audit records (`AUDIT-005` through `AUDIT-041`,
`DOC-SYNC-001`, `PRE-DEMO-001`, `LOCAL-API-001`, `LOCAL-DEMO-001`, `LOCAL-REPLIES-001`, etc.)
are preserved in [docs/archive/STATUS_HISTORY_2026-12.md](../archive/STATUS_HISTORY_2026-12.md).
