# Chatbot SDK — Master Implementation Plan

> [!IMPORTANT]
> This is the single authoritative implementation plan, synthesized from the SDK Implementation Plan and the Python Project Structure Guide. Follow phases in order. Do not skip ahead.

## Current implementation status

Phases 1–4 are implemented and verified through the headless SDK. The
December 9, 2026 acceptance run passed 213 backend tests, 79 SDK tests, and
16 live acceptance groups against real HTTP, PostgreSQL/pgvector, and Redis.
Generation and embeddings used test doubles. Backend lint and type checks,
SDK type checking and builds, and migrations through `20261203_03` also passed.
See the [verification report](docs/reports/PHASE_1_TO_4_LIVE_VERIFICATION_2026-12-09.md)
and [live acceptance guide](docs/guides/phase-1-to-4-live-tests.md).
The Phase 1–4 backend check now resolves the Alembic head dynamically
(`20261220_05`) and checks all eight public tables plus
`knowledge_documents.embedding_fingerprint`; all 10 backend live acceptance
groups passed on disposable Docker PostgreSQL 16/`pgvector` and Redis 7 on
December 20, 2026 ([AUDIT-032](docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-032--phase-14-live-runner-expects-the-previous-schema)).

The widget (Phases 5.1–5.7) is implemented, including mounting and lifecycle
controls. The December 13, 2026 acceptance run verified the widget in Chrome
against FastAPI, PostgreSQL/pgvector, and Redis with fake AI providers.
Phases 6.1 and 6.2 added and verified the SDK package API. On December 15,
2026, Phase 6.3 passed local demo acceptance, including session issuance,
chat and anonymous cleanup. The four-service Docker setup subsequently
passed a locked Vite 6.4.6 build and browser checks. Pre-Phase 7 remediations
(Audit Phases 1–4 plus `AUDIT-032`, `AUDIT-018`, and `AUDIT-041`) are
implemented and verified (`AUDIT-042` remains blocked on real provider
credentials and `AUDIT-012` keeps its optional real `[local-embeddings]` model
check pending). The current Alembic head is `20261220_05` (adding nullable
`knowledge_documents.embedding_fingerprint` on top of `20261211_04`). Phase 7
testing, live acceptance (with provider test doubles), and the Phase 7.5
security checklist are complete as of December 22, 2026. Per the December 25,
2026 decision, the project will be published as a public GitHub repository
rather than cloud-deployed or published to npm, so Phase 8 retains only
repository-release, CI coverage, and SDK documentation items. The
[implementation audit](docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md)
tracks remaining findings, verification gaps, and planned work. Detailed phase
evidence lives in [the status record](docs/agent-context/STATUS.md).

---

## Architecture Overview

```mermaid
flowchart TD
    A["Developer's Website / App"] -->|installs| B["TypeScript SDK\n(npm package)"]
    B -->|HTTPS + session token| C["FastAPI Backend"]
    C --> D[(PostgreSQL 16 + pgvector\nConversations and bot knowledge)]
    C --> E[(Redis\nRate limits & temp state)]
    C --> F["LLM provider adapter"]
    C --> G["Embedding provider adapter"]
```

The backend holds provider credentials and retrieves knowledge only for the
selected bot. PostgreSQL stores documents and indexes their chunks with
pgvector. Redis holds active session state and request limits.

## MVP Deployment Model

- Each self-hosted installation has one operator who configures and owns its
  bot or bots. Visitors to that operator's host applications are chat users,
  not platform bot owners.
- The MVP does not host multiple independent bot owners on one backend.
  Separate self-hosted installations remain isolated; multi-owner hosting is
  future scope.
- The operator's configured default bot is a real product bot, not a
  system-owned demo fixture. The trusted host backend uses one
  installation-scoped credential, held only in backend configuration, to
  request short-lived SDK tokens for the operator's bots.
- Startup provisions the configured operator. The installation credential can
  rotate with an overlap that accepts the previous key. Public self-registration
  for additional owners is out of scope.
- This model does not remove authorization checks: every requested bot must
  belong to the installation's operator, and SDK tokens remain bot- and
  session-scoped.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Client SDK | Headless TypeScript client and a Web Component shell with Shadow DOM |
| SDK bundler | `tsup` |
| SDK tests | Vitest, focused Playwright widget tests, and an opt-in Node live runner. Broader browser coverage in Phase 7 |
| Backend | Python 3.12+, FastAPI, Uvicorn |
| Validation | Pydantic v2, pydantic-settings |
| ORM | SQLAlchemy 2.x (async) |
| Migrations | Alembic |
| Database | PostgreSQL 16 with pgvector (`pgvector/pgvector:pg16` in Compose) |
| Cache / Rate-limit | Redis 7 |
| Auth | `python-jose` for JWTs and `bcrypt` for password hashing |
| HTTP client | HTTPX |
| AI integration | OpenAI, Gemini, Claude, and OpenRouter backend adapters. The chat route currently uses OpenAI |
| Knowledge base | Operator HTTP API and CLI, 1024-dimensional embeddings, bot-scoped cosine HNSW retrieval |
| Backend tests | pytest, pytest-asyncio |
| Linting | ruff, mypy |
| Local dev | Docker Compose for PostgreSQL and Redis, with optional FastAPI and Vite demo profiles |
| Distribution | Private SDK package consumed from source in this GitHub repository (npm publishing out of scope) |

---

## Repository Structure

Key files in the current checkout:

```text
.
├── backend/
│   ├── Dockerfile
│   ├── constraints.txt
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── app/
│   │   ├── __main__.py                    # Uvicorn launcher
│   │   ├── main.py                        # Application, middleware, and startup
│   │   ├── kb.py                          # Local knowledge management CLI
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   ├── router.py
│   │   │   └── v1/                        # Auth, conversations, chat, health, knowledge
│   │   ├── core/                          # Settings, security, errors, logging, middleware
│   │   ├── database/                      # Sessions and repositories
│   │   ├── models/                        # Users, bots, conversations, messages, chat requests, knowledge
│   │   ├── schemas/                       # API request and response contracts
│   │   ├── services/                      # Auth, startup, chat, retrieval, rate limits
│   │   ├── integrations/                  # LLM and embedding adapters, Redis
│   │   └── migrations/versions/           # Schema through chat request idempotency
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── live/phase_1_to_4.py
├── sdk/
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsup.config.ts
│   ├── src/
│   │   ├── types.ts
│   │   ├── transport.ts
│   │   ├── event_emitter.ts
│   │   ├── conversation_store.ts
│   │   ├── client.ts                      # Chatbot lifecycle and widget mounting
│   │   ├── client_bridge.ts               # Internal client-to-widget state
│   │   ├── ui/
│   │   │   ├── chat_widget.ts             # Shadow DOM widget and controls
│   │   │   ├── message_list.ts            # Chat transcript and announcements
│   │   │   ├── message_input.ts           # Composer and send/retry behavior
│   │   │   └── styles.ts                  # Widget themes and layout
│   │   └── index.ts                       # Chatbot, ApiClient, and public types
│   └── tests/                            # Vitest, browser, and live suites
├── demo/
│   ├── Dockerfile                         # Builds the SDK and serves Vite preview
│   ├── package.json
│   ├── index.html
│   ├── vite.config.mjs
│   ├── server/session.mjs                 # Same-origin session exchange
│   ├── src/                               # Browser entry and styles
│   └── tests/session.test.mjs
├── docs/
├── docker-compose.yml                     # Local data services, API and demo
├── .env.example
├── README.md
└── .github/workflows/ci.yml
```

