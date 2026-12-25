# Chatbot Platform

A self-hosted chatbot platform with a **Python / FastAPI backend** and an **embeddable TypeScript SDK**. Deployers run the backend on their own infrastructure, retain full server-side control over AI-provider keys, bot prompts, and knowledge bases, and embed chat into any host website or application.

![Chatbot Runtime Architecture](chatbot_runtime_architecture.png)

## System Architecture

- **Host application & trusted backend:** Keeps `INSTALLATION_API_KEY` on the server and requests short-lived, scoped SDK session tokens (`15 minutes`) for anonymous visitors or authenticated host users.
- **Browser SDK (`sdk/`):** Receives only short-lived SDK tokens, manages conversation state and token renewal, and communicates over HTTPS with CORS and `X-Request-ID` correlation. No AI-provider credentials or platform secrets ever reach browser code.
- **FastAPI backend (`backend/`):** Handles operator bootstrap and authentication, session authorization, Redis rate limiting, knowledge retrieval, AI-provider orchestration, and conversation persistence.
- **PostgreSQL 16 + `pgvector`:** Durable source of truth for operators, bots, conversations, messages, idempotent chat requests, and bot-scoped vector embeddings (`knowledge_documents`, `knowledge_chunks`).
- **Redis 7:** Stores active SDK session state, anonymous session expiry tracking, and atomic sliding-window and daily request counters.

---

## Core Features

### Single-Operator Isolation & Security
- **Automatic startup bootstrap:** Provisions the installation operator from `OPERATOR_EMAIL` and `OPERATOR_BOOTSTRAP_PASSWORD` and ensures the default bot (`DEFAULT_BOT_NAME`, `DEFAULT_BOT_MODEL`, `DEFAULT_BOT_SYSTEM_PROMPT`) belongs to that operator.
- **Zero public registration:** Only the configured operator can sign in (`POST /api/v1/auth/login`) to obtain a short-lived (`1 hour`) operator JWT.
- **Installation key rotation:** Trusted host backends authenticate with `INSTALLATION_API_KEY` and support zero-downtime key rotation via `INSTALLATION_API_KEY_PREVIOUS` using constant-time verification.

### Flexible Visitor Sessions
- **Anonymous sessions:** Backed by opaque Redis session IDs with TTL enforcement. Calling `DELETE /api/v1/auth/session` revokes the session and deletes anonymous conversation data immediately, while expired sessions are cleaned up in the background.
- **Authenticated resumption:** Platform users (`user_id`) and host-authenticated users (`external_user_id`) retain saved conversations across visits and can resume them via scoped tokens and SDK `token_provider` callbacks.
- **Proactive session renewal:** Active sessions renew tokens prior to expiration without exposing long-lived credentials to the client.

### Pluggable AI & Embedding Providers
- **LLM provider adapters:** Normalized `LLMProvider` implementations for **OpenAI**, **Google Gemini**, **Anthropic Claude**, and **OpenRouter** live in [`backend/app/integrations/`](backend/app/integrations/). [`backend/app/api/v1/chat.py`](backend/app/api/v1/chat.py) uses `OpenAIProvider` by default; switch providers by instantiating another adapter at the call site and setting its API key and model environment variables.
- **Embedding providers (`EMBEDDING_PROVIDER`):** Supports `openai` (`text-embedding-3-small`), `gemini` (`gemini-embedding-001`), `qwen3_local` (in-process `Qwen/Qwen3-Embedding-0.6B` via the optional `[local-embeddings]` extra), and `openai_compatible` (self-hosted Ollama, vLLM, or TEI servers via `EMBEDDING_BASE_URL`), standardized at `1024` dimensions.

### Bot-Scoped Knowledge Base (RAG)
- **Strict per-bot isolation:** Documents and chunks are indexed in PostgreSQL `pgvector` with a cosine HNSW index and filtered strictly by `bot_id`.
- **Supported document formats:** `.txt`, `.md`, text-based `.pdf` (via `pypdf`), and structured `.json` (`qa_pairs`, `sections`, or plain document payloads) with structure-aware chunking.
- **Configurable guardrails:** Default limits cap documents at `5 MiB` / `500,000` characters / `200` PDF pages, `200` documents and `10,000` chunks per bot, and retrieve up to `top_k=5` chunks with cosine similarity `>= 0.30` (max `6,000` context characters).
- **Grounded prompting:** Retrieved knowledge is passed to the LLM as untrusted reference data to mitigate prompt injection and prevent fabricated facts when no match is found.
- **Dual management interfaces:** Manage documents via protected operator HTTP routes or the local CLI (`python -m app.kb`).

