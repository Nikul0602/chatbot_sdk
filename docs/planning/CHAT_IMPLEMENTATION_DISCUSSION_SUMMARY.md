# Chatbot SDK Implementation Discussion Summary

> Historical planning input. Use the [master plan](../../MASTER_IMPLEMENTATION_PLAN.md)
> for current scope, the [README](../../README.md) for setup and the
> [status record](../agent-context/STATUS.md) for implementation evidence.

## Purpose

This document records the project, architecture, documentation, dependency, and
implementation decisions discussed for the Chatbot SDK repository.

## Documentation review

The following documents were reviewed as the original project-planning sources:

- `CHATBOT_SDK_IMPLEMENTATION_PLAN.md`
- `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md`
- `../reports/MVP_REMAINING_ISSUES_REPORT.md`

The review found technical documentation issues including:

- Conflicting SDK and backend API contracts
- Incomplete authentication and conversation-ownership rules
- Ambiguous session-token claims
- Incomplete transaction and retry behavior
- Missing idempotency protection
- Undefined conversation-reset semantics
- Unsafe or ambiguous conversation persistence scope
- Incomplete streaming, error, health, pagination, and context-limit contracts
- Race-prone default-bot initialization
- Incomplete Docker and dependency instructions
- Placeholder package and publishing instructions
- Missing implementation deliverables in the original repository

The detailed evidence is recorded in
`../reports/TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md`.

## Master plan

`../../MASTER_IMPLEMENTATION_PLAN.md` was created by consolidating the two primary
planning documents. It is the implementation authority and defines the phase
order, architecture, repository structure, contracts, testing strategy, and
definition of done.

The earlier planning documents remain reference material. They do not override
the master plan.

## Agreed architecture

The project is a self-hosted chatbot platform. A user or organization clones or
installs the repository, configures its backend, and uses the SDK in its own
application.

The planned architecture is:

```text
Host application
      |
TypeScript SDK and optional Web Component widget
      |
FastAPI backend
   |       |       |
PostgreSQL Redis AI provider adapters
```

The platform does not include a separate customer dashboard or administration
frontend in the MVP. The SDK may still contain an embeddable browser widget.

Responsibilities:

- TypeScript SDK: browser integration, UI state, conversation state, transport,
  and events
- FastAPI backend: authentication, authorization, validation, AI calls,
  persistence, and normalized provider behavior
- PostgreSQL: durable users, bots, conversations, and messages
- Redis: rate limiting and temporary state
- Provider adapters: provider-specific AI communication behind a common contract

## AI provider direction

The planned provider adapters are:

- OpenAI
- Gemini
- Claude
- OpenRouter

The provider implementation should be backend-based and normalized behind a
common internal interface. A deployer supplies provider credentials through
backend environment variables or deployment secrets.

Provider keys must not be placed in browser SDK options, browser bundles,
source control, logs, or API error responses.

End-user provider choice may be supported through backend configuration, but the
browser must not receive private provider credentials.

## Validation and dependency decisions

- Use Pydantic models at backend API boundaries wherever applicable.
- Authentication email fields should use Pydantic `EmailStr` when finalized.
- `email-validator` will be required when `EmailStr` is introduced.
- Keep dependency version ranges rather than exact pins.
- Use upper bounds where appropriate to avoid unintended major-version breaks.
- Add provider SDKs when the provider-adapter implementation is approved.
- Add optional testing helpers such as `respx`, `pytest-httpx`, or
  `asgi-lifespan` when the relevant tests require them.

## Implementation workflow decision

Implementation proceeds one approved phase or sub-phase at a time. A phase must
be verified before moving to the next phase, and no later phase should begin
automatically.

The documentation issues identified in the audit are intentionally carried as
known technical debt during implementation of the master plan. They will be
resolved after the planned implementation unless the project priorities change.

The system is not considered production-ready until the critical and high-
severity issues are resolved.

## Phase 1 progress

### 1.1 Monorepo scaffold

Implemented. The repository already had Git, so no new Git initialization was
needed.

### 1.2 Docker Compose

Implemented configuration for:

- PostgreSQL 16
- Redis 7
- Localhost-bound ports
- Named PostgreSQL volume
- PostgreSQL and Redis health checks

Docker was unavailable in the working environment, so the Compose startup
command was not verified.

### 1.3 Backend project configuration

Implemented:

- `backend/pyproject.toml`
- Root `requirements.txt`
- Runtime dependency ranges
- Development and testing dependency ranges
- Ruff configuration
- mypy configuration
- pytest configuration

The provider SDK is intentionally pending provider-adapter implementation. The
project virtual environment did not bootstrap pip, so dependency installation
was not verified.

### 1.4 SDK project configuration

Created:

- `sdk/package.json`
- `sdk/tsconfig.json`
- `sdk/tsup.config.ts`
- `sdk/src/index.ts`
- `sdk/src/types.ts`
- `demo/package.json`

Node.js and npm were unavailable, so SDK installation, tests, and build were not
verified.

### 1.5 Contracts

Initial SDK public types and backend Pydantic schemas were created. They are
contract scaffolding and do not yet represent a running backend or SDK.

### 1.6 CI skeleton

A GitHub Actions workflow was created for backend checks and SDK checks. It has
not yet run successfully in this environment.

## Verification completed

The following checks passed:

- Python source compilation for the initial backend package
- JSON configuration validation
- TOML configuration validation
- Dependency consistency check between `requirements.txt` and
  `backend/pyproject.toml`
- `git diff --check`

The following tools were unavailable during verification:

- Docker / Docker Compose
- Node.js / npm
- Installed `ruff`
- Installed `mypy`
- Installed `pytest`

## Current state

- Documentation audit: complete
- Technical issue report: created
- Master implementation plan: reviewed and authoritative
- Context and dependency scaffolding: created
- Phase 1: in progress and not fully verified
- Phase 2: not started
- Critical and high-severity documentation issues: intentionally carried forward
- Production readiness: not reached

## Next actions

1. Complete and verify the remaining Phase 1 configuration items.
2. Resolve environment limitations for Docker, Node/npm, and Python tooling.
3. Review the Phase 1 contracts before beginning backend implementation.
4. Begin Phase 2 only after explicit approval.
5. Resolve the tracked technical issues after the master-plan implementation,
   unless reprioritized earlier.

