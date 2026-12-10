# Chatbot Platform

A self-hosted chatbot backend and TypeScript SDK for embedding chat in a host
application. Each backend installation has one operator who configures and owns
its bots. Visitors can chat anonymously or through an authenticated host
application account.

- [`backend/`](backend/) contains the FastAPI app, Alembic migrations, knowledge
  base CLI, and Python tests.
- [`sdk/`](sdk/) contains the headless TypeScript client, widget shell,
  transport, conversation state, events, and tests.
- [`docker-compose.yml`](docker-compose.yml) runs local PostgreSQL 16 with
  pgvector and Redis 7. Run FastAPI separately with Python.
- [`demo/`](demo/) contains the package scaffold for the Phase 6 demo.

## Current implementation status

Phases 1–4 are implemented and verified through the headless SDK. The backend
provisions the operator and default bot, issues scoped SDK sessions, enforces
Redis request limits, stores conversations in PostgreSQL, and retrieves
knowledge for the selected bot before generating replies. The headless SDK
handles message exchange, events, and authenticated conversation resumption.

On December 9, 2026, 213 backend tests, 79 SDK tests, and all 16 live acceptance
groups passed. The live run used real HTTP, PostgreSQL with pgvector, and Redis,
with test doubles for generation and embeddings. Type checking, lint, and SDK
builds also passed. See the [verification report](docs/reports/PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md).

Phases 5.1 and 5.2 add the `<chatbot-widget>` shell and a scrollable message list
connected to the headless client. Phase 5.3 adds message input. The demo and
package-root `Chatbot` export are in Phase 6.

## Run the backend locally

Use Docker Compose and Python 3.12 or newer. Activate a Python virtual
environment. For a fresh checkout, copy [`.env.example`](.env.example) to
`.env` at the repository root. Set `OPERATOR_EMAIL`, a first-startup
`OPERATOR_BOOTSTRAP_PASSWORD`, and independent random values for `JWT_SECRET`,
`SESSION_TOKEN_SECRET`, and `INSTALLATION_API_KEY`. The signing secrets and
installation key each require at least 32 characters. The example database URLs
point to the local Compose services. Set `ALLOWED_ORIGINS` to the origins that
will host the SDK. For bootstrap and key rotation, see the
[operator setup guide](docs/guides/phase-2.11-operator-setup.md).

From the repository root, start the databases and wait until both are healthy.

```sh
docker compose up -d postgres redis
docker compose ps
```

Install the backend, apply migrations, and start FastAPI.

```sh
cd backend
python -m pip install -e ".[dev]"
python -m alembic upgrade head
python -m app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/api/v1/health` for `{"status":"ok"}` and open
`http://127.0.0.1:8000/docs` for the API reference.

## Chat and knowledge configuration

The chat route currently uses OpenAI. Set `OPENAI_API_KEY` and `OPENAI_MODEL`
in the backend environment for real chat responses. Adapters for Gemini, Claude,
and OpenRouter are implemented. Switch providers by selecting the adapter at
the [backend call site](backend/app/api/v1/chat.py) and setting that adapter’s
key and model in the backend environment.

Operators can manage `.txt`, `.md`, text-based `.pdf`, and supported `.json`
documents through the operator JWT API or `python -m app.kb` from `backend/`.
Set `EMBEDDING_PROVIDER` for indexing and retrieval. Available choices are
`openai`, `gemini`, `qwen3_local`, and `openai_compatible`. The in-process Qwen3
option requires the optional `local-embeddings` extra. See the
[knowledge base configuration](docs/agent-context/DECISIONS.md#knowledge-base).

A trusted host backend requests short-lived SDK tokens and passes them to the
client. Keep provider keys, installation credentials, and platform JWTs on the
server. The [master plan](MASTER_IMPLEMENTATION_PLAN.md#api-contract) lists the
available endpoints.

## Run checks

From `backend/`, run `python -m pytest -q`. From the repository root, use Node.js
24, the version used in CI, to run the SDK checks.

```sh
cd sdk
npm install
npm run typecheck
npm test
npm run build
```

Run `npm run test:widget` from `sdk/` for the focused browser checks. Install
the Playwright browser with `npm exec playwright install chromium`, or set
`PLAYWRIGHT_CHANNEL=chrome` to use an installed Chrome browser.

For the combined backend and headless SDK test against real local services,
follow the [live acceptance guide](docs/guides/phase-1-to-4-live-tests.md).
It also documents the Linux container used when Windows blocks the native
Psycopg driver.

## Project plan

The [master implementation plan](MASTER_IMPLEMENTATION_PLAN.md) defines the
phase order and deliverables. See [implementation status](docs/agent-context/STATUS.md)
for phase evidence and the [implementation audit](docs/reports/IMPLEMENTATION_AUDIT_2026-12-08.md)
for outstanding findings and follow-ups.
