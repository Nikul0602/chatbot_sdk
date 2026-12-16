# Production-Ready Python Chatbot Platform

> Historical planning input. Use the [master plan](../../MASTER_IMPLEMENTATION_PLAN.md)
> for current scope, the [README](../../README.md) for setup and the
> [status record](../agent-context/STATUS.md) for implementation evidence.

## Project Structure and Architecture Guide

## 1. Purpose

This guide defines a professional project structure for building a production-ready chatbot platform with:

- A Python and FastAPI backend
- A TypeScript SDK for client applications
- An embeddable chat widget
- PostgreSQL for durable storage
- Redis for caching, rate limiting, and temporary state
- An external large language model provider
- Docker-based local development and deployment

The architecture is intentionally modular without introducing unnecessary microservices or frameworks during the initial implementation.

---

## 2. Architectural Principle

The product should be treated as three connected components rather than one large application:

```text
                    CHATBOT PLATFORM
                           │
          ┌────────────────┼────────────────┐
          │                │                │
          ▼                ▼                ▼
      TypeScript        Python API       Dashboard
          SDK           and services     and analytics
          │                │                │
          ▼                ▼                ▼
     Customer apps     AI, database,    Administration
     and websites      authentication   and monitoring
```

### Responsibilities

| Component | Responsibility |
|---|---|
| TypeScript SDK | Client-side integration, chat state, events, and UI mounting |
| Python backend | Authentication, conversations, messages, AI orchestration, and persistence |
| Chat widget | Optional embeddable user interface |
| PostgreSQL | Users, bots, conversations, messages, and configuration |
| Redis | Rate limits, caching, temporary sessions, and background-job state |
| AI provider | Response generation and optional streaming |
| Dashboard | Bot configuration, analytics, and operational management |

The Python backend is the platform API. It is not the browser SDK. The TypeScript SDK is the package installed by customer applications.

---

## 3. Recommended Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Client SDK | TypeScript | Public SDK installed by developers |
| UI | Web Components or React | Embeddable chat interface |
| Backend API | Python and FastAPI | HTTP API and application services |
| Validation | Pydantic v2 | Request, response, and configuration validation |
| ORM | SQLAlchemy 2.x | Database access and models |
| Migrations | Alembic | Version-controlled database migrations |
| Database | PostgreSQL | Durable application data |
| Cache | Redis | Rate limits, caching, and temporary state |
| Authentication | JWT or API keys | Authenticate users and SDK clients |
| HTTP client | HTTPX | External service communication |
| AI integration | Official provider SDK | LLM communication |
| Streaming | Server-Sent Events | Streaming assistant responses |
| Testing | pytest and Vitest | Backend and SDK testing |
| Packaging | npm and optional PyPI | SDK and reusable Python package distribution |
| Deployment | Docker | Reproducible environments |
| Observability | Structured logging and metrics | Production monitoring |

### Initial implementation recommendation

Start with:

- One FastAPI application
- One PostgreSQL database
- One Redis instance
- One TypeScript SDK
- One AI provider integration
- One deployable backend container

Do not introduce LangChain, vector databases, agent frameworks, or microservices until the basic chat flow is reliable and measurable.

---

## 4. Python Backend Dependencies

Use a `pyproject.toml` file as the primary dependency and project configuration file.

Core dependencies:

```bash
pip install \
  fastapi \
  "uvicorn[standard]" \
  pydantic \
  pydantic-settings \
  sqlalchemy \
  "psycopg[binary]" \
  alembic \
  httpx \
  redis \
  python-jose \
  passlib[bcrypt] \
  python-multipart
```

Development dependencies should include:

```bash
pip install \
  pytest \
  pytest-asyncio \
  pytest-cov \
  ruff \
  mypy \
  pre-commit
```

Install the official SDK for the selected AI provider separately. Use the provider's maintained Python package instead of implementing authentication and request handling manually with raw HTTP calls.

---

## 5. Recommended Repository Structure

