# Chatbot Platform

This repository contains the planned chatbot platform monorepo:

- `backend/` — FastAPI API and backend contracts
- `sdk/` — TypeScript SDK package
- `demo/` — local SDK demo application
- `docker-compose.yml` — local PostgreSQL and Redis infrastructure

## Current implementation status

The repository is in Phase 2. Phase 2.11 operator setup, installation-key
authentication, and conversation routes are implemented and verified. AI calls
and the working SDK client/widget are still planned. See
[`docs/agent-context/STATUS.md`](docs/agent-context/STATUS.md) for verification
details and pending infrastructure checks.

The MVP deployment model is one operator per self-hosted installation. The
operator owns/configures the bot; visitors to the operator's host applications
are chat users, not bot owners. See the
[`Phase 2.11 operator setup guide`](docs/guides/phase-2.11-operator-setup.md)
for bootstrap and installation-key rotation.

The MVP also includes an operator-managed knowledge base for each bot. The
backend will retrieve relevant bot-specific content for chat responses. The
ingestion workflow and underlying storage, embedding, and retrieval choices are
still to be designed; this feature is not implemented yet.

## Local infrastructure

Start PostgreSQL and Redis:

```bash
docker compose up -d postgres redis
```

The local services use development-only credentials from
`docker-compose.yml`. Do not reuse them outside local development.

## Backend setup

```bash
cd backend
python -m pip install -e ".[dev]"
```

Provider adapters for OpenAI, Gemini, Claude, and OpenRouter are planned but
not implemented yet. Add the official provider package when its adapter is
implemented.

## SDK setup

```bash
cd sdk
npm install
npm run build
```

## Authoritative plan

Implementation follows [`MASTER_IMPLEMENTATION_PLAN.md`](MASTER_IMPLEMENTATION_PLAN.md)
phase by phase. Known technical debt is tracked in
[`docs/reports/TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md`](docs/reports/TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md)
and will be resolved after the planned implementation is complete.
