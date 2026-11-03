# Current Repository Status

Last updated: 2026-11-03

## Implementation state

The repository is in Phase 1 of `MASTER_IMPLEMENTATION_PLAN.md`. Some Phase 1
scaffolding and contracts exist; later product phases have not started.

### Observed Phase 1 progress

- **1.1 Monorepo scaffold:** implemented. The repository already had Git; no new
  Git initialization was needed.
- **1.2 Docker Compose:** PostgreSQL 16 and Redis 7 services are defined with
  localhost-bound ports, a named PostgreSQL volume, and health checks. Docker was
  unavailable in the working environment, so the Compose startup command has not
  been verified. Per the user's direction, this runtime check is deferred until
  implementation is complete.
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
- JSON, TOML, and YAML syntax checks for package and workflow configuration
- Static assertions for Phase 1.2 Compose service definitions, Phase 1.4 SDK
  configuration, and CI commands
- `git diff --check`

Unavailable in the working environment and deferred until implementation is
complete at the user's direction:

- Docker / Docker Compose
- Node.js / npm

Backend dependency installation:

- Repository root virtual environment (Python 3.12.9): all 26 declared runtime and development dependencies
  are installed and satisfy the ranges in `backend/pyproject.toml`.
- Virtual environment `pip check`: passed (`No broken requirements found`).
- All 26 declared runtime and development modules imported successfully.
- Ruff 0.17.3 and mypy 1.20.2 run successfully against `backend/app`.
- pytest 8.4.2 and pre-commit 4.7.0 version commands succeeded.

## Current stop condition

Do not start another product implementation sub-phase until the user explicitly
approves it. This context-engineering setup is being created before further
product implementation.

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