```text
chatbot-platform/
│
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── .env.example
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   │
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── router.py
│   │   │   ├── dependencies.py
│   │   │   │
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── auth.py
│   │   │       ├── chat.py
│   │   │       ├── conversations.py
│   │   │       ├── health.py
│   │   │       └── users.py
│   │   │
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   ├── security.py
│   │   │   └── errors.py
│   │   │
│   │   ├── database/
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   └── repositories/
│   │   │       ├── conversation_repository.py
│   │   │       └── message_repository.py
│   │   │
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── user.py
│   │   │   ├── bot.py
│   │   │   ├── conversation.py
│   │   │   └── message.py
│   │   │
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── chat.py
│   │   │   ├── conversation.py
│   │   │   ├── message.py
│   │   │   └── common.py
│   │   │
│   │   ├── services/
│   │   │   ├── chat_service.py
│   │   │   ├── conversation_service.py
│   │   │   ├── llm_service.py
│   │   │   ├── auth_service.py
│   │   │   └── rate_limit_service.py
│   │   │
│   │   ├── integrations/
│   │   │   ├── ai_provider.py
│   │   │   ├── redis_client.py
│   │   │   └── email_provider.py
│   │   │
│   │   └── workers/
│   │       └── tasks.py
│   │
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/
│   │
│   └── tests/
│       ├── conftest.py
│       ├── unit/
│       │   ├── test_chat_service.py
│       │   └── test_security.py
│       ├── integration/
│       │   ├── test_chat_api.py
│       │   └── test_conversations_api.py
│       └── fixtures/
│
├── sdk/
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsup.config.ts
│   ├── README.md
│   └── src/
│       ├── client.ts
│       ├── chat.ts
│       ├── events.ts
│       ├── transport.ts
│       ├── types.ts
│       └── index.ts
│
├── widget/
│   ├── package.json
│   └── src/
│       ├── ChatWidget.ts
│       ├── MessageList.ts
│       ├── InputBox.ts
│       └── styles.ts
│
├── dashboard/
│   └── README.md
│
├── docker-compose.yml
├── Makefile
├── README.md
├── .gitignore
└── .github/
    └── workflows/
        └── ci.yml
```

---

## 6. Backend Module Responsibilities

### `app/main.py`

Application entry point responsible for:

- Creating the FastAPI application
- Registering middleware
- Registering API routers
- Configuring startup and shutdown hooks
- Exposing health checks

Keep business logic out of this file.

### `app/api/`

Contains HTTP routes and dependency wiring.

Route handlers should be thin. They should:

1. Parse and validate the request.
2. Resolve dependencies.
3. Call a service.
4. Return a response schema.

They should not contain direct AI-provider or database logic.

### `app/schemas/`

Contains Pydantic models for external API contracts.

Schemas define:

- Request bodies
- Response bodies
- Query parameters
- Authentication payloads
- Error payloads

### `app/models/`

Contains SQLAlchemy database models. Database models should not be returned directly from API routes. Convert them into response schemas.

### `app/services/`

Contains business logic and application workflows.

Examples:

- Loading conversation history
- Creating user and assistant messages
- Calling the LLM
- Applying bot configuration
- Enforcing message limits
- Coordinating database and cache operations

### `app/database/`

Contains:

- SQLAlchemy engine configuration
- Async session management
- Base model metadata
- Repository abstractions

### `app/integrations/`

Contains external service adapters. This keeps the rest of the application independent from a specific provider.

For example:

```python
class LLMProvider(Protocol):
    async def generate_response(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
    ) -> str: ...
```

A provider-specific implementation can then satisfy this interface without leaking provider-specific code throughout the application.

---

## 7. Application Configuration

Use `pydantic-settings` for typed environment configuration.

```python
# app/core/config.py

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Chatbot API"
    environment: str = "development"
    debug: bool = False

    database_url: str
    redis_url: str

    ai_provider_api_key: str
    ai_provider_model: str

    jwt_secret: str
    allowed_origins: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

Example `.env.example`:

```env
APP_NAME=Chatbot API
ENVIRONMENT=development
DEBUG=true

DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/chatbot
REDIS_URL=redis://localhost:6379/0

AI_PROVIDER_API_KEY=replace-me
AI_PROVIDER_MODEL=replace-me

