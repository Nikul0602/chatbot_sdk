## What Phase 2.3 adds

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

[base.py](/D:/YT/SDK/backend/app/database/base.py) defines the common SQLAlchemy base class. The models inherit from it, so SQLAlchemy can collect their table definitions in one metadata object.

[session.py](/D:/YT/SDK/backend/app/database/session.py) creates a shared asynchronous database engine and session factory. The `get_session()` dependency opens a session for a request and closes it afterward. The engine is configured from `DATABASE_URL`.

### 2. The four database models

The files in [backend/app/models](/D:/YT/SDK/backend/app/models/__init__.py) describe the database tables:

- **User** stores account details, including a unique email and hashed password.
- **Bot** stores a user-owned chatbot’s name, system prompt, model, and JSON configuration.
- **Conversation** connects a bot to an optional platform user or external user ID.
- **Message** stores conversation messages, their role and content, and optional provider message ID.

The models define how those records relate. For example, a conversation belongs to a bot and can have many messages. The required indexes are included to help find conversations by bot or user, and messages by conversation or creation time.

The conversation’s JSON field is called `conversation_metadata` in Python because SQLAlchemy already reserves `metadata` for its own table definitions. In the database, its column is still named `metadata`.

### 3. Database migrations

[alembic.ini](/D:/YT/SDK/backend/alembic.ini) and [env.py](/D:/YT/SDK/backend/app/migrations/env.py) configure Alembic to use the async PostgreSQL setup and the models’ metadata.

The initial migration, [20261104_01_initial_schema.py](/D:/YT/SDK/backend/app/migrations/versions/20261104_01_initial_schema.py), contains the instructions to create the four tables, their relationships and constraints, and the required indexes. It also includes downgrade instructions to remove them.

### 4. What was verified

The tests check the model definitions, required indexes, session cleanup using a fake session, and the migration’s PostgreSQL SQL output in offline mode. The full backend test suite passed: **18 tests**. Ruff and the app’s mypy check also passed.

The migration has **not** yet been applied to a running PostgreSQL database. That verification remains pending because Docker checks were deferred.