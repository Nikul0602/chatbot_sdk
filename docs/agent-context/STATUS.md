# Current Repository Status

Last updated: 2026-11-21

## Implementation state

The repository is in Phase 2 of `MASTER_IMPLEMENTATION_PLAN.md`.
Phase 2.1 app configuration, Phase 2.2 structured logging, the code and offline
migration work for Phase 2.3 database setup, Phase 2.4 security utilities,
Phase 2.5 global error handling, Phase 2.6 FastAPI app wiring, Phase 2.7 startup
service, Phase 2.8 health check, Phase 2.9 auth code, and Phase 2.10 repository
layer are implemented. Live PostgreSQL migration and PostgreSQL/Redis
integration checks remain pending.
SDK install/build checks from Phase 1 remain deferred until implementation is
complete, per the user's direction. The user now requires real PostgreSQL and
Redis readiness before Phase 2.11; live service verification is therefore a
prerequisite rather than an end-of-implementation check.
The MVP deployment model is now decided as single-operator per installation;
the bootstrap and installation-credential behavior is planned but not yet
implemented. The MVP knowledge-base scope is also decided: each bot will use
operator-provided knowledge, with retrieval isolated by bot. Its management
workflow and technical design are not settled or implemented yet.

### Observed Phase 1 progress

- **1.1 Monorepo scaffold:** implemented. The repository already had Git; no new
  Git initialization was needed.
- **1.2 Docker Compose:** PostgreSQL 16 and Redis 7 services are defined with
  localhost-bound ports, a named PostgreSQL volume, and health checks. Docker was
  unavailable in the working environment, so the Compose startup command has not
  been verified. The latest user direction requires real PostgreSQL and Redis
  readiness before Phase 2.11; see `INFRA-READY-001`.
- **1.3 Backend project configuration:** `backend/pyproject.toml` and root
  `requirements.txt` define runtime, development, validation, provider, and
  testing-helper dependency ranges. The repository root `venv` has all declared
  dependencies installed and verified against their version ranges. `pip check`,
  dependency imports, Ruff, and mypy checks pass in that environment.
- **1.4 SDK project configuration:** the SDK package manifest, TypeScript
  configuration, tsup configuration, and demo package manifest satisfy the
  planned configuration checks. Node.js/npm are not available, so package
  installation and build remain unverified. Per the user's direction, these
  checks are deferred until implementation is complete.
- **1.5 Contracts:** the SDK public types and backend Pydantic schemas are
  defined and reviewed. Auth email fields use `EmailStr`, and backend error
  codes match the SDK's declared union. These are contracts, not evidence of a
  running API.
- **1.6 CI skeleton:** the GitHub Actions workflow runs backend linting,
  type-checking and available tests, plus SDK tests and build. Empty test suites
  are handled explicitly. YAML syntax and local backend checks pass; a GitHub
  Actions run has not yet been observed.

## Verification evidence

Completed checks:

- Python source compilation for the initial backend package
- Latest full backend suite: 94 passed after Phase 2.10 repository tests were
  added; the virtual environment uses the project-declared bcrypt 4.x range.
- JSON, TOML, and YAML syntax checks for package and workflow configuration
- Static assertions for Phase 1.2 Compose service definitions, Phase 1.4 SDK
  configuration, and CI commands
- `git diff --check`

Unavailable in the working environment:

- Docker / Docker Compose
- Node.js / npm
- PostgreSQL / Redis services

Timing:

- SDK install/build checks remain deferred until implementation is complete.
- Live PostgreSQL/Redis readiness is required before Phase 2.11; see
  `INFRA-READY-001`.

Backend dependency installation:

- Repository root virtual environment (Python 3.12.9): all 26 declared runtime and development dependencies
  are installed and satisfy the ranges in `backend/pyproject.toml`.
- Virtual environment `pip check`: passed (`No broken requirements found`).
- All 26 declared runtime and development modules imported successfully.
- Ruff 0.17.3 and mypy 1.20.2 run successfully against `backend/app`.
- pytest 8.4.2 and pre-commit 4.7.0 version commands succeeded.

## Current stop condition