### Reliability, Rate Limiting & SDK
- **Idempotent message delivery:** Conversation-scoped `request_id` tracking (`chat_requests` table) with lease locking replays completed replies on safe retries and returns `409 MESSAGE_IN_PROGRESS` or `409 IDEMPOTENCY_CONFLICT` on concurrent or conflicting retries.
- **Atomic Redis rate limits:** Enforces per-session sliding-window limits (default `25` requests / `60s`) and daily installation caps (default `15,000` requests / UTC day), returning `429 RATE_LIMITED` with `Retry-After`.
- **Input & payload guards:** Rejects blank messages or text over `4,000` characters, enforces a pre-parse `64 KiB` body limit across non-upload HTTP routes (preserving pre-auth bounded multipart uploads for knowledge-base routes), and bounds conversation metadata to `5` nesting levels / `4,096` UTF-8 bytes.
- **TypeScript SDK (`@chatbot-platform/sdk`):** Exports `ApiClient`, `Chatbot`, and shared contracts. `Chatbot` works in Node and can mount a Shadow DOM widget in the browser. Press Enter to send and Shift+Enter to add a newline. The widget shows progress and offers Retry for recoverable failures. End chat revokes the session. Collapsing the widget keeps the session active. [Try the local demo](#5-run-the-local-demo).

---

## Quick Start

For a copyable Windows workflow, use the [PowerShell guide](docs/guides/local-development-commands.md).
For the shortest path, configure the root `.env` and [run the whole demo in Docker](#run-the-whole-demo-in-docker).

### Prerequisites
- **Docker & Docker Compose** can run all four local services, including the demo
- **Python 3.12+** if running the backend directly on the host
- **Node.js 24+** and **npm** if building, testing or running the SDK demo on the host

### 1. Configure environment variables

Create the root `.env` from [`.env.example`](.env.example) if it is missing.
Edit an existing file in place. Host Python also reads `backend/.env`. The
Compose API mounts only the root file.

```sh
test -e .env || cp .env.example .env
```

```powershell
# Windows PowerShell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Set the following values in `.env`. Uncomment the bootstrap password and installation key on first setup.

- `OPERATOR_EMAIL` and `OPERATOR_BOOTSTRAP_PASSWORD` (8 or more characters, at most 72 UTF-8 bytes). Remove only the bootstrap password after the operator is provisioned.
- Independent random strings (>= 32 characters) for `JWT_SECRET`, `SESSION_TOKEN_SECRET`, and `INSTALLATION_API_KEY` (generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `ALLOWED_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]` for both local demo addresses
- For generated replies, set `OPENAI_API_KEY` and `OPENAI_MODEL` (or the credentials/model for your selected LLM adapter)
- `EMBEDDING_PROVIDER` and matching embedding credentials if using bot knowledge bases

### Run the whole demo in Docker

For local testing without AI credentials, set `DEMO_REPLIES=true` in the
root `.env`. The backend answers greetings such as “hey”, “hello” and “hii”
and returns a sample reply for other messages. This applies to all chats
with `DEMO_BOT_ID` (the startup bot by default). Sessions, limits and history
still work. Chat skips knowledge retrieval, embeddings and model calls.
To switch back, configure the provider, set `DEMO_REPLIES=false` (the default)
and restart the API with `docker compose up -d --force-recreate --no-deps --wait api`.

After configuring the root `.env`, stop any host Vite process on port 5173
with Ctrl+C. From the repository root, run one command.

```sh
docker compose up -d --build --wait demo
```

Open [http://localhost:5173](http://localhost:5173) or
[http://127.0.0.1:5173](http://127.0.0.1:5173). This command starts
PostgreSQL, Redis, FastAPI and the demo. FastAPI applies pending migrations to
the existing local database. Docker builds the SDK and demo from their lockfiles
and serves the built page after the API passes its health check. No host npm
commands are required. Rerun the command after code changes.

Use `docker compose --profile demo ps` to check all four services and
`docker compose logs -f demo api` to follow requests. After changing the
root `.env`, run `docker compose up -d --force-recreate --no-deps --wait api demo`.
To stop all four while retaining the database, run `docker compose --profile demo stop`.

The demo server reads `INSTALLATION_API_KEY` from a Compose secret and
uses `http://api:8000` to request sessions. The browser receives the
loopback API address `http://127.0.0.1:8000`. Include both demo origins
in `ALLOWED_ORIGINS`. With sample replies enabled, send `hello` and expect
`Hello! How can I help you?`. Use **End chat** to delete the anonymous chat.
With normal replies enabled, sending a message can incur provider charges.

For live editing with Vite on the host, follow steps 2–5 instead.

### 2. Run the local backend

#### Option A — Run FastAPI, PostgreSQL and Redis in Docker

From the repository root, run the following with Docker Desktop or Docker Engine running.

```sh
docker compose up -d --build --wait api
docker compose --profile api ps
```

The `api` service waits for PostgreSQL and Redis, applies pending Alembic
migrations to the local `chatbot` database and starts FastAPI on
`http://127.0.0.1:8000`. The existing PostgreSQL volume is reused.
This route works without a host Python installation or Windows Psycopg DLLs.

The container mounts the repository root `.env` read-only and uses the
Compose service names `postgres` and `redis` for its connections. Leave the
host URLs in `.env` unchanged. The image includes the standard backend
dependencies. For the optional in-process Qwen model, use option B.

After editing backend code, rerun the build command above. After editing
`.env`, run `docker compose up -d --no-deps --force-recreate --wait api`
and restart the demo. For startup errors, check `docker compose logs api`.
Continue to step 3.

#### Option B — Run FastAPI in a Python virtual environment

From the repository root, start the infrastructure services and wait until both report `healthy`:

```sh
docker compose up -d --wait postgres redis
docker compose ps
```

Create and activate a Python 3.12+ virtual environment, then install the backend package, apply Alembic migrations, and launch Uvicorn:

```sh
cd backend
python -m pip install -c constraints.txt -e ".[dev]"
python -m alembic upgrade head
python -m app --host 127.0.0.1 --port 8000
```

> **Development tips:**
> - Append `--reload` to `python -m app` for auto-reload during local development.
> - `python -m app` automatically selects a Windows-compatible `SelectorEventLoop` so Psycopg works with or without `--reload`.
> - To use in-process `Qwen/Qwen3-Embedding-0.6B` embeddings (`EMBEDDING_PROVIDER=qwen3_local`), install the optional extra with `python -m pip install -c constraints.txt -e ".[dev,local-embeddings]"`. Packages exclusive to this extra resolve separately.

### 3. Verify the running backend
- Liveness probe: `http://127.0.0.1:8000/api/v1/live` (process-only; returns `{"status":"ok"}` without querying backing services)
- Readiness probe: `http://127.0.0.1:8000/api/v1/health` (returns `{"status":"ok"}` when PostgreSQL and Redis respond within `5.0s`, otherwise `503`)
- OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`

### 4. Build the TypeScript SDK

From the repository root in a second terminal, build the local package.

```sh
cd sdk
npm ci
npm run build
```

This outputs ESM (`dist/index.js`), CommonJS (`dist/index.cjs`), and TypeScript
declarations for both entry points. Use `npm run test:package` after the build
to verify the package exports.

For dependency updates, refresh the affected `package-lock.json` from a clean
checkout with `npm install --package-lock-only`. Regenerate the Python runtime
and development constraints from the repository root with `uv pip compile
backend/pyproject.toml --universal --extra dev --no-annotate --output-file
backend/constraints.txt`. Commit the generated files with the manifest changes.

### 5. Run the local demo

Keep the backend running. After step 4, start a terminal at the repository root with Node.js 24 or newer.

```sh
cd demo
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) or
[http://127.0.0.1:5173](http://127.0.0.1:5173) and send a message. Each visit starts an
anonymous chat. **End chat** deletes its history. Reload to start another.
Sending a message to a normally configured backend may incur provider charges.

The local Vite host reads these settings from the repository root `.env`.
Process environment variables take precedence. Restart the demo after changes.

| Setting | Purpose |
|---|---|
| `INSTALLATION_API_KEY` | Required. Use the same server-side credential as FastAPI. |
| `DEMO_API_ENDPOINT` | Optional for host Vite only. Defaults to `http://127.0.0.1:8000`, without `/api/v1`. |
| `DEMO_BOT_ID` | Optional UUID of an existing operator-owned bot. Defaults to the startup bot. Changing this setting does not create a bot. |

The [browser entry](demo/src/main.ts) calls `POST /demo/session` on the same
origin. The [host](demo/server/session.mjs) supplies the configured bot ID
to FastAPI and returns the public API origin, bot ID and short-lived SDK token.
Keep the installation key out of `VITE_*` variables and browser code.

In `demo/`, run `npm test` for the host checks, then `npm run build` and
`npm run preview` to test the built page after stopping the dev server.
Both modes use localhost port 5173. Serving only the static files omits the
session route. This host is for local development only.

### 6. Stop local services

When finished developing locally (retains PostgreSQL volume data):

```sh
docker compose --profile demo stop
```

---

## Using the System

### Knowledge Base CLI (`python -m app.kb`)

Run operator knowledge-base commands from `backend/` against the configured database and embedding provider. On initial startup, the default bot is provisioned with ID `00000000-0000-0000-0000-000000000002`.

```sh
# List documents indexed for a bot
python -m app.kb list --bot-id 00000000-0000-0000-0000-000000000002

# Ingest a .txt, .md, .pdf, or .json document (use --replace to overwrite by filename)
python -m app.kb ingest --bot-id 00000000-0000-0000-0000-000000000002 ./docs.md --metadata '{"topic":"general"}'

# Test bot-scoped retrieval directly
python -m app.kb query --bot-id 00000000-0000-0000-0000-000000000002 "How do I configure rate limits?"

# Re-chunk and re-embed all stored documents for a bot
python -m app.kb reindex --bot-id 00000000-0000-0000-0000-000000000002

# Delete a document and cascade its chunks
python -m app.kb delete --bot-id 00000000-0000-0000-0000-000000000002 --document-id <DOCUMENT_UUID>
```

### API Endpoints Overview

All application endpoints live under `/api/v1` and return normalized `{"error":{"code":"...","message":"..."}}` payloads on failure with `X-Request-ID` correlation headers; OpenAPI advertises `ErrorResponse` for both `409` conflicts and `422` validation errors. See the [API error contract guide](docs/guides/api-error-contract.md) for status and `ChatbotErrorCode` mappings.

| Area | Method & Path | Auth | Purpose |
|---|---|---|---|
| **Health** | `GET /api/v1/live` | Public | Process-only liveness probe (`{"status":"ok"}`) |
| | `GET /api/v1/health` | Public | Readiness probe verifying PostgreSQL and Redis within `5.0s` |
| **Operator Auth** | `POST /api/v1/auth/login` | Operator credentials | Issue a 1-hour operator platform JWT |
| **SDK Sessions** | `POST /api/v1/auth/session_token` | `INSTALLATION_API_KEY` or operator JWT | Issue a 15-minute bot- and actor-scoped SDK token |
| | `POST /api/v1/auth/session_token/refresh` | SDK token | Renew an active session token |
| | `DELETE /api/v1/auth/session` | SDK token | Revoke session (deletes anonymous chat history; preserves authenticated history) |
| **Conversations & Chat** | `POST /api/v1/conversations` | SDK token | Create a new conversation (`201`) |
| | `GET /api/v1/conversations/{id}/messages` | SDK token | Fetch one page of authorized history with optional `limit` and `before` |
| | `POST /api/v1/conversations/{id}/messages` | SDK token | Send a message (supports `request_id` idempotency) and get `{user_message, assistant_message}` |
| **Knowledge Management** | `GET \| POST /api/v1/bots/{bot_id}/knowledge/documents` | Operator JWT | List or upload `.txt`/`.md`/`.pdf`/`.json` documents |
| | `GET \| PUT \| DELETE /api/v1/bots/{bot_id}/knowledge/documents/{document_id}` | Operator JWT | Inspect, replace, or delete a document |
| | `POST /api/v1/bots/{bot_id}/knowledge/reindex` | Operator JWT | Reindex all stored documents for a bot |

### Request limits and history

Operator login counts attempts in separate 60-second Redis windows. The defaults
are 10 per client IP, 5 per normalized email, and 60 per installation. Configure
them with `LOGIN_ATTEMPTS_PER_IP`, `LOGIN_ATTEMPTS_PER_EMAIL`, and
`LOGIN_ATTEMPTS_PER_INSTALLATION`. Only trust forwarded client addresses from
known reverse proxies. Login and session limits return `429` with `Retry-After`
or `503` when Redis cannot enforce the limit.

Conversation creation, history reads, sends and token refresh share the same
session and installation limits. When a send includes `request_id`, the API
checks existing `ChatRequest` state first so completed idempotent replays,
`409 MESSAGE_IN_PROGRESS`, and `409 IDEMPOTENCY_CONFLICT` do not consume
session or daily AI quota; new sends and failed/expired-lease retries still
consume allowance before reserving a lease. To retry safely, reuse the UUID and
content for the same conversation with
`client.sendMessage(id, content, requestId)` or
`bot.send_message(content, requestId)`. The widget reuses the ID on Retry.

`ANONYMOUS_MAX_LIFETIME_SECONDS` defaults to 86,400 seconds (24 hours) and
must be at least 900. Refresh can shorten the last token to meet this deadline.
Anonymous sessions created before this change remain valid until their existing
expiry and cannot renew. Authenticated sessions retain their renewal policy.

Knowledge uploads and replacements require operator authentication before
multipart parsing. The file limit is `KB_MAX_DOCUMENT_BYTES`. The entire body
may use up to 64 KiB more for metadata and multipart framing; malformed multipart
requests or `metadata` parts over 64 KiB return normalized `400 INVALID_REQUEST`.

The widget and headless client initially load the latest 100 messages.
`ApiClient.getMessages(id, { limit, before })` returns a chronological array.
Choose 1–200 messages per page and pass the first message ID as `before` to
read the next older page. An unknown or foreign cursor ID yields an empty page.
Omit `before` to start with the newest page. Re-mounting within the same document
preserves UI state; mounting into another `Document` creates a fresh widget
element preserving `isOpen` and synced store messages without copying an
unsubmitted textarea draft.

Generation reads at most 20 recent turns and budgets 32,000 characters for
the formatted instructions, knowledge, latest input, history, and a 4,000-character
reply reserve. Older turns are dropped from the prompt only. Character counts
approximate model capacity and cannot guarantee a provider-specific token limit.

### Host Backend & SDK Integration Flow

1. **Server-side token minting:** Your trusted host backend requests a short-lived SDK token for a visitor (omit `external_user_id` for anonymous visitors, or include a server-verified `external_user_id` and optional `conversation_id` to resume an authenticated chat):

```sh
curl -X POST http://127.0.0.1:8000/api/v1/auth/session_token \
  -H "Authorization: Bearer $INSTALLATION_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"bot_id":"00000000-0000-0000-0000-000000000002"}'
```

2. **Browser client usage.** Pass the returned `session_token` to `ApiClient` or `Chatbot` from `@chatbot-platform/sdk`.

```ts
import { ApiClient } from "@chatbot-platform/sdk";

const client = new ApiClient({
  endpoint: "http://127.0.0.1:8000",
  bot_id: "00000000-0000-0000-0000-000000000002",
  token: sessionToken,
});

const { conversation_id } = await client.createConversation();
const reply = await client.sendMessage(conversation_id, "Hello!");
console.log(reply.assistant_message.content);
```

### Mounting the widget

Create a `Chatbot` from the package root with the short-lived session token
issued by your host backend. Call `mount("#chatbot")`
after the target is in the document, or pass an `HTMLElement` directly.

```html
<div id="chatbot"></div>
```

```ts
import { Chatbot } from "@chatbot-platform/sdk";

const bot = new Chatbot({
  endpoint: "http://127.0.0.1:8000",
  bot_id: botId,
  token: sessionToken,
  welcome_message: "Hi! How can I help?",
});
bot.mount("#chatbot");
bot.open();
```

The widget starts collapsed unless you set `initially_open: true`. Use
`open()`, `close()`, or `toggle()` to control the panel. Closing it preserves
the conversation. Use `destroy()` when removing the widget to release SDK
listeners and cancel pending requests. To end the session, use the widget's **End chat** button or await
`bot.end_session()`.

### Widget theme

Set `theme` in `ChatbotOptions` to customize `primary_color`, `background_color`,
`text_color`, `border_radius`, `width`, and `height`. The widget defaults to
inline placement. Set `position` to `bottom_left` or `bottom_right` to dock it
in a viewport corner. You can also set `--chatbot-*` custom properties on
`<chatbot-widget>` from the host page.

Check custom palettes for at least 4.5:1 contrast for regular text and 3:1 for
control boundaries and focus indicators. See the W3C guidance on
[text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
and [control contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html).

### Widget keyboard controls

Use Tab and Shift+Tab to move through the widget and back to the host page.
Enter or Space activates a focused button. Escape from inside the open widget
closes the panel and returns focus to the launcher.

---

## Testing & Verification

### Backend checks (`backend/`)

```sh
cd backend
python -m ruff check app tests
python -m mypy app
python -m pytest -q
```

### SDK checks (`sdk/`)

```sh
cd sdk
npm run typecheck
npm test
npm run build
npm run test:package

# Focused Playwright widget browser tests
npm exec playwright install chromium   # or set PLAYWRIGHT_CHANNEL=chrome
npm run test:widget
```

### Demo checks (`demo/`)

After building the SDK, run these from the repository root. The build runs
the TypeScript check before Vite bundles the page.

```sh
cd demo
npm ci
npm test
npm run build
```

### Verification Scope Note

Automated tests and local live-stack acceptance runs use deterministic AI-provider test doubles or `DEMO_REPLIES=true` so no paid provider calls are made during routine checks. A real external AI-provider smoke test (`AUDIT-042`) has not been executed yet; run a bounded check with your configured LLM and embedding provider credentials before serving real traffic.

### Live-stack acceptance suite

The [live acceptance guide](docs/guides/phase-1-to-4-live-tests.md) covers
the HTTP and headless SDK checks, Phase 5 widget and Phase 6 demo. All use
PostgreSQL/`pgvector` and Redis with deterministic provider doubles.
The Phase 1–4 backend check dynamically targets the current Alembic head
(`20261220_05`, eight public tables plus `knowledge_documents.embedding_fingerprint`)
and passed all 10 backend acceptance groups on 2026-12-20; see
[AUDIT-032](docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-032--phase-14-live-runner-expects-the-previous-schema).
The Phase 5 and 6 browser flows run independently.

---

## Repository Layout & Documentation

```text
.
├── backend/                # FastAPI app, Alembic migrations, KB CLI, and Python tests
├── sdk/                    # TypeScript SDK (@chatbot-platform/sdk), widget UI, and tests
├── demo/                   # Local widget demo and server-side token exchange
├── docs/
│   ├── guides/             # Setup, operator configuration, rate limits, and troubleshooting
│   ├── agent-context/      # Architectural decisions, workflow rules, and live status
│   ├── archive/            # Historical status logs (Dec 2026)
│   ├── planning/           # Historical planning inputs
│   └── reports/            # Verification and audit reports
├── LICENSE                 # Apache License 2.0
├── SECURITY.md             # Vulnerability reporting and secret boundaries
├── CONTRIBUTING.md         # Local checks and contribution guidelines
├── docker-compose.yml      # Local PostgreSQL, Redis, FastAPI and demo
├── .env.example            # Environment configuration template
└── MASTER_IMPLEMENTATION_PLAN.md
```

### Further Reading
- [SDK guide & API reference](sdk/README.md)
- [Repository map](project-structure.md)
- [API error contract & status mappings](docs/guides/api-error-contract.md)
- [Local development commands](docs/guides/local-development-commands.md)
- [Knowledge base checks](docs/guides/knowledge-base-testing.md)
- [Audit and verification reports](docs/reports/README.md)
- [Docker PostgreSQL & Redis setup](docs/guides/postgresql-redis-docker-setup.md)
- [Database setup & migrations](docs/guides/database-setup.md)
- [Operator setup & key rotation guide](docs/guides/operator-setup.md)
- [Rate limiting reference](docs/guides/rate-limiting.md)
- [Knowledge base architecture & retrieval design](docs/guides/knowledge-base-design.md)
- [Windows Uvicorn & Redis troubleshooting](docs/guides/windows-uvicorn-redis-troubleshooting.md)
- [Architectural decisions](docs/agent-context/DECISIONS.md) | [Master plan](MASTER_IMPLEMENTATION_PLAN.md) | [Implementation status](docs/agent-context/STATUS.md) | [Security policy](SECURITY.md) | [Contributing](CONTRIBUTING.md)
