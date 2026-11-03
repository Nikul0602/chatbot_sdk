# MVP Remaining Issues Report

## Status

The core MVP architecture is resolved. One major decision remains before the
project tree is created, along with four optional hardening items.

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