Phase 2.10 repository code and verification are complete. Do not start Phase
2.11 until the Phase 2.3 migration has been applied to a live PostgreSQL
database and both PostgreSQL and Redis connections have been verified. The
current environment has no Docker CLI, PostgreSQL or Redis executables, or
listeners on ports 5432 and 6379. A root `.env` exists but has not been
inspected; process `DATABASE_URL` and `REDIS_URL` variables are unset.

## Tracked work items

### CTX-STATUS-001 — Universal implementation-status tracking

Status: Complete

Phase: Repository workflow configuration

Last updated: 2026-11-03

Completed work:

- Defined one stable status entry per task or phase.
- Defined cumulative updates to the same entry after meaningful implementation
  progress.
- Removed completion percentages from the required status format.
- Required explicit remaining work for every task or phase.
- Applied the rule to shared workflow guidance and supported repository entry
  points.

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

Verification:

- The rule was reviewed for consistent wording across the shared workflow and
  supported entry points.
- `git diff --check` passed.

Remaining work for this task:

- Apply this status protocol to the next implementation task and verify that the
  same entry is updated rather than duplicated.
- Keep the status entry current as future work progresses.

Blockers: None.

Next action: Use `STATUS.md` as the single progress record for the next approved
implementation task.

### P1.3 — Backend project configuration

Status: Complete

Phase: 1.3 Backend project config

Last updated: 2026-11-03

Completed work:

- Added runtime and development dependency ranges to `backend/pyproject.toml`
  and mirrored them in the root `requirements.txt`.
- Configured Ruff and mypy in `backend/pyproject.toml`.
- Installed all declared runtime and development dependencies in the repository
  root virtual environment.
- Verified all declared requirements satisfy their configured version ranges.

Files changed:

- No files changed for this verification update.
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

Remaining work for this task:

- None for Phase 1.3.

Blockers: None.

Next action: Wait for approval before starting another implementation
sub-phase.

### P1.4 — SDK project configuration

Status: Configuration complete; SDK install/build verification pending

Phase: 1.4 SDK project config

Last updated: 2026-11-03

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
- The demo manifest defines `vite build`, but the `demo/` directory has no
  `index.html` or application source, so the demo build is not currently
  buildable from the checked-in files.
- `git diff --check` passed.
- Node.js/npm are unavailable in this environment, so package installation and
  build checks were not run.

Remaining work for this task:

- The Phase 1.4 configuration checklist is complete. SDK npm installation and
  build verification are deferred until implementation is complete, per the
  user's direction. Add the demo application entry point in its approved
  implementation scope before treating the demo build script as usable.

Blockers: Node.js/npm are unavailable on PATH for install/build verification.

Next action: Revisit SDK build verification after implementation is complete;
keep the demo build limitation in view for its later implementation scope.

### P1.5 — Define shared API contracts

Status: Complete

Phase: 1.5 Define all contracts

Last updated: 2026-11-03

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

Remaining work for this task:

- None for the Phase 1.5 contract checklist.

Blockers: None.

Next action: Wait for approval before starting another implementation
sub-phase.

### P1.6 — CI skeleton

Status: Complete

Phase: 1.6 CI skeleton

Last updated: 2026-11-03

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

Remaining work for this task:

- No CI skeleton checklist items remain. Observe an actual GitHub Actions run
  when the workflow is triggered in the repository.

Blockers: End-to-end workflow execution requires GitHub Actions; SDK execution
also requires Node.js/npm, which are unavailable locally.

Next action: Review the result of a GitHub Actions run when available; do not
start another implementation sub-phase without approval.

### P2.1 — App configuration

Status: Complete

Phase: 2.1 App configuration

Last updated: 2026-11-04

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

Remaining work for this task:

- None for the Phase 2.1 checklist.

Blockers: None.

Next action: Keep this entry as the Phase 2.1 record; Phase 2.2 is tracked in its
own entry below.

### P2.2 — Structured logging

Status: Complete

Phase: 2.2 Structured logging

Last updated: 2026-11-04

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

Remaining work for this task:

- None for the Phase 2.2 checklist. Connect the request ID helpers to request
  middleware in Phase 2.6.

