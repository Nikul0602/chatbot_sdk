# Chatbot Platform

This repository contains the planned chatbot platform monorepo:

- `backend/` — FastAPI API and backend contracts
- `sdk/` — TypeScript SDK package
- `demo/` — local SDK demo application
- `docker-compose.yml` — local PostgreSQL and Redis infrastructure

## Current implementation status

Phase 1 is being implemented from `MASTER_IMPLEMENTATION_PLAN.md`.
The current phase defines project configuration and API contracts. Runtime
backend, SDK, and widget behavior will be added in later phases.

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

The selected AI provider SDK is intentionally not installed yet because the
master plan does not select a provider. Add the provider package when the AI
integration phase begins.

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
