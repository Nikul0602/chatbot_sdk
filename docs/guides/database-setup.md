# Phase 2.3: Database Setup

Phase 2.3 gives the backend a way to describe its database, open database sessions, and create its tables through migrations.

The flow is:

```text
FastAPI request
    → get_session()
        → AsyncSession
            → PostgreSQL
```

Alembic handles creating or changing the database schema separately from handling requests.

### 1. Shared database foundation

[base.py](../../backend/app/database/base.py) defines the common SQLAlchemy base class. The models inherit from it, so SQLAlchemy can collect their table definitions in one metadata object.

[session.py](../../backend/app/database/session.py) creates a shared asynchronous database engine and session factory. The `get_session()` dependency opens a session for a request and closes it afterward. The engine is configured from `DATABASE_URL`.

### 2. Database models

The files in [backend/app/models](../../backend/app/models/__init__.py) describe the database tables:

- **User** stores account details, including a unique email and hashed password.
- **Bot** stores a user-owned chatbot’s name, system prompt, model, and JSON configuration.
- **Conversation** links a bot to a platform user, verified external user or anonymous session.
- **Message** stores conversation messages, their role and content, and optional provider message ID.
- **KnowledgeDocument** holds the normalized source and indexing metadata.
- **KnowledgeChunk** stores one indexed passage with its bot, document and vector.
- **ChatRequest** tracks the request ID, content hash, active lease and saved
  message pair for retries within a conversation.

The models define how those records relate. For example, a conversation belongs to a bot and can have many messages. The required indexes are included to help find conversations by bot or user, and messages by conversation or creation time.

The conversation’s JSON field is called `conversation_metadata` in Python because SQLAlchemy already reserves `metadata` for its own table definitions. In the database, its column is still named `metadata`.

### 3. Database migrations

[alembic.ini](../../backend/alembic.ini) and [env.py](../../backend/app/migrations/env.py) configure Alembic to use the async PostgreSQL setup and the models’ metadata.

The initial migration, [20261104_01_initial_schema.py](../../backend/app/migrations/versions/20261104_01_initial_schema.py), contains the instructions to create the four tables, their relationships and constraints, and the required indexes. It also includes downgrade instructions to remove them.

The [later revisions](../../backend/app/migrations/versions/) add the following.

| Revision | Change |
|---|---|
| `20261116_02` | Anonymous external session ID on conversations |
| `20261203_03` | pgvector extension, knowledge documents, chunks and HNSW index |
| `20261211_04` | Conversation-scoped chat requests for idempotent sends |
| `20261220_05` | Nullable `knowledge_documents.embedding_fingerprint` for vector-space compatibility checks (current head) |

### 4. Apply and verify

The Compose `api` service runs `python -m alembic upgrade head` before FastAPI.
Check it from the root with `docker compose exec -T api python -m alembic current`.
For host Python, [apply the migrations manually](postgresql-redis-docker-setup.md#5-apply-and-inspect-the-database-migrations)
before starting the application.

The initial Phase 2.3 tests covered models, indexes, session cleanup and offline
SQL generation. Subsequent PostgreSQL runs verified fresh upgrades and
upgrades from `20261203_03` to `20261211_04` and `20261211_04` to
`20261220_05` (including downgrade/re-upgrade). See `AUDIT-005`, `AUDIT-008`,
and `LOCAL-API-001` in the [status record](../agent-context/STATUS.md).