Blockers: None.

Next action: Wait for approval before starting Phase 2.3.

### P2.3 — Database setup

Status: Implementation complete; PostgreSQL migration execution pending

Phase: 2.3 Database setup

Last updated: 2026-11-04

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
- `mypy app tests` reports existing errors in `tests/test_config.py` and
  `tests/test_logging.py`; these are outside the Phase 2.3 changes. The current
  app type check passes.

Remaining work for this task:

- Apply the generated migration against PostgreSQL after Docker/runtime checks
  are no longer deferred.

Blockers: Live PostgreSQL migration execution is deferred until the postponed
Docker verification.

Next action: Revisit live PostgreSQL migration execution after the postponed
Docker verification; Phase 2.4 requires separate approval.

### P2.4 — Security utilities

Status: Complete

Phase: 2.4 Security utilities

Last updated: 2026-11-16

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

Remaining work for this task:

- None for Phase 2.4. Anonymous session issuance and Redis revocation remain in
  the later Phase 2.9 scope; live PostgreSQL migration execution remains
  pending from Phase 2.3.

Blockers: None.

Next action: Wait for approval before starting Phase 2.5.

### P2.5 — Global error handler

Status: Complete

Phase: 2.5 Global error handler

Last updated: 2026-11-14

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

Remaining work for this task:

- None for Phase 2.5. Register these handlers on the FastAPI app in Phase 2.6.

Blockers: None.

Next action: None. Phase 2.6 registered the handlers; its entry follows.

### P2.6 — FastAPI app entry point

Status: Complete

Phase: 2.6 FastAPI app entry point

Last updated: 2026-11-14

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

Remaining work for this task:

- None for Phase 2.6. Phase 2.7 has implemented the startup behavior called by
  the registered hook.

Blockers: None.

Next action: Phase 2.7 was approved and implemented; see its entry below.

### P2.7 — Startup service

Status: Complete

Phase: 2.7 Startup service

Last updated: 2026-11-14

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

Remaining work for this task:

- None for Phase 2.7. A live PostgreSQL startup check remains deferred with the
  previously deferred Docker/PostgreSQL runtime verification.

Blockers: None.

Next action: Wait for approval before starting Phase 2.8.

### P2.8 — Health check

Status: Implementation complete; live PostgreSQL/Redis verification pending

Phase: 2.8 Health check

Last updated: 2026-11-16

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
- Live PostgreSQL and Redis endpoint checks were not run because Docker checks
  remain deferred.

Remaining work for this task:

- Verify the endpoint against live PostgreSQL and Redis after Docker/runtime
  checks are no longer deferred.

Blockers: Live PostgreSQL and Redis verification remains deferred with Docker.

Next action: Phase 2.9 is approved and implemented; see its entry below.

### P2.9 — Auth service and routes

Status: Implementation complete; live PostgreSQL/Redis verification pending

Phase: 2.9 Auth service and routes

Last updated: 2026-11-16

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
- Live PostgreSQL/Redis integration checks were not run; Docker remains
  deferred. The migration is generated but has not been applied to a database.

Remaining work for this task:

- Apply the Phase 2.3 and 2.9 migrations and verify authentication flows against
  live PostgreSQL/Redis after Docker checks are no longer deferred.

Blockers: Live PostgreSQL and Redis verification remains deferred with Docker.

Next action: Phase 2.10 was approved and completed; see its entry below.

### P2.10 — Repository layer

Status: Complete

Phase: 2.10 Repository layer

Last updated: 2026-11-16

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
- Live PostgreSQL verification was not run; Docker/runtime checks remain
  deferred.

Remaining work for this task:

- None for Phase 2.10. Live database integration checks remain pending at the
  repository level.

Blockers: None for Phase 2.10.

`Deployment decision resolved 2026-11-20: use one operator per self-hosted installation. The operator owns/configures the bot or bots; host-site visitors are chat users, not bot owners. Phase 2.11 must replace the temporary system-owned default-bot fixture and platform-user-only token path with operator bootstrap and a trusted installation-scoped backend credential. The exact bootstrap and credential-rotation mechanics remain to be implemented. This decision does not approve starting Phase 2.11.`

