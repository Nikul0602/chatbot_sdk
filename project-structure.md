# Project structure

Start with the [quick start](README.md#quick-start) or the
[local PowerShell commands](docs/guides/local-development-commands.md).
This map highlights tracked entry points. Generated packages, caches,
virtual environments and local secrets are omitted.

| Area | Entry points | Responsibility |
|---|---|---|
| Local services | [Compose](docker-compose.yml), [settings template](.env.example) | PostgreSQL with pgvector and Redis, plus optional API and demo profiles |
| Backend | [Application](backend/app/main.py), [launcher](backend/app/__main__.py), [Dockerfile](backend/Dockerfile) | FastAPI startup, middleware and local server |
| HTTP contracts | [Routes](backend/app/api/v1/), [dependencies](backend/app/api/dependencies.py), [schemas](backend/app/schemas/), [error contract](docs/guides/api-error-contract.md) | Operator login, SDK sessions, health, conversations, chat and knowledge |
| Backend logic | [Services](backend/app/services/), [integrations](backend/app/integrations/), [settings](backend/app/core/config.py) | Authentication, limits, chat, retrieval, Redis and provider adapters |
| Storage | [Models](backend/app/models/), [database](backend/app/database/), [revisions](backend/app/migrations/versions/) | SQLAlchemy sessions, repositories and Alembic migrations |
| Knowledge management | [CLI](backend/app/kb.py), [guide](docs/guides/knowledge-base-design.md) | Operator ingestion, indexing, deletion and retrieval |
| SDK | [Guide](sdk/README.md), [exports](sdk/src/index.ts), [client](sdk/src/client.ts), [transport](sdk/src/transport.ts), [types](sdk/src/types.ts) | Private TypeScript package, session lifecycle and HTTP requests |
| Widget | [UI](sdk/src/ui/), [bridge](sdk/src/client_bridge.ts) | Shadow DOM, transcript, composer and client state |
| Demo | [Page](demo/index.html), [browser entry](demo/src/main.ts), [session handler](demo/server/session.mjs), [Vite config](demo/vite.config.mjs), [Dockerfile](demo/Dockerfile) | Local widget example with a server-side token exchange |
| Checks | [Python](backend/tests/), [SDK](sdk/tests/), [demo](demo/tests/), [CI](.github/workflows/ci.yml) | Unit, integration, package, browser and opt-in live checks |

The backend declares dependencies in [pyproject.toml](backend/pyproject.toml)
and pins standard runtime and development versions in [constraints.txt](backend/constraints.txt).
The [SDK](sdk/package.json) and [demo](demo/package.json) have separate npm
lockfiles. Build the SDK before running the demo from source.

## Documentation

- [Master plan](MASTER_IMPLEMENTATION_PLAN.md) defines scope and phase order.
- [Status](docs/agent-context/STATUS.md) records current status and evidence (historical logs in [docs/archive/](docs/archive/)).
- [Guides](docs/guides/) cover local setup, operations and tests.
- [Reports](docs/reports/README.md) distinguish historical results from open findings.
- [Planning inputs](docs/planning/README.md) preserve earlier proposals.
- [Agent instructions](AGENTS.md) and [repository context](docs/agent-context/README.md)
  describe the working conventions.
