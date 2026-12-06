# Chatbot SDK — Master Implementation Plan

> [!IMPORTANT]
> This is the single authoritative implementation plan, synthesized from the SDK Implementation Plan and the Python Project Structure Guide. Follow phases in order. Do not skip ahead.

---

## Architecture Overview

```mermaid
flowchart TD
    A["Developer's Website / App"] -->|installs| B["TypeScript SDK\n(npm package)"]
    B -->|HTTPS + session token| C["FastAPI Backend"]
    C --> D[(PostgreSQL\nDurable data)]
    C --> E[(Redis\nRate limits & temp state)]
    C --> F["AI Provider\n(LLM)"]
    C --> G["Bot-scoped Knowledge Base\n(content and retrieval index)"]
```

**Core principles:** The browser SDK never holds a private AI key; credentials live on the backend. The MVP grounds each bot's answers in its operator-provided knowledge base. The knowledge-base storage and indexing design must be selected before implementation.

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
- Public self-registration for additional owners is out of scope. The
  operator bootstrap/provisioning mechanism and credential rotation rules must
  be implemented before the host integration is usable.
- This model does not remove authorization checks: every requested bot must
  belong to the installation's operator, and SDK tokens remain bot- and
  session-scoped.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Client SDK | TypeScript, Web Components, Shadow DOM |
| SDK bundler | `tsup` |
| SDK tests | Vitest + Playwright |
| Backend | Python 3.12+, FastAPI, Uvicorn |
| Validation | Pydantic v2, pydantic-settings |
| ORM | SQLAlchemy 2.x (async) |
| Migrations | Alembic |
| Database | PostgreSQL 16 |
| Cache / Rate-limit | Redis 7 |
| Auth | JWT (python-jose), bcrypt (passlib) |
| HTTP client | HTTPX |
| AI integration | Official provider SDK |
| Knowledge base | Bot-scoped operator content and retrieval; storage/index design in Phase 3.3 |
| Backend tests | pytest, pytest-asyncio |
| Linting | ruff, mypy |
| Local dev | Docker Compose |
| Distribution | npm |

---

## Repository Structure