JWT_SECRET=replace-with-a-long-random-secret
ALLOWED_ORIGINS=http://localhost:5173
```

Never commit `.env` files or production secrets to source control.

---

## 8. Database Design

### Users

```text
users
-----
id
email
hashed_password
is_active
created_at
updated_at
```

### Bots

```text
bots
----
id
owner_id
name
system_prompt
model
configuration
created_at
updated_at
```

### Conversations

```text
conversations
-------------
id
bot_id
user_id
external_user_id
metadata
created_at
updated_at
```

### Messages

```text
messages
--------
id
conversation_id
role
content
provider_message_id
token_count
created_at
```

Recommended indexes:

- `conversations.bot_id`
- `conversations.user_id`
- `messages.conversation_id`
- `messages.created_at`

Use Alembic for all schema changes:

```bash
alembic revision --autogenerate -m "create conversations and messages"
alembic upgrade head
```

Do not modify production database tables manually without creating a corresponding migration.

---

## 9. API Design

This proposed route list includes `/messages/stream` for v0.2. The MVP
returns the complete message pair from the non-streaming endpoint. See the
[current API contract](../../MASTER_IMPLEMENTATION_PLAN.md#api-contract).

```text
/api/v1/health
/api/v1/auth
/api/v1/conversations
/api/v1/conversations/{conversation_id}/messages
/api/v1/conversations/{conversation_id}/messages/stream
```

### Create a conversation

```http
POST /api/v1/conversations
Authorization: Bearer SESSION_TOKEN
Content-Type: application/json
```

Request:

```json
{
  "bot_id": "bot_123",
  "external_user_id": "customer_456",
  "metadata": {}
}
```

Response:

```json
{
  "id": "conv_123",
  "bot_id": "bot_123",
  "created_at": "2026-09-29T10:00:00Z"
}
```

### Send a message

```http
POST /api/v1/conversations/conv_123/messages
Authorization: Bearer SESSION_TOKEN
Content-Type: application/json
```

Request:

```json
{
  "message": "Where is my order?"
}
```

Response:

```json
{
  "user_message": {
    "id": "msg_1",
    "role": "user",
    "content": "Where is my order?",
    "created_at": "2026-09-29T10:00:01Z"
  },
  "assistant_message": {
    "id": "msg_2",
    "role": "assistant",
    "content": "I can help you check that.",
    "created_at": "2026-09-29T10:00:02Z"
  }
}
```

### Stream a response

> Future v0.2 example. The current API and SDK do not implement this route
> or Server-Sent Events. See the [roadmap](../../MASTER_IMPLEMENTATION_PLAN.md#future-roadmap).

```http
POST /api/v1/conversations/conv_123/messages/stream
Accept: text/event-stream
```

Use Server-Sent Events for initial response streaming. WebSockets should only be introduced if the product later requires bidirectional real-time communication.

---

## 10. FastAPI Layering Example

### Request schema

```python
# app/schemas/chat.py

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    conversation_id: str
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    message: str
    conversation_id: str
```

### Route

```python
# app/api/v1/chat.py

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    service = ChatService(session=session)

    response = await service.generate_response(
        conversation_id=request.conversation_id,
        message=request.message,
    )

    return ChatResponse(
        message=response,
        conversation_id=request.conversation_id,
    )
```

### Service

```python
# app/services/chat_service.py

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.conversation_service import ConversationService
from app.services.llm_service import LLMService


class ChatService:
    def __init__(self, session: AsyncSession):
        self.conversation_service = ConversationService(session)
        self.llm_service = LLMService()

    async def generate_response(
        self,
        conversation_id: str,
        message: str,
    ) -> str:
        await self.conversation_service.add_user_message(
            conversation_id=conversation_id,
            content=message,
        )

        history = await self.conversation_service.get_messages(
            conversation_id=conversation_id,
        )

        response = await self.llm_service.generate_response(history)

        await self.conversation_service.add_assistant_message(
            conversation_id=conversation_id,
            content=response,
        )

        return response
```

The service layer should coordinate the workflow. Provider-specific details should remain in `llm_service.py` or an adapter under `integrations/`.

---

## 11. TypeScript SDK Responsibilities

The TypeScript SDK is what external developers install:

```bash
npm install your-chatbot-sdk
```

Example:

```typescript
import { Chatbot } from "your-chatbot-sdk";

const chatbot = new Chatbot({
  botId: "bot_123",
  endpoint: "https://api.example.com",
  token: "short-lived-session-token"
});