Next action: Wait for approval before starting Phase 2.11.

### PLAN-ANON-SESSION-001 — Anonymous external-session lifecycle

Status: Planned

Phase: Cross-phase security design for 2.4, 2.9, 2.11, 3.4, 4, 5, and 7

Last updated: 2026-11-06

Completed work:

- Recorded the user-approved anonymous external-session policy in the master
  plan and durable decisions.
- Defined server-generated, Redis-backed anonymous session IDs; explicit
  idempotent revocation; automatic expiry; and conversation authorization
  scoped to the active bot and session.
- Kept registered platform users and authenticated host-application users out
  of this anonymous-session rule.
- Planned a forward migration for `Conversation.external_session_id`, leaving
  `external_user_id` for trusted host identities.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/STATUS.md`

Verification:

- Reviewed the affected plan phases, current conversation model, and schema
  contracts for consistency.
- `git diff --check` passed.
- Documentation-only change; no runtime behavior or tests were executed.

Remaining work for this task:

- Implement the defined behavior only when its individual implementation
  phases are approved.
- Add focused fake-Redis, API, SDK, and browser tests specified in Phase 7.
- Apply the planned schema migration using the repository's established
  migration process.

Blockers: None for planning. Implementation awaits approval of the relevant
phase or sub-phase.

Next action: Retain this policy when Phase 2.4 and later approved phases are
implemented; do not begin implementation from this planning update alone.

### CTX-TEST-001 — Universal per-sub-phase mock testing rule

Status: Complete

Phase: Shared agent workflow

Last updated: 2026-11-04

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

Remaining work for this task:

- Apply the rule to future approved implementation sub-phases.

Blockers: None.

Next action: Use this rule for the next approved implementation sub-phase.

### PLAN-KB-MVP-001 — Include bot-scoped knowledge bases in the MVP

Status: Scope decided; technical design and implementation pending

Phase: MVP scope / planned Phase 3.3

Last updated: 2026-11-20

Completed work:

- Recorded the decision that the MVP includes an operator-managed knowledge
  base for each bot and uses relevant bot-scoped content in chat responses.
- Added a Phase 3.3 planning gate for the operator workflow, formats, embedding
  model/provider, storage/index, retrieval, and document lifecycle decisions.
- Added planned knowledge-base testing and isolation criteria to the master
  plan.

Files changed:

- `MASTER_IMPLEMENTATION_PLAN.md`
- `README.md`
- `docs/agent-context/DECISIONS.md`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`
- `Chatbot SDK Revised Project Review and Next Steps.md` (subsequently removed in `DOC-CLEANUP-001`)

Verification:

- Reviewed Phase 3 numbering, MVP acceptance criteria, status references, and
  the removal of RAG from the v0.4 roadmap; `git diff --check` passed.
- No code or automated tests were run; this is a planning/documentation change.

Remaining work for this task:

- Decide and record the technical design before implementing Phase 3.3.
- Implement the knowledge-base workflow and retrieval only after the relevant
  implementation scope is approved.

Blockers: The ingestion interface and knowledge indexing/retrieval choices are
not decided. Implementation has not been approved.

Next action: Plan the Phase 3.3 technical design, then request approval before
implementing it.

### DOC-CLEANUP-001 — Remove superseded standalone decision and review documents

Status: Complete

Phase: Documentation maintenance

Last updated: 2026-11-20

Completed work:

- Removed the standalone revised project review, default-bot decision, and
  deployment-model decision documents at the user's request.
- Kept the active product and implementation decisions in `MASTER_IMPLEMENTATION_PLAN.md`
  and `docs/agent-context/DECISIONS.md`.
- Marked the earlier review-document reference in the knowledge-base status
  entry as subsequently removed.

Files changed:

- Deleted `Chatbot SDK Revised Project Review and Next Steps.md`
- Deleted `Default Bot Final Decision.md`
- Deleted `deployment-model-decision.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed the three target files existed before removal.
- Searched the Markdown files; remaining mentions only document this removal in
  the status history, and no active links point to the removed files.
- `git diff --check` passed.

Remaining work for this task:

- None.

Blockers: None.

Next action: Wait for the next approved repository task.

### TEST-STRUCTURE-001 — Organize backend tests by test scope

Status: Complete

Phase: Repository test organization

Last updated: 2026-11-21

Completed work:

- Moved isolated service, configuration, database-metadata, logging,
  repository, security, and startup tests into `backend/tests/unit/`.
- Moved FastAPI endpoint, error-response, health-route, and app-wiring tests
  into `backend/tests/integration/`.
- Updated the repository-root and backend-root path calculations affected by
  the move.
- Updated the master-plan repository tree and project layout description.

Files changed:

- Moved eight test modules to `backend/tests/unit/`.
- Moved four test modules to `backend/tests/integration/`.
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_database.py`
- `MASTER_IMPLEMENTATION_PLAN.md`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed pytest's `testpaths = ["tests"]`, CI's recursive test discovery,
  and Ruff's `app tests` target include nested test directories.
- Confirmed the moved config test resolves the repository root and the database
  test resolves the backend root from their new locations.
- Automated tests were not run; this task only reorganized test files.
- `git diff --check` passed.

Remaining work for this task:

- None for file organization.

Blockers: None.

Next action: Use the unit and integration folders for future backend tests.

### INFRA-READY-001 — Establish live PostgreSQL and Redis before Phase 2.11

Status: Blocked pending local service availability

Phase: Infrastructure readiness gate before Phase 2.11

Last updated: 2026-11-21

Completed work:

- Confirmed the backend has SQLAlchemy database-session code and Redis client
  code for anonymous-session storage and revocation; existing tests use mocks.
- Checked for Docker, PostgreSQL, and Redis executables, local `.env` files,
  process environment URLs, and listeners on ports 5432 and 6379.
- Recorded that the Phase 2.3 live migration and PostgreSQL/Redis connection
  checks must finish before Phase 2.11 begins.
- Added `docs/guides/postgresql-redis-docker-setup.md` with local Docker,
  environment, migration, and connection-check instructions.

Files changed:

- `docs/agent-context/STATUS.md`
- `docs/guides/postgresql-redis-docker-setup.md`

Verification:

- Docker CLI, `psql`, `pg_ctl`, `redis-server`, and `redis-cli` are unavailable.
- Root `.env` exists and was not read; `backend/.env` is absent. Process
  `DATABASE_URL` and `REDIS_URL` are unset.
- No process is listening on ports 5432 or 6379.
- Matched guide commands to `docker-compose.yml`, backend settings, Alembic
  configuration, and the health endpoint. The Docker install and Compose links
  point to official Docker documentation.
- No live database or Redis checks were run because no services are available.

Remaining work for this task:

- Start Docker Desktop with the PostgreSQL and Redis Compose services, or make
  equivalent local services available and configure the backend connection
  URLs without exposing credentials.
- Apply the pending Alembic migrations and verify live PostgreSQL and Redis
  connections before starting Phase 2.11.

Blockers: No local PostgreSQL or Redis services are available in the current
environment.

Next action: Make PostgreSQL and Redis services available, then complete the
live migration and connectivity checks.

### DOC-LOCATION-001 — Place the Phase 2.3 guide in its documentation location

Status: Complete

Phase: Documentation organization

Last updated: 2026-11-21

Completed work:

- Moved the Phase 2.3 database explanation out of the repository root into
  `docs/guides/phase-2.3-database-setup.md`.
- Replaced machine-specific absolute links with repository-relative links.
- Added `docs/guides/` to the documented repository layout.
- Confirmed both root and backend `.env.example` files are specified by the
  master plan and configuration tests, so they remain in place.

Files changed:

- Renamed `explaination.md` to `docs/guides/phase-2.3-database-setup.md`
- `docs/agent-context/PROJECT.md`
- `docs/agent-context/STATUS.md`

Verification:

- Confirmed the destination exists and the root-level source no longer exists.
- Checked the guide's referenced source files resolve from its new location.
- `git diff --check` passed.

Remaining work for this task:

- None.

Blockers: None.

Next action: Wait for the next approved repository task.