The demo imports `Chatbot` from the private SDK package. Both packages have
committed npm lockfiles. The [local setup](README.md#run-the-whole-demo-in-docker)
uses the backend and demo Dockerfiles. Cloud deployment is out of scope for the
public GitHub release.

---

## Data Model

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email "unique"
        string hashed_password
        bool is_active
        timestamp created_at
        timestamp updated_at
    }
    BOTS {
        uuid id PK
        uuid owner_id FK
        string name
        text system_prompt
        string model
        jsonb configuration
        timestamp created_at
        timestamp updated_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid bot_id FK
        uuid user_id FK "nullable"
        string external_user_id "nullable; trusted host identity"
        uuid external_session_id "nullable; anonymous external session"
        jsonb metadata
        timestamp created_at
        timestamp updated_at
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        string role "user|assistant|system"
        text content
        string provider_message_id
        int token_count
        timestamp created_at
    }
    CHAT_REQUESTS {
        uuid conversation_id PK, FK
        uuid request_id PK
        string content_sha256
        uuid lease_id "nullable"
        bigint lease_expires_at "nullable"
        uuid user_message_id FK "nullable"
        uuid assistant_message_id FK "nullable"
    }
    KNOWLEDGE_DOCUMENTS {
        uuid id PK
        uuid bot_id FK
        string filename
        string source_format
        text raw_content
        string content_sha256
        string embedding_model
        jsonb metadata
        int chunk_count
        timestamp created_at
        timestamp updated_at
    }
    KNOWLEDGE_CHUNKS {
        uuid id PK
        uuid document_id FK
        uuid bot_id FK
        int chunk_index
        text content
        vector embedding "1024 dimensions"
        jsonb metadata
        timestamp created_at
    }
    USERS ||--o{ BOTS : owns
    BOTS ||--o{ CONVERSATIONS : has
    USERS ||--o{ CONVERSATIONS : participates
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ CHAT_REQUESTS : scopes
    BOTS ||--o{ KNOWLEDGE_DOCUMENTS : owns
    BOTS ||--o{ KNOWLEDGE_CHUNKS : scopes
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : contains
```

Conversation and message indexes cover `conversations.bot_id`, `conversations.user_id`,
`conversations.external_session_id`, `messages.conversation_id`,
and `messages.created_at`. Knowledge documents are unique by `(bot_id, filename)`
and indexed by `bot_id` and `(bot_id, content_sha256)`. Chunks are unique by
`(document_id, chunk_index)` and indexed by `bot_id` and `document_id`. A cosine
HNSW index supports similarity search, which always filters by `bot_id`.

---

## API Contract

### Auth endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Operator credentials | Returns an operator platform JWT for operator-only management |
| POST | `/api/v1/auth/session_token` | Installation credential or platform JWT | Issue a short-lived SDK token scoped to an operator-owned bot, actor or anonymous session, and optionally an existing authenticated conversation |
| POST | `/api/v1/auth/session_token/refresh` | Current SDK token | Renew an active SDK session before token expiry |
| DELETE | `/api/v1/auth/session` | SDK token | End the current SDK session; delete anonymous chat data, preserve authenticated conversations |
| GET | `/api/v1/health` | — | Check PostgreSQL and Redis. Returns 200 when both are available and 503 otherwise |

There is no public registration route. The first startup provisions the
configured operator from `OPERATOR_EMAIL` and `OPERATOR_BOOTSTRAP_PASSWORD`;
the bootstrap password can be removed after that account exists.

The installation credential lets a trusted host request an anonymous session
or supply a server-verified `external_user_id`. A platform JWT identifies the
platform actor itself. To resume a conversation, the caller supplies
`conversation_id` and the backend verifies access before issuing a scoped
token. The browser receives only the SDK token for chat.

Operator login checks Redis limits by client IP, normalized email and
installation before running bcrypt verification in a worker thread.
[Rate limit defaults](docs/guides/rate-limiting.md) are configurable.

### Conversation & chat endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/conversations` | SDK token | Create a conversation and return its ID (`201`) |
| POST | `/api/v1/conversations/{id}/messages` | SDK token | Send text and return `user_message` and `assistant_message` (`200`) |
| GET | `/api/v1/conversations/{id}/messages` | SDK token | Return one chronological page of authorized messages (`200`) |

Chat requires nonblank text of at most 4,000 characters and caps the request
body at 64 KiB. Supply an optional UUID `request_id` and reuse it with the
same content and conversation on retry. A completed request replays the
message pair. A different payload or an active lease returns `409`.

History defaults to the latest 100 messages. Pass `limit` (1–200) and use the
oldest returned message UUID as `before` to fetch the preceding page. Unknown
or foreign cursors yield an empty array.

Conversation creation, reads, sends and token refresh share
the Redis limits of 25 requests per session per 60 seconds and 15,000 requests
per installation per UTC day by default. A limit response includes `Retry-After`.

### Knowledge management endpoints

All routes below use the prefix `/api/v1/bots/{bot_id}/knowledge` and require
an operator platform JWT. The backend verifies ownership of the requested bot.

| Method | Path after prefix | Purpose |
|---|---|---|
| GET | `/documents` | List knowledge documents |
| POST | `/documents` | Upload a document and index its chunks (`201`) |
| GET | `/documents/{document_id}` | Read document metadata |
| PUT | `/documents/{document_id}` | Replace a document and its indexed chunks |
| DELETE | `/documents/{document_id}` | Delete a document and cascade to its chunks (`204`) |
| POST | `/reindex` | Reindex stored content and report per-document outcomes |

Upload and replacement accept multipart `file` and optional JSON `metadata`
form fields. Operator authentication runs before parsing. The total body limit
is `KB_MAX_DOCUMENT_BYTES` plus 64 KiB for metadata and framing.
The local operator CLI, `python -m app.kb`, offers `list`,
`ingest`, `delete`, `reindex`, and `query` commands against the same services.

### Anonymous external-session lifecycle

This policy applies only to external visitors who do not have an account. It
does not change history handling for registered platform users or authenticated
host-application users.

1. The trusted host backend requests an SDK token using the installation-scoped
   credential. For authenticated visitors, it also supplies only a
   server-verified identity. The browser SDK never receives the installation
   credential or other host-backend secret.
2. For an anonymous visitor, the chatbot backend generates a cryptographically
   secure opaque session ID, stores its active state in Redis with a TTL no
   longer than the SDK token lifetime, and includes the session ID and bot ID
   in the signed SDK token.
3. A conversation created with that token is bound to the bot ID and anonymous
   session ID. The browser cannot choose either identity value.
4. When sending an authorized request near token expiry, the SDK attempts
   renewal while the anonymous session is still active. Renewal keeps the same
   bot and session scope. The 15-minute lifetime is capped by the original
   anonymous deadline (`ANONYMOUS_MAX_LIFETIME_SECONDS`, 24 hours by default).
   An ended or expired session must start a new visit.
5. An explicit **End chat** action calls `DELETE /api/v1/auth/session`. The
   backend revokes the session, immediately deletes its conversation and
   messages, and the SDK clears its local conversation state. Revocation and
   deletion are idempotent.
6. If the visit is abandoned, Redis expiry blocks further access and the
   backend's periodic cleanup removes the associated conversations and
   messages.

### Authenticated conversation resumption

1. A platform user or a user authenticated by the host application may resume
   a saved conversation when the backend verifies the actor's access.
2. On return, the trusted backend authenticates the user and asks the platform
   for a fresh short-lived SDK token for that existing conversation. The
   platform verifies conversation ownership and binds the token to the
   authenticated actor, bot, and conversation/session.
3. The SDK tries to renew an active token before expiry using the existing SDK
   token. An authenticated client can use its host `token_provider` for a
   replacement after expiry and retry once on `TOKEN_EXPIRED`. An inactive
   session does not trigger automatic replacement. The trusted host verifies
   identity and keeps platform JWTs and renewal credentials on the server.
4. Ending an authenticated user's visit revokes the current access session but
   does not delete the saved conversation. Authenticated conversation retention
   duration is a deployment/product setting that remains to be defined.

### Error format (all endpoints)

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many requests. Please try again later."
  }
}
```

| HTTP | Code |
|---|---|
| 400 | `INVALID_REQUEST` |
| 401 | `UNAUTHORIZED`, `TOKEN_EXPIRED`, or `SESSION_INACTIVE` |
| 403 | `FORBIDDEN` |
| 404 | `CONVERSATION_NOT_FOUND` for conversation routes or `INVALID_REQUEST` for other missing resources |
| 409 | `MESSAGE_IN_PROGRESS` or `IDEMPOTENCY_CONFLICT` for chat, `INVALID_REQUEST` for a conflicting knowledge document |
| 413 | `INVALID_REQUEST` for an oversized request or document |
| 422 | `INVALID_REQUEST` for input validation failures |
| 429 | `RATE_LIMITED` |
| 502 | `AI_PROVIDER_ERROR` |
| 500, 503 | `SERVER_ERROR` |

The SDK also uses `INVALID_MESSAGE` for local message validation and
`NETWORK_ERROR` for failed or timed-out network requests.

---

## SDK Public API

### Current headless API

The SDK package root exports `Chatbot`, `ApiClient`, and public types. The
example uses an anonymous session token issued by the trusted host.

```ts
import { Chatbot } from "@chatbot-platform/sdk";

async function runChat(endpoint: string, botId: string, sessionToken: string) {
  const bot = new Chatbot({ endpoint, bot_id: botId, token: sessionToken });
  const unsubscribe = bot.on("message", (message) => console.log(message.content));
  try {
    await bot.initialize();
    await bot.send_message("Hello");
    await bot.end_session();
  } finally {
    unsubscribe();
    bot.destroy();
  }
}
```

`clear_conversation()` starts a fresh conversation. `conversation_id` and
`messages` expose the current state as read-only properties. Authenticated
clients use an asynchronous `token_provider` to obtain a fresh token for the
saved conversation, which the backend authorizes again before returning
history. The stored hint contains only the conversation ID.

### Widget API

`Chatbot` exposes `mount()`, `open()`, `close()`, `toggle()`, and `destroy()`.
The browser example uses a token and bot UUID supplied by the host application.

```ts
import { Chatbot } from "@chatbot-platform/sdk";

const bot = new Chatbot({
  endpoint: "https://api.example.com",
  bot_id: botId,
  token: sessionToken,
  welcome_message: "Hi! How can I help?",
  theme: { primary_color: "#2563eb" }
});

const unsub = bot.on("message", (msg) => console.log(msg.content));
bot.on("error", (err) => console.error(err.message));
bot.on("conversation_created", ({ conversation_id }) => console.log(conversation_id));
bot.mount("#chatbot");

// Methods
bot.open();
bot.close();
bot.toggle();
await bot.send_message("Hello");
await bot.clear_conversation();
await bot.end_session();
unsub();
bot.destroy();
```

---

## Implementation Phases

> [!NOTE]
> Each phase has a clear deliverable. Do not begin the next phase until the current deliverable is verified.
>
> **Verification cadence:** Implement all listed sub-phases in the current
> phase with focused automated tests, mocking external providers and services
> where appropriate. After all implementation sub-phases for that phase are
> complete, run one consolidated live-stack acceptance test against the Docker
> application and real local databases/services when the deliverable requires
> them. Do not repeat the full live-stack test after each sub-phase. Routine
> tests do not make live AI-provider calls. This test cadence does not authorize
> deployment or package publishing. Existing sub-phase live checks remain
> recorded evidence; they do not replace the consolidated gate for an
> incomplete phase.

---

### Phase 1 — Repository & Contracts
**Goal:** The project builds. All types and schemas are defined before any logic is written.

#### 1.1 Monorepo scaffold
- [x] Create `chatbot-platform/` root with `backend/`, `sdk/`, `demo/`, `docker-compose.yml`, `.gitignore`, root `README.md`
- [x] Add `.env.example` at root and `backend/.env.example`
- [x] Initialize git repository

#### 1.2 Docker Compose (infrastructure first)
- [x] Define PostgreSQL 16 service with pgvector (`pgvector/pgvector:pg16`, port 5432, named volume)
- [x] Define `redis:7` service (port 6379)
- [x] Verify `docker compose up -d postgres redis` succeeds (verified against
  healthy local services on 2026-11-22)

#### 1.3 Backend project config
- [x] Create `backend/pyproject.toml` with all core and dev dependencies
- [x] Install: `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy`, `psycopg[binary]`, `alembic`, `httpx`, `redis`, `python-jose`, `bcrypt`, `python-multipart`
- [x] Install dev: `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`, `mypy`, `pre-commit`
- [x] Install AI provider SDKs (official packages)
- [x] Configure `ruff` and `mypy` in `pyproject.toml`

#### 1.4 SDK project config
- [x] Create `sdk/package.json` with `tsup`, `typescript`, `vitest`, `@playwright/test` as dev deps
- [x] Create `sdk/tsconfig.json`
- [x] Create `sdk/tsup.config.ts`
- [x] Create `demo/package.json`
- [x] Install SDK npm dependencies and verify the build. The December 9 local
  run used the installed tools directly and produced ESM, CJS, and declarations.

#### 1.5 Define all contracts (types first, no logic)
- [x] Write `sdk/src/types.ts` — `ChatbotOptions`, `ChatbotTheme`, `Message`, `ChatbotErrorCode`
- [x] Write `backend/app/schemas/auth.py` — `LoginRequest`, `LoginResponse`,
  `SessionTokenRequest`, `SessionTokenResponse`, `SessionClaims`
- [x] Write `backend/app/schemas/conversation.py` — `CreateConversationRequest`, `ConversationResponse`
- [x] Write `backend/app/schemas/message.py` — `MessageResponse`
- [x] Write `backend/app/schemas/chat.py` — `SendMessageRequest`, `SendMessageResponse`
- [x] Write `backend/app/schemas/common.py` — `ErrorDetail`, `ErrorResponse`

#### 1.6 CI skeleton
- [x] Add `.github/workflows/ci.yml` with Ruff, mypy, pytest, SDK type checking,
  SDK tests, and SDK build on pushes and pull requests.

**Verified deliverable:** Repository structure, configurations, SDK types, and
backend schemas are in place. The SDK type checks, tests, and build pass.

---

### Phase 2 — Backend Foundation
**Goal:** A running FastAPI server with config, DB, auth, and a startup-initialized default bot.

#### 2.1 App configuration
- [x] Implement `app/core/config.py` with `pydantic-settings` `Settings` class
- [x] Current fields include `database_url`, `redis_url`, operator bootstrap and
  installation-key settings, provider keys/models, `jwt_secret`,
  `session_token_secret`, `allowed_origins`, and default-bot settings.
  Provider-specific key and model settings are optional; each deployment configures the pair matching its imported integration.
- [x] `get_settings()` with `@lru_cache`

#### 2.2 Structured logging
- [x] Implement `app/core/logging.py` — JSON structured logs, request ID support
- [x] Implement credential redaction in the logging formatter.
- [x] Wire the formatter into application startup and verify runtime redaction
  of keys, passwords and JWTs (`AUDIT-027` verified in live Docker stack on
  2026-12-20; see the [implementation audit](docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-027--configure_logging-json-formatting-and-credential-redaction-unused-at-runtime)).

#### 2.3 Database setup
- [x] Implement `app/database/base.py` — `DeclarativeBase`
- [x] Implement `app/database/session.py` — `AsyncEngine`, `AsyncSession`, `get_session` dependency
- [x] Implement `app/models/user.py`, `bot.py`, `conversation.py`, `message.py`
- [x] Configure `alembic.ini` and `migrations/env.py` for async
- [x] Generate and run initial migration: users, bots, conversations, messages,
  and indexes. The December 9 run applied the initial, external-session, and
  pgvector migrations to an empty database through `20261203_03`.
- [x] Verify the subsequent `chat_requests` migration (`20261211_04`) and
  nullable `knowledge_documents.embedding_fingerprint` migration (`20261220_05`)
  on fresh and upgraded PostgreSQL databases.

#### 2.4 Security utilities
- [x] Implement `app/core/security.py`:
  - [x] `hash_password(plain)` → `bcrypt` hash; reject passwords over bcrypt's
    72-byte UTF-8 input limit rather than silently truncating them
  - [x] `verify_password(plain, hash)` → bool
  - [x] `create_platform_jwt(user_id)` → signed JWT (iss, sub, exp, aud claims)
  - [x] `decode_platform_jwt(token)` → payload or raise
  - [x] `create_session_token(bot_id, session_id, session_kind, *, user_id=None, external_user_id=None, conversation_id=None)`
    → short-lived JWT (15 min) with issuer, audience, bot ID, session ID,
    session kind, and, for an authenticated session, one actor identity and an
    optional conversation scope
  - [x] `decode_session_token(token)` → validated payload or raise; rejects missing
    or malformed session claims

#### 2.5 Global error handler
- [x] Register FastAPI handlers in `app/core/errors.py` for normalized errors
  with generic public messages. The API contract above lists the response codes.

#### 2.6 FastAPI app entry point
- [x] Implement `app/main.py`:
  - Create `FastAPI` app
  - Add CORS middleware (origins from `Settings.allowed_origins`)
  - Add request-ID middleware
  - Register `api/router.py`
  - Register startup event → call `startup_service`
  - Register global error handlers

#### 2.7 Startup service
- [x] Implement `app/services/startup_service.py`:
  - Provision the configured installation operator on first startup
  - Create or update the configured default bot under that operator
  - Assign existing bots to the operator
  - Must be idempotent (safe to call on every restart)

#### 2.8 Health check
- [x] Implement `app/api/v1/health.py` — `GET /api/v1/health` returns
  `{"status": "ok"}`, checks DB + Redis connectivity (mock- and live-verified)

#### 2.9 Auth service & routes
- [x] Implement `app/services/auth_service.py`:
  - [x] `login_user(email, password)` — verifies the configured active operator
    and returns a platform JWT
  - [x] `create_session_token(...)` validates the operator's bot and requested
    actor or conversation scope, generates a server-side opaque session ID,
    stores an active Redis record, and returns a short-lived SDK token.
  - [x] `end_session(session_claims)` revokes the caller's SDK session in Redis.
    The endpoint also deletes conversations and messages for anonymous sessions.
  - [x] Add a forward Alembic migration and model update for nullable
    `conversations.external_session_id`; keep `external_user_id` available for
    trusted host identities rather than using browser-provided values as an
    authorization source (applied to local PostgreSQL)
- [x] Implement `app/api/v1/auth.py`:
  - [x] `POST /api/v1/auth/login`
  - [x] `POST /api/v1/auth/session_token` accepts the installation credential
    or a platform JWT from a trusted server caller.
  - [x] `DELETE /api/v1/auth/session` accepts an SDK token, revokes the session,
    deletes anonymous chat data, and returns `204 No Content`.
- [x] Implement `app/api/dependencies.py`:
  - [x] `get_session_token_caller` accepts the current or previous installation
    key using constant-time comparison, or loads the active user for a platform JWT.
  - [x] `get_current_platform_user` — decodes platform JWT, loads active user
  - [x] `get_session_claims` decodes the SDK session token and checks its active
    Redis record for both anonymous and authenticated sessions.
  - [x] `get_session_claims_for_end` — permits idempotent anonymous session end
    after Redis revocation

#### 2.10 Repository layer
- [x] Implement `app/database/repositories/conversation_repository.py`
- [x] Implement `app/database/repositories/message_repository.py`

#### 2.11 Single-operator bootstrap, bot allocation & conversation routes (no AI yet)
- [x] Provision exactly one operator account per installation; disable public
  self-registration for additional owners. Define the one-time bootstrap path.
- [x] Assign the configured default bot to that operator. Provide minimal
  operator bot configuration through deployment settings or a protected
  operator-only API; full multi-owner bot CRUD is out of MVP scope.
- [x] Add one installation-scoped backend credential for the host application;
  store it in backend configuration, support rotation, and never expose it to
  the SDK or browser.
- [x] Remove the unused `DEMO_SESSION_TOKEN` setting and examples from the
  normal product flow; public demo access is not part of this MVP decision.
- [x] Verify the requested bot belongs to the installation's operator when a
  trusted host calls `POST /api/v1/auth/session_token` with that credential.
  Phase 2.13 adds platform JWTs and authenticated resumption.
- [x] Implement `app/services/conversation_service.py` — `create_conversation`, `get_messages`, `add_user_message`, `add_assistant_message`; derive bot and authenticated actor or anonymous-session identity from validated session claims
- [x] On anonymous session end, revoke access and delete that session's
  conversations and messages; keep authenticated conversations and support a
  repeated end request.
- [x] Implement `app/api/v1/conversations.py`:
  - `POST /api/v1/conversations` (requires session token; does not accept a
    browser-selected bot, user, or anonymous-session identity)
  - `GET /api/v1/conversations/{id}/messages` (requires session token +
    ownership check scoped to the conversation ID and bot ID, using the
    authenticated actor or active anonymous session as appropriate)
- [x] Add focused tests for operator bootstrap, credential-to-operator/bot
  authorization, and conversation isolation before marking this sub-phase
  complete.

#### 2.12 Rate limiting
- [x] Implement `app/integrations/redis_client.py` with a shared Redis pool and
  application-shutdown cleanup
- [x] Implement atomic per-session sliding-window limits in Redis; defaults are
  25 accepted requests per 60 seconds and are configurable by environment
- [x] Add an installation-wide daily request cap shared across all sessions so
  anonymous users cannot bypass it by creating new sessions; default is 15,000
  accepted session requests per UTC day and is configurable by environment
- [x] Apply shared limits to conversation creation, history, sends and token
  refresh. Return 429 with `Retry-After` when a cap is reached and 503 when
  Redis cannot enforce the limits.
- [x] Throttle login attempts separately by client IP, normalized email and
  installation before checking the password.
- [x] Keep provider-dollar accounting outside this phase: until provider usage
  data exists, the installation cap measures accepted request units, not money

#### 2.13 Session renewal, authenticated resumption & anonymous cleanup
- [x] Extend `auth_service.py` and session claims to carry a server-verified
  authenticated actor as well as anonymous-session identity.
- [x] Extend SDK token issuance to support an authenticated platform user or
  trusted host-application identity, after verifying access to the requested
  existing conversation.
- [x] Add `POST /api/v1/auth/session_token/refresh` to renew an active session
  with the same bot, actor, and session scope; reject expired or revoked
  sessions.
- [x] Extend `DELETE /api/v1/auth/session` to revoke the current authenticated
  access session while preserving its conversation.
- [x] Keep platform JWTs and any long-lived renewal credentials on the trusted
  backend; do not expose them to the browser SDK.
- [x] Make explicit anonymous End chat revoke the session and immediately
  delete its conversation and messages (implemented in Phase 2.11).
- [x] Delete abandoned anonymous conversations and messages when their session
  inactivity timeout expires.
- [x] Add focused backend tests for renewal, authenticated ownership checks,
  anonymous deletion, and expiry cleanup.

**Verified deliverable:** The backend starts with `python -m app` (Uvicorn).
Migrations run, startup provisions the operator, and the trusted host backend
can obtain scoped anonymous and authenticated SDK tokens. Conversation routes
and Redis session and installation limits work end to end.

---

### Phase 3 — AI Integration, Knowledge Base & Core Chat Flow
**Goal:** Full round-trip: send message → retrieve relevant bot-specific knowledge → LLM → response stored in DB → returned to caller.

#### 3.1 AI provider adapter
- [x] Define the `LLMProvider` protocol and normalized chat-message contract in
  `app/integrations/ai_provider.py`:
  ```python
  class LLMProvider(Protocol):
      async def generate_response(
          self, messages: list[ChatMessage], system_prompt: str | None = None
      ) -> str: ...
      async def aclose(self) -> None: ...
  ```
- [x] Implement async adapters for OpenAI, Gemini, Anthropic, and OpenRouter
  using their official SDKs or documented OpenAI-compatible integration
- [x] Select the adapter at the backend call site. The current chat route
  wires OpenAI by default. Provider credentials and models come from backend
  settings.
- [x] Load provider-specific API keys and model names from `Settings`; never log
  or return keys, and hide SDK error details that could contain credentials
- [x] Add focused tests with mocked SDK clients and fake credentials

#### 3.2 LLM service
- [x] Implement `app/services/llm_service.py` — wraps `LLMProvider`, formats
  history, system prompt, and retrieved knowledge context for the provider, and
  raises `AI_PROVIDER_ERROR` through the normalized 502 response handler
- [x] Add focused tests for prompt/context formatting, no-match grounding,
  context bounds, provider failure sanitization, and client cleanup

#### 3.3 Knowledge-base ingestion and retrieval
- [x] Provide an operator JWT API and the local `python -m app.kb` CLI. Support
  `.txt`, `.md`, text-based `.pdf`, and validated `.json` documents.
- [x] Add bot-scoped documents and chunks, migration `20261203_03`, and
  repository operations using pgvector with a cosine HNSW index.
- [x] Implement 1024-dimensional embeddings through OpenAI, Gemini, local Qwen3,
  or an OpenAI-compatible service. Local in-process Qwen3 uses the optional
  `local-embeddings` extra.
- [x] Validate and index documents, compute embeddings before writing,
  preserve prior data on embedding failure, cascade chunk deletion, and
  report per-document reindex outcomes.
- [x] Retrieve bounded passages only for the requested bot and include source
  metadata. Match defaults are up to five passages, cosine similarity of at
  least `0.30`, and at most 6,000 context characters. Use grounding instructions
  when no passage matches.
- [x] Keep operator management access server-side; do not expose installation credentials or provider keys through the SDK
- [x] Add focused tests for validation, indexing failures, update/delete/reindex, retrieval, no-match behavior, and strict cross-bot isolation; mock embedding and index dependencies

The [knowledge base decisions](docs/agent-context/DECISIONS.md#knowledge-base)
record file limits, chunking defaults, and provider configuration.

#### 3.4 Chat service (orchestrator)
- [x] Implement `app/services/chat_service.py`:
  1. Check active session and conversation access, then apply shared limits.
  2. Reserve a conversation-scoped request ID under a short lease, replay
     a completed pair or report a conflict.
  3. For normal replies, retrieve bot-scoped knowledge and load at most
     20 recent turns (40 messages). Trim history to a 32,000-character
     budget after allowing for the formatted prompt, knowledge, current
     message and a 4,000-character reply reserve.
  4. Run provider calls outside write transactions. Local sample replies
     for the configured demo bot bypass retrieval and model generation.
  5. Recheck session activity, conversation access and lease ownership.
     Commit both messages and completion references together and return the pair.

#### 3.5 Chat route
- [x] Implement `app/api/v1/chat.py`:
  - `POST /api/v1/conversations/{id}/messages` — thin handler calling `ChatService`
  - Validate message length (max 4000 chars)
  - Return `SendMessageResponse` with `user_message` + `assistant_message`
- [x] Defer OpenAI provider/client creation until `ChatService` has passed
  session, conversation-ownership, and rate-limit checks; close the provider
  only if it was initialized.

#### 3.6 Message length & body size limits
- [x] Add `max_length=4000` validation to `SendMessageRequest` via Pydantic
  `Field`.
- [x] Add a `SendMessageRequest` field validator rejecting whitespace-only
  content while preserving the 4000-character maximum.
- [x] Add FastAPI middleware that caps chat-message request bodies at 64 KiB.

**Verified deliverable:** Sending a message over HTTP retrieves relevant
passages for the selected bot, passes them to the generation adapter, persists
both messages in PostgreSQL, and returns the pair. The live acceptance run
used real pgvector and test doubles for embeddings and generation.

---

### Phase 4 — SDK Transport & State
**Goal:** TypeScript SDK can communicate with the backend without any UI.

#### 4.1 API client (`transport.ts`)
- [x] `ApiClient` class:
  - Stores `endpoint`, `bot_id`, and the current short-lived token
  - Sets `Authorization: Bearer <token>` header on all requests
  - Renews an active session before expiry with its current valid SDK token.
    Only authenticated sessions can use an asynchronous host token provider
    for replacement after expiry. Platform and renewal credentials stay on the host backend.
  - Uses `request_timeout_ms` for HTTP and host token-provider timeouts
    (30 seconds by default). Destroying the client cancels pending requests.
  - Normalizes HTTP errors → typed `ChatbotError` using both status code and `error.code` from body
  - Methods: `createConversation()`, `sendMessage(convId, content, requestId?)`, `getMessages(convId, page?)`, `endSession()`

#### 4.2 Event emitter (`event_emitter.ts`)
- [x] `EventEmitter` class with `on(event, handler)` → returns unsubscribe function
- [x] Type `open`, `close`, `message`, `conversation_created`, and `error`.
  Widget open and close behavior belongs to Phase 5.

#### 4.3 Conversation store (`conversation_store.ts`)
- [x] `ConversationStore` class:
  - Persist / restore the active `conversation_id` for authenticated users so
    they can resume after returning; do not treat the ID as authorization
  - Keep anonymous conversation state temporary and clear it after session end,
    expiry, or rejection
  - In-memory `messages: Message[]` array
  - `loadHistory(messages)` — populate from API response
  - `addMessage(message)` — append and notify
  - `clearSession()` — remove anonymous conversation state after its session
    ends, expires, or is rejected

#### 4.4 Chatbot client (`client.ts`) — headless
- [x] Headless `Chatbot` class:
  - Constructor accepts `ChatbotOptions`, wires `ApiClient`, `EventEmitter`, `ConversationStore`
  - `initialize()` — restore or create conversation, load history
  - `send_message(content, request_id?)` — validates, calls `ApiClient`, updates store, emits events
  - `clear_conversation()` — resets store, creates new conversation
  - `end_session()` — clears local visit state and requests server revocation
    without minting a replacement token. Anonymous chat data is deleted by the
    backend. Authenticated history and the saved conversation hint are preserved.
  - Authenticated initialization restores the prior conversation and obtains
    a fresh SDK token through the configured token provider
  - `destroy()` — cancels pending requests, removes the widget and listeners, and clears local state

**Verified deliverable:** The Node acceptance runner exercises the TypeScript
client against the running backend without a DOM. It verifies message exchange,
state and events, token renewal, authenticated history, and session shutdown.

---

### Phase 5 — Chat Widget (UI)
**Goal:** Fully interactive embeddable widget using Web Components + Shadow DOM.

#### 5.1 Web Component root (`chat_widget.ts`)
- [x] Define `<chatbot-widget>` and provide explicit, idempotent registration.
- [x] Attach Shadow DOM.
- [x] Render a launcher button and collapsible panel.
- [x] Wire the `client` property to the headless `Chatbot`. Opening initializes
  the client and closing preserves its conversation.

#### 5.2 Message list (`message_list.ts`)
- [x] Render a scrollable message list inside the Shadow DOM. Reflect loaded
  history, new messages, resets, and ended sessions from the headless client.
- [x] Render plain-text user bubbles on the right and assistant bubbles on the
  left in left-to-right layouts.
- [x] Scroll to the latest message on history load, new messages, and reopen.
- [x] Use a polite ARIA live region for new assistant messages while the
  widget is open. Loading history does not replay notifications.

#### 5.3 Message input (`message_input.ts`)
- [x] Textarea with `Enter` to send, `Shift+Enter` for newline
- [x] Send button (disabled when empty, invalid, or loading)
- [x] Disable input and show a spinner while awaiting a send response

#### 5.4 Loading & error states
- [x] Show progress while loading history, sending a message, or ending a chat.
- [x] Show an error banner with Retry for recoverable widget operations.
- [x] Emit the client `error` event on failure. Preserve the draft and reuse its
  request ID when retrying an unchanged message from an active session.
- [x] Call `end_session()` from the explicit End chat control. The backend
  revokes the session, deletes anonymous history, and preserves authenticated
  history. Collapsing the widget preserves the active session.

#### 5.5 Theming (`styles.ts`)
- [x] CSS custom properties inside `:host`:
  ```css
  --chatbot-primary-color: #2563eb;
  --chatbot-background-color: #ffffff;
  --chatbot-text-color: #111827;
  --chatbot-border-radius: 16px;
  --chatbot-width: 360px;
  --chatbot-height: 560px;
  ```
- [x] Apply `ChatbotOptions.theme` to each widget instance and restore defaults
  when the attached client changes or is removed.
- [x] Support explicit bottom-left and bottom-right placement. Keep inline
  placement by default and constrain the panel to fit narrow viewports.

#### 5.6 Accessibility
- [x] Use native buttons with accessible names for the launcher, Send, Retry,
  and End chat.
- [x] Show keyboard focus indicators, including in forced-colors mode.
- [x] Support Tab navigation through and out of the widget. Preserve focus
  during sends and return it to the launcher when Escape closes the panel.
- [x] Expose progress and error announcements through persistent live regions.
  Verify their roles and announcement settings in Chrome's accessibility tree.
- [x] Verify a minimum contrast of 4.5:1 for regular text and 3:1 for control
  indicators in the default and representative dark themes.

#### 5.7 `mount()` implementation
- [x] `bot.mount(target)` resolves a selector or `HTMLElement`, registers the
  custom element, and appends `<chatbot-widget>` to the target.
- [x] `open()`, `close()`, and `toggle()` drive the widget panel state.
- [x] `destroy()` removes the element and cleans up listeners.

The local Playwright fixture page mounts the widget and sends and receives
messages through the backend. See the [Phase 5 browser acceptance instructions](docs/guides/phase-1-to-4-live-tests.md#phase-5-browser-acceptance).
The developer-facing demo app is the Phase 6 deliverable.

---

### Phase 6 — Public API, Package Exports & Demo
**Goal:** Clean, documented public API. Demo app works against local backend.

#### 6.1 Package exports (`index.ts`)
- [x] Export `Chatbot` and `ApiClient` from the package root
- [x] Export public contracts including `ChatbotOptions`, `ChatbotTheme`,
  `Message`, `ChatbotErrorCode`, event types, and token provider types.
- [x] Finalize the package's public export surface and keep internal
  implementation details private.

#### 6.2 SDK build
- [x] Current build uses `tsup.config.ts` and the `package.json` entry fields.
  ESM, CJS, and declarations passed the Phase 1–4 build.
- [x] Verify that the built ESM, CJS, and declaration entry points expose the
  final Phase 6 public API. `npm run test:package` checks both JavaScript
  entry points, NodeNext type resolution, and the package export boundary.

#### 6.3 Demo application
- [x] Provide the `#chatbot` mount target in `demo/index.html`.
- [x] Use the public SDK package from `demo/src/main.ts` to mount the widget
  with the endpoint, bot ID and anonymous token from `POST /demo/session`.
- [x] Issue sessions in the trusted Vite host for dev and preview. Keep the
  installation key server-side and check the request's Host and Origin.
- [x] Document [Docker and host startup](docs/guides/local-development-commands.md)
  and the optional `DEMO_REPLIES` setting.

**Verified deliverable** — Chrome exercised session retry, chat, End chat
and revoked-token rejection against the local backend with provider doubles.
The [live guide](docs/guides/phase-1-to-4-live-tests.md) describes this flow.
Separate Docker checks covered both loopback origins with sample replies.

---

### Phase 7 — Testing & Hardening
**Goal:** All critical paths covered by automated tests. Security review passed.

The Phase 1–6 suites and live acceptance checks provide a baseline. Phase 7
adds the remaining regression and browser coverage and reviews the release
security checklist. The [audit](docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md)
tracks additional proposals and verification gaps.

#### 7.1 Backend unit tests
- [x] `test_security.py` — password hashing, JWT sign/verify, expired token rejection
- [x] `test_chat_service.py` — conversation flow, rate limit enforcement, generation failure
- [x] Verify a knowledge-retrieval `AIProviderError` aborts before LLM
  generation and assistant-message persistence.
- [x] `test_auth_service.py` — operator login, SDK token issuance,
  wrong password, and anonymous-session lifecycle
- [x] `test_rate_limit_service.py` — Redis script contract and limit enforcement
- [x] Test anonymous session issuance, server-generated session IDs, expiry,
  idempotent revocation, and conversation deletion with fake Redis and database
  dependencies
- [x] Test authenticated conversation resumption after issuing a fresh SDK
  token, active-session token renewal, and rejection of expired/revoked tokens
- [x] Test knowledge ingestion validation and failure handling, update/delete/reindex behavior, retrieval and no-match behavior, and bot scoping with mocked embedding/index dependencies

#### 7.2 Backend integration tests
- [x] `test_auth_api.py` — operator login and installation-key session-token
  happy and error paths
- [x] `test_conversations_api.py` — create, authorized history, and cross-session rejection
- [x] `test_chat_api.py` — send response, invalid payload, rate limit and provider failure mapping
- [x] Exercise the route through real `ChatService` and `LLMService` with
  database, Redis, and provider SDK boundaries mocked; cover missing auth
  (401), invalid conversation UUID (422), a valid 4000-character message, a
  4001-character message (422), and whitespace-only content (422).
- [x] Verify conversation-not-found (404) and rate-limited (429) requests do
  not initialize the OpenAI provider.
- [x] In `test_main.py`, verify the exact `65,536`-byte accepted / `65,537`-byte
  `413` body-size boundary and assert `Access-Control-Allow-Origin` on `413`
  responses for configured origins.
- [x] Verify that a second anonymous session cannot read or send messages for a
  known conversation ID from another anonymous session, and that revocation or
  expiry blocks subsequent requests
- [x] Verify operator-only knowledge management and bot-scoped chat retrieval
  in the integration and opt-in live suites.

#### 7.3 SDK unit tests (Vitest)
- [x] `ApiClient` — request construction, auth headers, token-provider renewal,
  and error normalization
- [x] `ConversationStore` — anonymous temporary state and authenticated
  conversation persistence/restore
- [x] `EventEmitter` — subscribe, emit, unsubscribe
- [x] `Chatbot` client — initialization, `send_message()` flow, error propagation
- [x] Verify local session end and authenticated restoration in Vitest.
  The opt-in live run also verifies deletion of anonymous server data and
  restoration of authenticated history with a fresh token.

#### 7.4 Browser / E2E tests (Playwright)

Existing [widget tests](sdk/tests/browser/chat_widget.pw.ts) and the
[Phase 5 live test](sdk/tests/live/phase_5.pw.ts) cover all flows below.

- [x] Widget mounts on `bot.mount()`
- [x] Widget opens and closes
- [x] Sending a message shows user bubble + assistant response
- [x] Loading state appears during request
- [x] Error banner shows on network failure with retry
- [x] Authenticated conversation can be resumed after page refresh or return
  using a freshly issued SDK token
- [x] End chat revokes and deletes an anonymous conversation; a later visit
  starts a separate conversation
- [x] Keyboard navigation: Tab focus, Enter to send
- [x] Mobile viewport layout

#### 7.5 Security checklist
- [x] AI provider key never appears in SDK bundle or browser network traffic
- [x] Session token expires (15 min); active sessions can renew before expiry;
  platform JWT expires (1 hr)
- [x] Conversation history and message writes validate the token's access to
  the requested conversation.
- [x] Anonymous sessions are backend-generated, Redis-revocable, and scoped to
  a bot and session ID; a browser cannot choose the identity used for access
- [x] Authenticated conversation access is checked against a server-verified
  actor; SDK token renewal never exposes platform or long-lived credentials
- [x] Knowledge documents and retrieval results are isolated by bot; only the authorized operator can manage them
- [x] Ending an anonymous chat deletes its conversation and messages; ending
  an authenticated visit preserves the conversation subject to retention
- [x] Error responses never include stack traces or internal paths
- [x] Rate limiting returns `429` with `RATE_LIMITED` code
- [x] Passwords hashed with bcrypt, never logged
- [x] CORS allows only explicit origins
- [x] Message body size capped
- [x] Generalize `ChatRequestBodySizeLimitMiddleware` into a path-aware
  request body limiter covering other JSON endpoints such as `/api/v1/auth/*`
  and `POST /api/v1/conversations` with a 64 KiB default. Preserve the existing
  separate multipart ceiling and pre-parse authentication for knowledge
  uploads. Update `test_main.py` accordingly.

**Verified deliverable (2026-12-22):** All automated backend (378 passed, 3
skipped in Linux Docker), SDK (103 Vitest, 30 Chrome widget tests), live
Phase 1–4 and Phase 5 acceptance checks (`PG_COUNTS=0|1|2|1`), targeted live
audit probes, and Phase 7.5 security checks passed. Real AI-provider smoke
testing (`AUDIT-042`) remains deferred until credentials are configured for
live provider usage, and the optional `[local-embeddings]` Qwen3 model check
(`AUDIT-012`) remains pending when that extra is enabled.

---

### Phase 8 — Public GitHub Release
**Goal:** Repository is clean, documented, and ready to publish on GitHub for self-hosted/source use.

> [!NOTE]
> Per the 2026-12-25 decision, cloud deployment, npm registry publishing, and
> deploy/publish CD workflows were removed from Phase 8 scope. Local Docker
> files (`backend/Dockerfile`, `demo/Dockerfile`, `docker-compose.yml`), CI,
> the optional `v0.1.0` Git tag, and SDK documentation remain in scope.

#### 8.1 Local container packaging
- [x] Add `backend/Dockerfile` (multi-stage, non-root user) and the Compose
  `api` service. Both have local verification only.

#### 8.2 GitHub release tag
- [ ] Verify final ESM, CJS, and declaration builds (package remains
  `"private": true` for source/local use).
- [ ] Tag release `v0.1.0` in git (optional GitHub Release).

#### 8.3 CI
- [x] CI on push and pull request runs Ruff, mypy, pytest, SDK typecheck,
  SDK tests, widget tests, SDK build, package checks, demo tests and demo build.
- [ ] Add backend coverage reporting to the pull request CI job.

#### 8.4 Documentation
- [x] Root `README.md` documents the project, current local setup, and checks.
- [x] `sdk/README.md` — local installation/consumption, quick-start (5-line example), full API reference
- [x] Document all `ChatbotOptions`, `ChatbotTheme`, methods, events
- [x] Extend local development instructions with demo startup and its trusted
  host token flow.

**Planned deliverable:** A developer can clone the public GitHub repository,
run the backend and demo locally with Docker, build the SDK from source, and
integrate the widget using the documentation.

---

## Definition of Done (MVP)

Checked items have observed local or Phase 7 verification evidence (using
deterministic provider doubles). Cloud deployment and npm publishing are out of
scope per the 2026-12-25 decision.

- [x] Developer can clone the repository, build the SDK from source, and run
  the local Docker demo
- [x] Startup provisions one operator per installation. Public registration for
  additional owners is disabled.
- [x] The operator's trusted host backend obtains short-lived SDK session tokens
  using an installation-scoped server credential.
- [x] Anonymous sessions can exchange messages through the backend and headless SDK.
- [x] The operator can add, update, delete, and reindex knowledge for each bot.
- [x] Chat sends relevant passages from the selected bot's knowledge base to
  the generation adapter. The live test verified cross-bot isolation.
- [x] An authenticated user can resume an authorized saved conversation with a
  fresh SDK token
- [x] Anonymous sessions renew while active and are revoked/deleted on end or
  inactivity expiry
- [x] Widget mounts with ≤ 5 lines of code
- [x] User can send and receive text messages through the widget
- [x] Conversations have unique IDs
- [x] Authenticated message history persists on the backend (PostgreSQL)
- [x] SDK handles loading, errors, and retries gracefully
- [x] Widget is usable on desktop and mobile
- [x] UI is keyboard accessible
- [x] Private AI credentials never reach the browser
- [x] SDK ships TypeScript declaration files
- [x] Unit, integration, and browser tests pass (with AI provider test doubles)
- [x] README contains a working quick-start example

---

## Future Roadmap

```mermaid
flowchart LR
    V01["v0.1 MVP\nCore chat flow"] --> V02["v0.2\nStreaming SSE\nCustom launcher\nMore theme options"]
    V02 --> V03["v0.3\nWebhooks\nUsage limits\nAnalytics events\nMulti-bot config"]
    V03 --> V04["v0.4\nEnd-user file uploads\nFunction calling\nHuman handoff"]
    V04 --> V10["v1.0\nStable public API\nFramework adapters\nProduction docs\nSLA support"]
```

> [!TIP]
> Only move to v0.2 streaming after the core request path (`SDK → FastAPI → bot-scoped knowledge retrieval → LLM → DB → SDK`) is fully reliable and tested. Keep knowledge storage self-hostable, and avoid adding LangChain, agent frameworks, or microservices unless the selected design requires them.