chatbot.mount("#chat");
```

The SDK should own:

- API communication
- Conversation ID management
- Loading and error states
- Event subscriptions
- Optional UI mounting
- Browser-safe configuration

The SDK should not own:

- Private AI provider credentials
- Database access
- LLM provider calls
- Trust decisions about conversation ownership
- Server-side authorization

Recommended SDK files:

```text
sdk/src/
├── client.ts       # Main public Chatbot class
├── transport.ts    # HTTP and SSE communication
├── chat.ts         # Message and conversation operations
├── events.ts       # Event emitter
├── types.ts        # Public TypeScript types
└── index.ts        # Package exports
```

---

## 12. Authentication Model

Use different credentials for different trust boundaries.

### Browser SDK

Use one of:

- A short-lived session token issued by the host application
- A restricted public client key
- A backend-generated signed token

### Backend

Use:

- Private AI provider keys
- Database credentials
- Redis credentials
- JWT signing secrets
- Internal service credentials

The browser must never receive a private AI key.

Required protections:

- HTTPS in production
- Token expiration
- Origin allowlisting
- Rate limiting
- Message length limits
- Conversation ownership checks
- Request body limits
- Secure password hashing if password authentication is provided
- Safe error responses
- Audit logging for administrative actions

---

## 13. Redis Usage

Redis should support the application without becoming the source of truth for durable data.

Recommended uses:

- Per-user or per-token rate limiting
- Short-lived session data
- Response caching where safe
- Distributed locks
- Background job state
- Temporary streaming state

PostgreSQL remains the source of truth for:

- Users
- Bots
- Conversations
- Messages
- Billing or usage records

---

## 14. Error Handling

Use a consistent API error format.

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many requests. Please try again later."
  }
}
```

Suggested error codes:

```text
UNAUTHORIZED
FORBIDDEN
INVALID_REQUEST
CONVERSATION_NOT_FOUND
MESSAGE_TOO_LONG
RATE_LIMITED
AI_PROVIDER_ERROR
DATABASE_ERROR
INTERNAL_ERROR
```

FastAPI exception handlers should:

- Return stable error schemas
- Log internal details server-side
- Avoid exposing stack traces
- Attach a request or correlation ID
- Distinguish retryable from non-retryable errors

---

## 15. Testing Strategy

### Unit tests

Use pytest for:

- Service logic
- Authentication helpers
- Request validation
- LLM adapter behavior
- Conversation ownership checks
- Rate-limit calculations
- Error mapping

### API integration tests

Test:

- Health checks
- Authentication failures
- Conversation creation
- Message submission
- Message history retrieval
- Invalid request payloads
- Rate limiting
- AI provider failures

Use a dedicated test database or isolated containers. Do not run integration tests against production data.

### SDK tests

Use Vitest for:

- Client initialization
- Request construction
- Event handling
- Conversation persistence
- Error handling

Use Playwright for:

- Widget mounting
- Sending messages
- Loading states
- Retry behavior
- Responsive layout
- Keyboard accessibility

### Test command examples

```bash
pytest
pytest --cov=app
npm test
npm run build
```

---

## 16. Code Quality Standards

Recommended tooling:

```bash
ruff check .
ruff format .
mypy app
pytest
```

Project standards:

- Use type hints for public functions.
- Keep route handlers thin.
- Keep external integrations behind interfaces or adapters.
- Avoid circular dependencies between modules.
- Do not access the database directly from UI-facing route code.
- Use migrations for every schema change.
- Keep secrets outside source control.
- Add tests for every new business-critical behavior.
- Prefer explicit dependency injection over global mutable state.

---

## 17. Docker-Based Local Development

Example services:

```yaml
services:
  api:
    build:
      context: ./backend
    ports:
      - "8000:8000"
    env_file:
      - ./backend/.env
    depends_on:
      - postgres
      - redis

  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: chatbot
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7
    ports:
      - "6379:6379"

volumes:
  postgres_data:
```

Recommended local startup sequence:

```bash
docker compose up -d postgres redis
cd backend
alembic upgrade head
uvicorn app.main:app --reload
```

The SDK demo can run separately with:

```bash
cd sdk
npm install
npm run dev
```

---

## 18. Deployment Plan

### Backend deployment

Deploy the FastAPI application as a Docker container using a managed platform or cloud service.

Production requirements:

- Managed PostgreSQL
- Managed Redis
- HTTPS
- Environment-based secrets
- Database backups
- Health checks
- Structured logs
- Error monitoring
- Request metrics

### SDK deployment

Build and publish the SDK to npm:

```bash
npm run build
npm publish --access public
```

### Optional Python package

A Python package on PyPI is useful only if customers need server-side access to the chatbot platform. It is not required for the FastAPI service itself.

If provided, a Python client package should be separate from the backend application:

```text
your-chatbot-client/
├── pyproject.toml
├── src/
│   └── chatbot_client/
│       ├── client.py
│       ├── models.py
│       └── exceptions.py
└── tests/
```

---

## 19. Observability and Operations

At minimum, implement:

- Structured JSON logging
- Request IDs or correlation IDs
- Health endpoint
- Database connectivity checks
- Redis connectivity checks
- AI provider latency logging
- Error monitoring
- Request duration metrics
- Rate-limit metrics
- Token and usage tracking where supported

Do not log:

- API keys
- Passwords
- JWT secrets
- Full sensitive user messages unless explicitly required and protected
- Authorization headers

---

## 20. Implementation Roadmap

### Phase 1: Foundation

- Create repository structure.
- Configure `pyproject.toml`.
- Configure FastAPI and application settings.
- Add Docker Compose for PostgreSQL and Redis.
- Add CI for formatting, type checking, and tests.

### Phase 2: Database and authentication

- Create SQLAlchemy models.
- Configure async sessions.
- Add Alembic migrations.
- Implement API keys or short-lived session tokens.
- Add user, bot, and conversation ownership checks.

### Phase 3: Core chat flow

- Implement conversation creation.
- Implement message persistence.
- Implement LLM provider adapter.
- Implement synchronous chat endpoint.
- Add rate limits and message validation.

### Phase 4: TypeScript SDK

- Implement API transport.
- Implement conversation state.
- Implement public `Chatbot` client.
- Add events and error handling.
- Add a minimal demo application.

### Phase 5: Widget

- Build the Web Component or React widget.
- Add loading, error, and empty states.
- Add theme customization.
- Add accessibility support.
- Add mobile behavior.

### Phase 6: Streaming and production hardening

- Add Server-Sent Events.
- Add reconnect and cancellation behavior.
- Add integration and browser tests.
- Add observability.
- Run a security review.
- Deploy the backend and publish the SDK.

---

## 21. MVP Definition of Done

The first production-capable release is complete when:

- The FastAPI server starts through Docker or Uvicorn.
- PostgreSQL migrations run successfully.
- Redis is used for rate limiting or temporary state.
- A developer can create an authenticated chatbot session.
- A conversation can be created and persisted.
- User and assistant messages are stored correctly.
- The backend can call the selected AI provider.
- The TypeScript SDK can send and receive messages.
- The SDK can mount a basic chat interface.
- Private AI credentials never reach the browser.
- API errors have stable response formats.
- Tests cover the core chat workflow.
- The project has a working README and local setup instructions.
- The application can be deployed using Docker.

---

## 22. Future Expansion

Only expand the architecture after the core request path is stable:

```text
SDK request
    ↓
FastAPI endpoint
    ↓
Authentication and validation
    ↓
Conversation service
    ↓
LLM adapter
    ↓
Database persistence
    ↓
SDK response
```

Potential later features:

- Streaming responses
- Tool and function calling
- RAG and document search
- File uploads
- Human handoff
- Webhooks
- Analytics
- Billing and usage limits
- Multiple AI providers
- Background workers
- Tenant-level configuration
- Dashboard and administration

These features should be added as isolated modules rather than allowing the initial chat service to become a large, tightly coupled file.

---

## Final Recommendation

Build the first version as a modular monolith:

```text
TypeScript SDK
      │
      ▼
FastAPI backend
      │
  ┌───┼────┐
  ▼   ▼    ▼
Postgres Redis LLM provider
```

Keep the API layer, business services, database models, schemas, and external integrations separate. Use PostgreSQL as the durable source of truth, Redis for temporary or high-speed operations, and a TypeScript SDK as the product developers install.

This structure is small enough to implement quickly, but organized well enough to support streaming, authentication, multiple bots, analytics, and additional AI capabilities later without a full rewrite.
