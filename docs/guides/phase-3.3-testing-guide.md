# Phase 3.3 — Knowledge-Base Verification & Testing Guide

Run these PowerShell commands whenever you want to verify the Phase 3.3 (`pgvector` + knowledge-base) implementation, migrations, tests, and static checks.

> **Prerequisites**
> - Docker Desktop is running.
> - Your repository virtual environment `(venv)` is activated (or replace `python` with `..\venv\Scripts\python.exe`).
> - No `.env` changes are required for migrations, mocked tests, Ruff, or Mypy.

---

## 1. Recreate PostgreSQL with `pgvector/pgvector:pg16` & apply migrations

Your existing `postgres_data` Docker volume stays intact when recreating the `postgres` container with `pgvector/pgvector:pg16`.

```powershell
Set-Location D:\YT\SDK

# Recreate Postgres with pgvector/pgvector:pg16 and ensure Redis is running
docker compose up -d postgres redis
docker compose ps

# Apply the Phase 3.3 migration (20261203_03)
Push-Location D:\YT\SDK\backend
python -m alembic upgrade head
python -m alembic current
Pop-Location
```

Expected `alembic current` output: `20261203_03 (head)`.

### Optional: verify `pgvector` extension and KB tables in PostgreSQL

```powershell
docker compose exec -T postgres psql -U postgres -d chatbot -c "\dx"
docker compose exec -T postgres psql -U postgres -d chatbot -c "\dt"
```

Expected: `vector` extension listed under `\dx`, and `knowledge_documents` + `knowledge_chunks` listed under `\dt`.

---

## 2. Run focused Phase 3.3 tests, full suite, Ruff, and Mypy

```powershell
Push-Location D:\YT\SDK\backend

# Focused Phase 3.3 unit and integration tests
python -m pytest -p no:cacheprovider `
  tests/unit/test_embedding_provider.py `
  tests/unit/test_knowledge_chunking.py `
  tests/unit/test_knowledge_service.py `
  tests/unit/test_database.py `
  tests/unit/test_config.py `
  tests/integration/test_knowledge_api.py -v

# Full backend test suite
python -m pytest -p no:cacheprovider -q

# Linting and strict type checking
python -m ruff check app tests
python -m mypy --config-file pyproject.toml app

Pop-Location
```

---

## 3. Optional: local CLI check (`python -m app.kb`)

```powershell
Push-Location D:\YT\SDK\backend
python -m app.kb --help
Pop-Location
```

> **Note for live ingestion/retrieval:** Listing (`list`) and deletion (`delete`) work without an embedding provider. Live `ingest`, `reindex`, and `query` calls require setting `EMBEDDING_PROVIDER` (and its key or `EMBEDDING_BASE_URL`) in `.env`.
