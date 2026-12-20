# Phase 3.3 — Verify the knowledge base

Use PowerShell 7.4+ from the repository root. Follow the
[local setup](local-development-commands.md) first. Routine checks use
provider doubles. Use the [live acceptance guide](phase-1-to-4-live-tests.md)
for the separate disposable stack and its current runner limitation.

## 1. Verify migrations

For the running Compose API use `docker compose exec -T api python -m alembic current`.
The API applies pending migrations on startup. For a host backend, activate its
Python environment and run the following against the configured local database.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    docker compose up -d --wait postgres redis
    python -m alembic -c backend/alembic.ini upgrade head
    python -m alembic -c backend/alembic.ini current
}
```

Revision `20261203_03` introduced the knowledge tables. The expected current
revision is `20261220_05 (head)`, which also includes `chat_requests` and
nullable `knowledge_documents.embedding_fingerprint`.

### Optional: verify `pgvector` extension and KB tables in PostgreSQL

```powershell
docker compose exec -T postgres psql -U postgres -d chatbot -c "\dx"
docker compose exec -T postgres psql -U postgres -d chatbot -c "\dt"
```

Expected: `vector` extension listed under `\dx`, and `knowledge_documents` + `knowledge_chunks` listed under `\dt`.

---

## 2. Run automated checks

Use the activated development environment with the backend installed.
The block stops at the first failure and restores the working directory.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $true
    Push-Location backend
    try {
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
        python -m app.kb --help
    } finally {
        Pop-Location
    }
}
```

## 3. Check the CLI in Docker

```powershell
docker compose exec -T api python -m app.kb --help
docker compose exec -T api python -m app.kb list --bot-id 00000000-0000-0000-0000-000000000002
```

The list command reads the startup bot's documents. Listing and deletion need
no embedding provider. For ingestion, reindexing or retrieval that computes
embeddings, configure `EMBEDDING_PROVIDER` and its credentials or model.
Hosted calls may incur charges. For chat-based retrieval checks, disable
`DEMO_REPLIES` and restart the API first. See the [CLI examples](../../README.md#knowledge-base-cli-python--m-appkb).