```text
chatbot-platform/
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── .env.example
│   └── app/
│       ├── __init__.py
│       ├── main.py                        # Entry point — wires app, middleware, routers, startup
│       ├── api/
│       │   ├── __init__.py
│       │   ├── router.py                  # Root router
│       │   ├── dependencies.py            # Shared FastAPI deps (auth, session)
│       │   └── v1/
│       │       ├── __init__.py
│       │       ├── auth.py                # operator login, install-key SDK token, session end
│       │       ├── conversations.py       # create conversation, list messages
│       │       ├── chat.py                # send message, stream message
│       │       └── health.py
│       ├── core/
│       │   ├── config.py                  # pydantic-settings Settings class
│       │   ├── security.py                # JWT sign/verify, password hash
│       │   ├── errors.py                  # Global exception handlers
│       │   └── logging.py                 # Structured JSON logging
│       ├── database/
│       │   ├── base.py                    # DeclarativeBase
│       │   ├── session.py                 # AsyncEngine, get_session
│       │   └── repositories/
│       │       ├── conversation_repository.py
│       │       └── message_repository.py
│       ├── models/
│       │   ├── __init__.py
│       │   ├── user.py
│       │   ├── bot.py
│       │   ├── conversation.py
│       │   └── message.py
│       ├── schemas/
│       │   ├── __init__.py
│       │   ├── auth.py
│       │   ├── conversation.py
│       │   ├── message.py
│       │   ├── chat.py
│       │   └── common.py                  # ErrorResponse, pagination
│       ├── services/
│       │   ├── startup_service.py         # Default-bot idempotent init
│       │   ├── auth_service.py
│       │   ├── conversation_service.py
│       │   ├── chat_service.py            # Orchestrates send-message flow
│       │   ├── llm_service.py
│       │   └── rate_limit_service.py
│       ├── integrations/
│       │   ├── ai_provider.py             # LLMProvider protocol + implementation
│       │   └── redis_client.py
│       └── migrations/
│           ├── env.py
│           └── versions/
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── unit/
│       │   ├── test_auth_dependencies.py
│       │   ├── test_auth_service.py
│       │   ├── test_config.py
│       │   ├── test_database.py
│       │   ├── test_logging.py
│       │   ├── test_repositories.py
│       │   ├── test_security.py
│       │   ├── test_startup_service.py
│       │   └── test_chat_service.py        # planned
│       ├── integration/
│       │   ├── test_auth_api.py
│       │   ├── test_errors.py
│       │   ├── test_health.py
│       │   ├── test_main.py
│       │   ├── test_chat_api.py            # planned
│       │   └── test_conversations_api.py   # planned
│       └── fixtures/
│
├── sdk/
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsup.config.ts
│   ├── README.md
│   └── src/
│       ├── types.ts                       # Public TypeScript types & interfaces
│       ├── event_emitter.ts
│       ├── transport.ts                   # ApiClient (fetch, auth headers, errors)
│       ├── conversation_store.ts          # conversation ID, message state
│       ├── client.ts                      # Chatbot public class
│       ├── ui/
│       │   ├── chat_widget.ts             # Web Component root
│       │   ├── message_list.ts
│       │   ├── message_input.ts
│       │   └── styles.ts                  # CSS custom properties
│       └── index.ts                       # Package exports
│
├── demo/
│   ├── package.json
│   ├── index.html
│   └── src/
│       ├── main.ts
│       └── styles.css
│
├── docker-compose.yml
├── Makefile
├── README.md
├── .gitignore
├── .env.example
└── .github/
    └── workflows/
        └── ci.yml
```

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
    USERS ||--o{ BOTS : owns
    BOTS ||--o{ CONVERSATIONS : has
    USERS ||--o{ CONVERSATIONS : participates
    CONVERSATIONS ||--o{ MESSAGES : contains
```

**Required indexes:** `conversations.bot_id`, `conversations.user_id`,
`conversations.external_session_id`, `messages.conversation_id`,
`messages.created_at`

---

## API Contract

### Auth endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Operator credentials | Returns an operator platform JWT for operator-only management |
| POST | `/api/v1/auth/session_token` | Installation credential | Trusted host backend obtains a short-lived SDK token for a bot owned by this installation's operator |
| POST | `/api/v1/auth/session_token/refresh` | Current SDK token | Renew an active SDK session before token expiry |
| DELETE | `/api/v1/auth/session` | SDK token | End the current SDK session; delete anonymous chat data, preserve authenticated conversations |
| GET | `/api/v1/health` | — | Health check |

There is no public registration route. The first startup provisions the
configured operator from `OPERATOR_EMAIL` and `OPERATOR_BOOTSTRAP_PASSWORD`;
the bootstrap password can be removed after that account exists.

### Conversation & chat endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/conversations` | SDK token | Create conversation |
| POST | `/api/v1/conversations/{id}/messages` | SDK token | Send message → AI response |
| GET | `/api/v1/conversations/{id}/messages` | SDK token | Get message history |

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
4. While an anonymous chat is active, the SDK renews its short-lived token
   before expiry. Renewal preserves the same bot-scoped session and does not
   extend access after the session is ended or expires.
5. An explicit **End chat** action calls `DELETE /api/v1/auth/session`. The
   backend revokes the session, immediately deletes its conversation and
   messages, and the SDK clears its local conversation state. Revocation and
   deletion are idempotent.
6. Automatic inactivity expiry is the fallback when a tab closes, a browser
   crashes, or a leave request cannot be sent. Expiry revokes the session and
   deletes its conversation and messages. A revoked or expired session cannot
   retrieve or send messages for its former conversations.

### Authenticated conversation resumption

1. A registered platform user or a user authenticated by the host application
   may resume a saved conversation, subject to the configured conversation
   retention policy.
2. On return, the trusted backend authenticates the user and asks the platform
   for a fresh short-lived SDK token for that existing conversation. The
   platform verifies conversation ownership and binds the token to the
   authenticated actor, bot, and conversation/session.
3. During an active chat, the SDK renews its short-lived token before expiry
   using the current valid SDK token. If that token has expired, the trusted
   backend must re-authenticate the user and obtain a replacement; platform
   JWTs and long-lived renewal credentials are never exposed to the browser SDK.
4. Ending an authenticated user's visit revokes the current access session but
   does not delete the saved conversation. Authenticated conversation retention
   duration is a deployment/product setting that remains to be defined.

### Error format (all endpoints)

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many messages. Please try again later."
  }
}
```

| HTTP | Code |
|---|---|
| 400 | `INVALID_MESSAGE` / `INVALID_REQUEST` |
| 401 | `UNAUTHORIZED` |
| 403 | `FORBIDDEN` |
| 404 | `CONVERSATION_NOT_FOUND` |
| 429 | `RATE_LIMITED` |
| 502 | `AI_PROVIDER_ERROR` |
| 500 | `SERVER_ERROR` |

---

## SDK Public API

```ts
const bot = new Chatbot({
  endpoint: "https://api.example.com",
  bot_id: "bot_123",
  token: "session-token",
  welcome_message: "Hi! How can I help?",
  theme: { primary_color: "#2563eb" }
});

bot.mount("#chatbot");

// Methods
bot.open(); bot.close(); bot.toggle();
await bot.send_message("Hello");
await bot.clear_conversation();
bot.destroy();

// Events (each returns unsubscribe fn)
const unsub = bot.on("message", (msg) => {});
bot.on("error", (err) => {});
bot.on("conversation_created", ({ conversation_id }) => {});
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
- [x] Define `postgres:16` service (port 5432, named volume)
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
- [x] Create `sdk/package.json` with `tsup`, `typescript`, `vitest`, `playwright` as dev deps
- [x] Create `sdk/tsconfig.json`
- [x] Create `sdk/tsup.config.ts`
- [x] Create `demo/package.json`
- [ ] Install SDK npm dependencies and verify `npm run build` (pending; deferred until implementation is complete)

#### 1.5 Define all contracts (types first, no logic)
- [x] Write `sdk/src/types.ts` — `ChatbotOptions`, `ChatbotTheme`, `Message`, `ChatbotErrorCode`
- [x] Write `backend/app/schemas/auth.py` — `LoginRequest`, `LoginResponse`,
  `SessionTokenRequest`, `SessionTokenResponse`, `SessionClaims`
- [x] Write `backend/app/schemas/conversation.py` — `CreateConversationRequest`, `ConversationResponse`
- [x] Write `backend/app/schemas/message.py` — `MessageResponse`
- [x] Write `backend/app/schemas/chat.py` — `SendMessageRequest`, `SendMessageResponse`
- [x] Write `backend/app/schemas/common.py` — `ErrorDetail`, `ErrorResponse`

#### 1.6 CI skeleton
- [x] Add `.github/workflows/ci.yml` — runs `ruff check`, `mypy`, `pytest`, `npm test`, `npm run build`

**Deliverable:** Repository structure, configurations, SDK types, and backend schemas are defined and reviewed. Build verification remains pending until SDK dependencies can be installed and the build is run.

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
- [x] No secrets (keys, passwords, JWTs) in logs

#### 2.3 Database setup
- [x] Implement `app/database/base.py` — `DeclarativeBase`
- [x] Implement `app/database/session.py` — `AsyncEngine`, `AsyncSession`, `get_session` dependency
- [x] Implement `app/models/user.py`, `bot.py`, `conversation.py`, `message.py`
- [x] Configure `alembic.ini` and `migrations/env.py` for async
- [x] Generate and run initial migration: users, bots, conversations, messages,
  and indexes (the initial and external-session migrations are applied to local
  PostgreSQL; Alembic reports `20261116_02 (head)`)

#### 2.4 Security utilities
- [x] Implement `app/core/security.py`:
  - [x] `hash_password(plain)` → `bcrypt` hash; reject passwords over bcrypt's
    72-byte UTF-8 input limit rather than silently truncating them
  - [x] `verify_password(plain, hash)` → bool
  - [x] `create_platform_jwt(user_id)` → signed JWT (iss, sub, exp, aud claims)
  - [x] `decode_platform_jwt(token)` → payload or raise
  - [x] `create_session_token(bot_id, session_id, session_kind, external_user_id?)`
    → short-lived JWT (15 min) with issuer, audience, bot ID, session ID,
    session-kind, and authenticated external-identity claims where applicable;
    session kind is `anonymous` or `authenticated`
  - [x] `decode_session_token(token)` → validated payload or raise; rejects missing
    or malformed session claims

#### 2.5 Global error handler
- [x] Implement `app/core/errors.py` — FastAPI exception handler that always returns `ErrorResponse` shape; never exposes stack traces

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
  - [x] `create_session_token(bot_id, external_user_id)` — validates that the
    bot belongs to the installation operator; for an anonymous external visitor,
    generates a server-side opaque session ID, stores its active bot-scoped
    record in Redis, and returns a short-lived SDK token
  - [x] `end_anonymous_session(session_claims)` — idempotently revokes only the
    caller's active anonymous session in Redis; Phase 2.11 also deletes its
    conversations and messages
  - [x] Add a forward Alembic migration and model update for nullable
    `conversations.external_session_id`; keep `external_user_id` available for
    trusted host identities rather than using browser-provided values as an
    authorization source (applied to local PostgreSQL)
- [x] Implement `app/api/v1/auth.py`:
  - [x] `POST /api/v1/auth/login`
  - [x] `POST /api/v1/auth/session_token` (requires the installation credential;
    called from the trusted host backend, never from SDK code)
  - [x] `DELETE /api/v1/auth/session` (requires SDK token; ends the current
    anonymous external session, deletes its data, and returns `204 No Content`)
- [x] Implement `app/api/dependencies.py`:
  - [x] `get_installation_credential` — validates current or previous
    installation key in constant time
  - [x] `get_current_platform_user` — decodes platform JWT, loads active user
  - [x] `get_session_claims` — decodes SDK session token and, for anonymous
    sessions, verifies its active Redis record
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
- [x] Change `POST /api/v1/auth/session_token` to require that credential and
  verify the requested bot belongs to the installation's operator.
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
- [x] Apply the limits to conversation creation and history routes, return 429
  with `Retry-After` when a cap is reached, and fail closed with 503 when Redis
  cannot enforce the limits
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

**✅ Deliverable:** Backend starts via `uvicorn`, migrations run, the single
operator is bootstrapped, the trusted host backend can obtain scoped anonymous
and authenticated SDK tokens, conversation routes work, and session/installation
limits are enforced end-to-end.

---

### Phase 3 — AI Integration, Knowledge Base & Core Chat Flow
**Goal:** Full round-trip: send message → retrieve relevant bot-specific knowledge → LLM → response stored in DB → returned to caller.

#### 3.1 AI provider adapter
- [x] Define the `LLMProvider` protocol and normalized chat-message contract in
  `app/integrations/ai_provider.py`:
  ```python
  class LLMProvider(Protocol):
      async def generate_response(
          self, messages: list[dict], system_prompt: str | None = None
      ) -> str: ...
      async def aclose(self) -> None: ...
  ```
- [x] Implement async adapters for OpenAI, Gemini, Anthropic, and OpenRouter
  using their official SDKs or documented OpenAI-compatible integration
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
- [x] Before coding, decide and record: the secure operator-only ingestion/management path (for example, a protected API or local CLI); supported source formats and size limits; embedding provider/model and settings; durable content/index storage; chunking and retrieval behavior; source metadata and no-match behavior; and update, delete, and reindex semantics
- [x] Define bot-scoped knowledge-document and indexed-chunk contracts; add required database migration and repository operations
- [x] Implement validated ingestion and indexing for the selected source formats, with safe handling of partial failures and reindexing
- [x] Implement retrieval that searches only the requested bot's knowledge base and returns bounded relevant passages with source metadata
- [x] Keep operator management access server-side; do not expose installation credentials or provider keys through the SDK
- [x] Add focused tests for validation, indexing failures, update/delete/reindex, retrieval, no-match behavior, and strict cross-bot isolation; mock embedding and index dependencies

**Deliverable:** The operator can manage a bot's knowledge through the selected secure workflow, and backend retrieval returns only relevant content indexed for that bot.

#### 3.4 Chat service (orchestrator)
- [x] Implement `app/services/chat_service.py`:
  1. Validate session token ownership of conversation for the authenticated
     actor or anonymous session, including active anonymous-session status
  2. Apply the shared session and installation request limits before any
     provider call
  3. Persist user message
  4. Load full conversation history
  5. Retrieve relevant passages from the current bot's knowledge base
  6. Call the LLM service with history, `bot.system_prompt`, and retrieved passages
  7. Persist assistant message
  8. Return both messages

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

**✅ Deliverable:** `curl` a message → backend retrieves relevant content for that bot → LLM responds → both messages are saved to DB → correct JSON returned.

---

### Phase 4 — SDK Transport & State
**Goal:** TypeScript SDK can communicate with the backend without any UI.

#### 4.1 API client (`transport.ts`)
- [ ] `ApiClient` class:
  - Stores `endpoint`, `bot_id`, and the current short-lived token
  - Sets `Authorization: Bearer <token>` header on all requests
  - Renews an active session before expiry with its current valid SDK token;
    after expiry, obtains a replacement through a host-provided asynchronous
    token provider without exposing platform or renewal credentials
  - Implements request timeout (configurable, default 30s)
  - Normalizes HTTP errors → typed `ChatbotError` using both status code and `error.code` from body
  - Methods: `createConversation()`, `sendMessage(convId, content)`, `getMessages(convId)`, `endSession()`

#### 4.2 Event emitter (`event_emitter.ts`)
- [ ] `EventEmitter` class with `on(event, handler)` → returns unsubscribe function
- [ ] Events: `open`, `close`, `message`, `conversation_created`, `error`

#### 4.3 Conversation store (`conversation_store.ts`)
- [ ] `ConversationStore` class:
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
- [ ] `Chatbot` class (no UI yet):
  - Constructor accepts `ChatbotOptions`, wires `ApiClient`, `EventEmitter`, `ConversationStore`
  - `initialize()` — restore or create conversation, load history
  - `send_message(content)` — validates, calls `ApiClient`, updates store, emits events
  - `clear_conversation()` — resets store, creates new conversation
  - `end_session()` — explicitly ends an anonymous external session, then
    clears local conversation state; it does not mint a replacement token
  - Authenticated initialization restores the prior conversation and obtains
    a fresh SDK token through the configured token provider
  - `destroy()` — removes listeners, clears state

**✅ Deliverable:** SDK test script can create a conversation and exchange messages with the backend purely via TypeScript API (no DOM).

---

### Phase 5 — Chat Widget (UI)
**Goal:** Fully interactive embeddable widget using Web Components + Shadow DOM.

#### 5.1 Web Component root (`chat_widget.ts`)
- [ ] Define `<chatbot-widget>` custom element
- [ ] Attach Shadow DOM
- [ ] Render widget shell: launcher button + collapsible panel
- [ ] Wire to `Chatbot` client instance passed in via property

#### 5.2 Message list (`message_list.ts`)
- [ ] Scrollable message list inside Shadow DOM
- [ ] User bubble (right-aligned) and assistant bubble (left-aligned)
- [ ] Auto-scroll to latest message
- [ ] ARIA live region for new assistant messages

#### 5.3 Message input (`message_input.ts`)
- [ ] Textarea with `Enter` to send, `Shift+Enter` for newline
- [ ] Send button (disabled when empty or loading)
- [ ] Disabled + loading spinner state while awaiting response

#### 5.4 Loading & error states
- [ ] Loading indicator (animated dots or spinner)
- [ ] Error message banner with retry button
- [ ] Emit `error` event on failure; preserve failed user message in input
- [ ] Provide an explicit End chat control for anonymous sessions that calls
  `end_session()` and deletes the anonymous conversation; closing or
  collapsing the widget alone must not be treated as reliable session
  revocation. Ending an authenticated visit must preserve its saved conversation.

#### 5.5 Theming (`styles.ts`)
- [ ] CSS custom properties inside `:host`:
  ```css
  --chatbot-primary-color: #2563eb;
  --chatbot-background-color: #ffffff;
  --chatbot-text-color: #111827;
  --chatbot-border-radius: 16px;
  --chatbot-width: 360px;
  --chatbot-height: 560px;
  ```
- [ ] Apply theme values from `ChatbotOptions.theme` to custom properties

#### 5.6 Accessibility
- [ ] Semantic `<button>` elements with `aria-label`
- [ ] Visible focus indicators
- [ ] Keyboard navigation for all interactive elements
- [ ] Announce loading + error states to screen readers
- [ ] Sufficient color contrast ratios

#### 5.7 `mount()` implementation
- [ ] `bot.mount(target)` — resolves selector or `HTMLElement`, registers custom element, appends `<chatbot-widget>` to target
- [ ] `open()`, `close()`, `toggle()` — drive the widget panel state
- [ ] `destroy()` — remove element from DOM, clean up listeners

**✅ Deliverable:** User can type in the demo app, send a message, and receive an AI response through the widget.

---

### Phase 6 — Public API, Package Exports & Demo
**Goal:** Clean, documented public API. Demo app works against local backend.

#### 6.1 Package exports (`index.ts`)
- [ ] Export `Chatbot` class
- [ ] Export all public types: `ChatbotOptions`, `ChatbotTheme`, `Message`, `ChatbotErrorCode`, event types
- [ ] No internal implementation details exported

#### 6.2 SDK build
- [ ] `tsup.config.ts` — builds ESM + CJS + `.d.ts` declaration files
- [ ] `package.json` `main`, `module`, `types`, `exports` fields set correctly

#### 6.3 Demo application
- [ ] `demo/index.html` — minimal page with `<div id="chatbot">`
- [ ] `demo/src/main.ts` — reads `VITE_SESSION_TOKEN` and `VITE_ENDPOINT` from env; mounts bot
- [ ] Demo token flow obtains short-lived SDK tokens from a trusted local host
  backend; it never exposes the installation credential in browser code

**✅ Deliverable:** Developers can use the full SDK through a small documented API. Demo runs against local backend.

---

### Phase 7 — Testing & Hardening
**Goal:** All critical paths covered by automated tests. Security review passed.

#### 7.1 Backend unit tests
- [ ] `test_security.py` — password hashing, JWT sign/verify, expired token rejection
- [ ] `test_chat_service.py` — conversation flow, rate limit enforcement, AI error handling
- [ ] Verify a knowledge-retrieval `AIProviderError` aborts before LLM
  generation and assistant-message persistence.
- [ ] `test_auth_service.py` — operator login, installation-key token issuance,
  wrong password, and anonymous-session lifecycle
- [ ] `test_rate_limit_service.py` — counter increments, limit enforcement
- [ ] Test anonymous session issuance, server-generated session IDs, expiry,
  idempotent revocation, and conversation deletion with fake Redis and database
  dependencies
- [ ] Test authenticated conversation resumption after issuing a fresh SDK
  token, active-session token renewal, and rejection of expired/revoked tokens
- [ ] Test knowledge ingestion validation and failure handling, update/delete/reindex behavior, retrieval and no-match behavior, and cross-bot isolation with mocked embedding/index dependencies

#### 7.2 Backend integration tests
- [ ] `test_auth_api.py` — operator login and installation-key session-token
  happy and error paths
- [ ] `test_conversations_api.py` — create, ownership check, unauthorized access
- [ ] `test_chat_api.py` — send message, history, rate limiting, invalid payload, AI provider failure
- [ ] Exercise the route through real `ChatService` and `LLMService` with
  database, Redis, and provider SDK boundaries mocked; cover missing auth
  (401), invalid conversation UUID (422), a valid 4000-character message, a
  4001-character message (422), and whitespace-only content (422 once Phase
  3.6 validation is implemented).
- [x] Verify conversation-not-found (404) and rate-limited (429) requests do
  not initialize the OpenAI provider.
- [ ] In `test_main.py`, verify the exact `65,536`-byte accepted / `65,537`-byte
  `413` body-size boundary and assert `Access-Control-Allow-Origin` on `413`
  responses for configured origins.
- [ ] Verify that a second anonymous session cannot read or send messages for a
  known conversation ID from another anonymous session, and that revocation or
  expiry blocks subsequent requests
- [ ] Verify operator-only knowledge management and that chat retrieval is restricted to the conversation's bot

#### 7.3 SDK unit tests (Vitest)
- [ ] `ApiClient` — request construction, auth headers, token-provider renewal,
  and error normalization
- [ ] `ConversationStore` — anonymous temporary state and authenticated
  conversation persistence/restore
- [ ] `EventEmitter` — subscribe, emit, unsubscribe
- [ ] `Chatbot` client — initialization, send_message flow, error propagation
- [ ] Verify anonymous `end_session()` deletes server conversation data and
  clears local state; verify authenticated sessions can restore a saved
  conversation with a fresh token

#### 7.4 Browser / E2E tests (Playwright)
- [ ] Widget mounts on `bot.mount()`
- [ ] Widget opens and closes
- [ ] Sending a message shows user bubble + assistant response
- [ ] Loading state appears during request
- [ ] Error banner shows on network failure with retry
- [ ] Authenticated conversation can be resumed after page refresh or return
  using a freshly issued SDK token
- [ ] End chat revokes and deletes an anonymous conversation; a later visit
  starts a separate conversation
- [ ] Keyboard navigation: Tab focus, Enter to send
- [ ] Mobile viewport layout

#### 7.5 Security checklist
- [ ] AI provider key never appears in SDK bundle or browser network traffic
- [ ] Session token expires (15 min); active sessions can renew before expiry;
  platform JWT expires (1 hr)
- [ ] All requests validate conversation ownership
- [ ] Anonymous sessions are backend-generated, Redis-revocable, and scoped to
  a bot and session ID; a browser cannot choose the identity used for access
- [ ] Authenticated conversation access is checked against a server-verified
  actor; SDK token renewal never exposes platform or long-lived credentials
- [ ] Knowledge documents and retrieval results are isolated by bot; only the authorized operator can manage them
- [ ] Ending an anonymous chat deletes its conversation and messages; ending
  an authenticated visit preserves the conversation subject to retention
- [ ] Error responses never include stack traces or internal paths
- [ ] Rate limiting returns `429` with `RATE_LIMITED` code
- [ ] Passwords hashed with bcrypt, never logged
- [ ] CORS allows only explicit origins
- [ ] Message body size capped
- [ ] Generalize `ChatRequestBodySizeLimitMiddleware` into a path-aware
  request body limiter (`64 KiB` default cap on non-upload JSON endpoints such
  as `/api/v1/auth/*` and `POST /api/v1/conversations`, while exempting
  `/knowledge/documents` so `_read_bounded_upload` continues enforcing
  `kb_max_document_bytes` or deriving a safe ceiling above it), and update
  `test_main.py` accordingly.

**✅ Deliverable:** MVP passes all automated tests. Security checklist signed off.

---

### Phase 8 — Deployment & Publishing
**Goal:** External developer can `npm install` and point at a live backend.

#### 8.1 Backend deployment
- [ ] Finalize `backend/Dockerfile` (multi-stage, non-root user)
- [ ] Update `docker-compose.yml` with `api` service
- [ ] Deploy to cloud (managed PostgreSQL, managed Redis, HTTPS)
- [ ] Set all env vars via secrets manager (never in image)
- [ ] Run `alembic upgrade head` as part of deploy step
- [ ] Confirm health check returns `{"status": "ok"}`
- [ ] Enable structured logging + error monitoring

#### 8.2 SDK publishing
- [ ] Run `npm run build` — verify ESM + CJS + declarations output
- [ ] `npm publish --access public`
- [ ] Tag release `v0.1.0` in git

#### 8.3 CI/CD
- [ ] CI: on every PR — `ruff check`, `mypy`, `pytest --cov`, `npm test`, `npm run build`
- [ ] CD: on tag push — build Docker image, deploy backend, publish SDK to npm

#### 8.4 Documentation
- [ ] Root `README.md` — overview, architecture diagram
- [ ] `sdk/README.md` — installation, quick-start (5-line example), full API reference
- [ ] Document all `ChatbotOptions`, `ChatbotTheme`, methods, events
- [ ] Add local dev setup instructions (Docker Compose, env vars, demo startup)

**✅ Deliverable:** External developer can `npm install`, get a session token, and have a working chatbot in their app.

---

## Definition of Done (MVP)

- [ ] Developer installs SDK with `npm install`
- [ ] One operator is securely bootstrapped per installation; public
  registration for additional owners is disabled
- [ ] The operator's trusted host backend obtains short-lived SDK session tokens
  using an installation-scoped server credential
- [ ] End users can chat without creating platform accounts
- [ ] The operator can add, update, delete, and reindex knowledge for each bot through the selected secure operator workflow
- [ ] Chat responses use relevant passages from that bot's knowledge base; retrieval cannot return another bot's content
- [ ] Authenticated user can resume an authorized saved conversation with a
  fresh SDK token
- [ ] Anonymous sessions renew while active and are revoked/deleted on end or
  inactivity expiry
- [ ] Widget mounts with ≤ 5 lines of code
- [ ] User can send and receive text messages
- [ ] Conversations have unique IDs
- [ ] Message history persists on the backend (PostgreSQL)
- [ ] SDK handles loading, errors, and retries gracefully
- [ ] Widget is usable on desktop and mobile
- [ ] UI is keyboard accessible
- [ ] Private AI credentials never reach the browser
- [ ] SDK ships TypeScript declaration files
- [ ] Unit, integration, and browser tests pass
- [ ] README contains a working quick-start example
- [ ] Demo works against the deployed backend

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
