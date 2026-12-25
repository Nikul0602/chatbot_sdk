# MVP Remaining Issues Report

## Current context

This report preserves the original design questions. As of December 16, 2026,
the implementation addresses several of them.

- The [Compose API](../../docker-compose.yml) applies Alembic migrations before
  starting FastAPI. [Host development](../guides/local-development-commands.md)
  runs migrations explicitly. Cloud deployment is out of scope (public GitHub
  release only, decided 2026-12-25).
- [ChatService](../../backend/app/services/chat_service.py) leases a request
  ID within a conversation, calls providers outside write transactions and
  saves both messages together. A completed retry with the same content
  returns the saved pair. Completed replays and `409` conflicts bypass AI
  request quota charging (`AUDIT-031`, resolved 2026-12-20).
- The [implementation audit](audit/IMPLEMENTATION_AUDIT_2026-12-08.md) tracks
  remaining findings and verification gaps (`AUDIT-029` embedding timeouts and
  off-loop parsing were resolved and live-verified on 2026-12-20). Local Docker
  verification does not establish production readiness.

## Original assessment

The original review identified one migration decision and four optional
hardening items before the project tree existed.

## Major remaining decision

### Database migration startup policy

Database schema migrations should run separately before the FastAPI application
starts:

```bash
alembic upgrade head
uvicorn app.main:app
```

Recommended policy:

- Run Alembic migrations explicitly during setup or deployment.
- Let `main.py` initialize the default bot after the database is available.
- Do not run schema-changing migrations automatically from `main.py`.

## Optional hardening items

These do not block the MVP project tree, but should be addressed during
implementation or production hardening.

### 1. AI-provider timeout and retry policy

Define request timeouts, limited retries, and behavior for provider failures so
requests do not remain pending indefinitely.

### 2. Duplicate-message protection

Retries can submit the same message more than once. Consider an idempotency
key or equivalent request-protection mechanism.

### 3. Database transaction behavior

Define how user-message and assistant-message writes behave when one operation
fails. The conversation workflow should avoid inconsistent records.

### 4. Docker Compose API service

Decide whether `docker-compose.yml` runs only PostgreSQL and Redis, or also
runs the FastAPI backend. Running infrastructure services in Docker and
FastAPI locally is acceptable for the MVP.

## Recommendation

Resolve the migration startup policy first. The optional hardening items can be
implemented incrementally without changing the planned top-level project
structure.
