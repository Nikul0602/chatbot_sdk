# Implementation Plan: Small, Minimalist Chatbot SDK

> Historical planning input. Use the [master plan](../../MASTER_IMPLEMENTATION_PLAN.md)
> for current scope, the [README](../../README.md) for setup and the
> [status record](../agent-context/STATUS.md) for implementation evidence.

## 1. Overview

This project will provide an embeddable chatbot that developers can add to websites and applications with a small amount of JavaScript.

The first release will focus on one clear use case:

> Send and receive text messages through a customizable chat widget backed by a secure server-side AI integration.

The SDK will be framework-independent and usable with plain HTML, React, Vue, Angular, Svelte, or any JavaScript application.

---

## 2. MVP Goals

### Must have

- Initialize the chatbot with a small configuration object
- Mount the chatbot into a page
- Open, close, and toggle the chat window
- Send and receive text messages
- Create and maintain a conversation ID
- Persist the conversation during a browser session
- Display loading and error states
- Support basic colors and layout customization
- Communicate with a backend over HTTPS
- Keep private AI credentials on the backend
- Publish the SDK as an npm package

### Not included in the MVP

The following features should be postponed until the basic SDK is stable:

- File uploads
- Voice input and output
- Retrieval-augmented generation
- Tool and function calling
- Human handoff
- Analytics dashboard
- Multiple AI providers
- Admin dashboard
- Complex user account management
- Webhooks

---

## 3. High-Level Architecture

```text
+---------------------------+
| Developer's Website/App   |
| HTML / React / Vue / etc. |
+-------------+-------------+
              |
              | @company/chatbot-sdk
              v
+---------------------------+
| Browser Chatbot SDK       |
|                           |
| - Chatbot client          |
| - Chat widget             |
| - Conversation state      |
| - API transport           |
| - Event system            |
+-------------+-------------+
              |
              | HTTPS
              v
+---------------------------+
| Chatbot Backend API       |
|                           |
| - Authentication          |
| - Validation              |
| - Conversation service    |
| - AI provider service     |
| - Rate limiting           |
+-------------+-------------+
              |
       +------+------+------+
       |             |      |
       v             v      v
+-------------+  +---------+  +-------------+
| PostgreSQL  |  | Redis   |  | AI Provider |
+-------------+  +---------+  +-------------+
```

The browser SDK must never contain a private AI provider API key. The backend owns all secret credentials and communicates with the AI provider.

---

## 4. Recommended Technology Stack

### SDK

- TypeScript
- Framework-independent Web Components
- Shadow DOM for style isolation
- `tsup` or Vite for bundling
- Vitest for unit tests
- Playwright for browser tests

### Backend

- Python
- FastAPI
- Pydantic for validation
- PostgreSQL
- SQLAlchemy
- Alembic for migrations
- Redis for rate limiting only
- AI provider SDK

### Distribution

- npm package
- Semantic versioning
- GitHub repository
- CI pipeline for tests and builds

### Why Web Components?

Web Components avoid requiring the host application to use React or another specific framework. The SDK can expose a small, stable API while keeping its internal UI implementation private.

---

## 5. Repository Structure

```text
chatbot_platform/
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── .env.example
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── database/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   └── startup_service.py
│   │   └── integrations/
│   ├── migrations/
│   └── tests/
│
├── sdk/
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsup.config.ts
│   ├── README.md
│   └── src/
│       ├── client.ts
│       ├── transport.ts
│       ├── conversation_store.ts
│       ├── event_emitter.ts
│       ├── types.ts
│       ├── index.ts
│       └── ui/
│           ├── chat_widget.ts
│           ├── message_list.ts
│           ├── message_input.ts
│           └── styles.ts
│
├── demo/
│   ├── package.json
│   ├── index.html
│   └── src/
│       ├── main.ts
│       └── styles.css
│
├── docker-compose.yml
├── README.md
├── .gitignore
├── .env.example
└── .github/
    └── workflows/
        └── ci.yml
```

The `demo/` application is only a small development, testing, and documentation
harness for the SDK. It is not a customer-facing frontend, dashboard, or
required application that SDK users must install. Developers use the SDK inside
their own existing websites or applications.

For local testing, the demo reads a development-only SDK session token from
its environment configuration. The token must not be committed to source
control or used in production.

The local `docker-compose.yml` should provide PostgreSQL for durable data and
Redis for MVP rate limiting. Redis should not be used as the source of truth
for users, bots, conversations, or messages.

```yaml
services:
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

---

## 6. Public SDK API

The initial public API should remain small and stable.

### Installation

```bash
npm install @your-company/chatbot-sdk
```

### Initialization

```ts
import { Chatbot } from "@your-company/chatbot-sdk";

const bot = new Chatbot({
  endpoint: "https://api.example.com",
  bot_id: "bot_123",
  token: "short-lived-session-token",
  welcome_message: "Hi! How can I help?",
  theme: {
    primary_color: "#2563eb"
  }
});

bot.mount("#chatbot");
```

### Configuration

```ts
export interface ChatbotOptions {
  endpoint: string;
  bot_id: string;
  token: string;
  conversation_id?: string;
  external_user_id?: string;
  initially_open?: boolean;
  welcome_message?: string;
  placeholder?: string;
  theme?: ChatbotTheme;
}

export interface ChatbotTheme {
  primary_color?: string;
  background_color?: string;
  text_color?: string;
  border_radius?: string;
  width?: string;
  height?: string;
  position?: "bottom_right" | "bottom_left";
}
```

### Methods

```ts
bot.mount(target: string | HTMLElement): void;
bot.open(): void;
bot.close(): void;
bot.toggle(): void;
bot.send_message(content: string): Promise<void>;
bot.clear_conversation(): Promise<void>;
bot.destroy(): void;
```

### Events

```ts
bot.on("open", () => {});
bot.on("close", () => {});
bot.on("message", (message) => {});
bot.on("conversation_created", ({ conversation_id }) => {});
bot.on("error", (error) => {});
```

Each `on` call should return an unsubscribe function:

```ts
const unsubscribe = bot.on("message", handler);
unsubscribe();
```

### Message model

```ts
export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
}
```

---

## 7. Backend API Contract

The backend should expose a small REST API.

### Authentication endpoints

The MVP includes minimal platform-user authentication:

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/session_token
```

`register` creates a platform user, and `login` returns a platform JWT.
Authenticated host applications use that platform identity to request a
short-lived SDK session token for a specific `bot_id`. The browser SDK uses
the session token for conversation and message requests. Platform passwords
must never be sent to or stored by the browser SDK.

Register request:

```json
{
  "email": "owner@example.com",
  "password": "secure-password"
}
```

Login request:

```json
{
  "email": "owner@example.com",
  "password": "secure-password"
}
```

Login response:

```json
{
  "access_token": "platform-jwt",
  "token_type": "bearer",
  "expires_in": 3600
}
```

Session-token request:

```http
POST /api/v1/auth/session_token
Authorization: Bearer PLATFORM_JWT
Content-Type: application/json
```

```json
{
  "bot_id": "bot_123"
}
```

Session-token response:

```json
{
  "session_token": "short-lived-sdk-token",
  "token_type": "bearer",
  "expires_in": 900,
  "bot_id": "bot_123"
}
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
  "conversation_id": "conv_123",
  "created_at": "2026-09-29T10:00:00.000Z"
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
  "content": "Hello"
}
```

Response:

```json
{
  "user_message": {
    "id": "msg_1",
    "role": "user",
    "content": "Hello",
    "created_at": "2026-09-29T10:00:01.000Z"
  },
  "assistant_message": {
    "id": "msg_2",
    "role": "assistant",
    "content": "Hi! How can I help you?",
    "created_at": "2026-09-29T10:00:02.000Z"
  }
}
```

### Get conversation history

```http
GET /api/v1/conversations/conv_123/messages
Authorization: Bearer SESSION_TOKEN
```

Response:

```json
{
  "conversation_id": "conv_123",
  "messages": []
}
```

### Health check

```http
GET /api/v1/health
```

---

## 8. Conversation Flow

### On initialization

1. The host application creates a `Chatbot` instance.
2. The SDK mounts the widget.
3. The SDK checks for an existing conversation ID.
4. If no ID exists, the SDK creates a conversation through the backend.
5. The SDK stores only the conversation ID in `sessionStorage`.
6. The SDK loads existing messages if a conversation already exists.

### On message submission

1. Validate that the message is not empty.
2. Add the user message to the UI immediately.
3. Disable the input and show a loading state.
4. Send the message to the backend.
5. The backend loads the conversation history.
6. The backend sends the message and history to the AI provider.
7. The backend stores the user and assistant messages.
8. The backend returns the assistant response.
9. The SDK displays the response.
10. Re-enable the input.

---

## 9. Data Model

### Conversations table

```text
conversations
-------------
id                 primary key
bot_id             identifier of the configured chatbot
user_id            nullable platform user foreign key
external_user_id  nullable
created_at        timestamp
updated_at        timestamp
metadata          jsonb
```

### Users table

```text
users
-----
id                 primary key
email              unique
password_hash      text
is_active          boolean
created_at         timestamp
updated_at         timestamp
```

The MVP uses users for platform authentication and bot ownership. It does not
include password reset, email verification, teams, roles, OAuth, billing, or
other advanced account-management features.

### Bots table

```text
bots
----
id                 primary key
owner_id           nullable users foreign key
name               text
system_prompt      text
configuration      jsonb
created_at         timestamp
updated_at         timestamp
```

The MVP uses one default bot. During application startup, the backend checks
whether a bot exists and creates the default bot only when none exists. This
initialization must be idempotent and safe to run more than once. The SDK
sends its `bot_id`, but bot instructions, model settings, and other behavior
configuration remain on the backend. Bot creation APIs and dashboard-based
bot management are deferred until multi-bot support is needed.

`main.py` is the application entry point. It starts the FastAPI application
and invokes the startup service after the database is available. The startup
service owns the default-bot check so that application wiring remains separate
from initialization logic.

### Messages table

```text
messages
--------
id                 primary key
conversation_id   foreign key
role               user | assistant | system
content            text
created_at        timestamp
```

Create an index on `messages.conversation_id`.

The backend must verify that the authenticated client is allowed to access the requested conversation.

---

## 10. Authentication and Security

### Credential model

Do not place a private AI provider key in browser code.

```text
Platform user or host application
    |
    | password login or server-generated short-lived JWT
    v
Your Backend
    |
    | short-lived SDK session token for browser conversations
    v
Browser SDK
    |
    | private server-side credential
    v
AI Provider
```

### Required protections

- Store private AI credentials in environment variables or a secret manager.
- Use HTTPS in production.
- Validate all request bodies with Pydantic or equivalent schema validation.
- Limit message length and request body size.
- Apply rate limiting per token, user, IP, or origin.
- Use Redis for rate-limit counters and short-lived rate-limit state only.
- Validate conversation ownership on every request.
- Configure allowed origins explicitly.
- Expire short-lived session tokens.
- Hash platform-user passwords with a password-hashing algorithm designed for passwords.
- Sign and validate JWTs securely, including issuer, audience, expiry, and subject claims.
- Do not return stack traces or provider secrets to the browser.
- Sanitize or safely render assistant content.
- Log failures without storing sensitive data unnecessarily.

### Environment variables

```env
PORT=8000
DATABASE_URL=postgresql://...
REDIS_URL=redis://localhost:6379/0
AI_PROVIDER_API_KEY=...
ALLOWED_ORIGINS=http://localhost:5173
SESSION_TOKEN_SECRET=...
DEMO_SESSION_TOKEN=...
```

---

## 11. UI Requirements

The initial widget should contain only:

- Header with chatbot title and close button
- Scrollable message list
- User and assistant message bubbles
- Loading indicator
- Text input
- Send button
- Error message with retry option
- Optional launcher button

### Accessibility

- Use semantic buttons and labels.
- Support keyboard navigation.
- Use visible focus indicators.
- Use an ARIA live region for new assistant messages.
- Announce loading and error states to screen readers.
- Maintain sufficient color contrast.
- Support `Enter` to send and `Shift + Enter` for a new line.

### Theming

Expose CSS custom properties inside the widget:

```css
:host {
  --chatbot-primary-color: #2563eb;
  --chatbot-background-color: #ffffff;
  --chatbot-text-color: #111827;
  --chatbot-border-radius: 16px;
  --chatbot-width: 360px;
  --chatbot-height: 560px;
}
```

Use Shadow DOM so host application styles do not unexpectedly break the widget.

---

## 12. Error Handling

Use a consistent error format.

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Too many messages. Please try again later."
  }
}
```

Suggested error codes:

```ts
export type ChatbotErrorCode =
  | "NETWORK_ERROR"
  | "UNAUTHORIZED"
  | "RATE_LIMITED"
  | "INVALID_MESSAGE"
  | "CONVERSATION_NOT_FOUND"
  | "SERVER_ERROR"
  | "AI_PROVIDER_ERROR";
```

The backend should map errors to stable HTTP statuses:

```text
400  INVALID_MESSAGE
401  UNAUTHORIZED
403  FORBIDDEN
404  CONVERSATION_NOT_FOUND
429  RATE_LIMITED
502  AI_PROVIDER_ERROR
500  SERVER_ERROR
```

The SDK should use both the HTTP status and the structured error `code` when
normalizing API failures.

The SDK should:

- Show a human-readable error message.
- Preserve the failed user message when possible.
- Provide a retry action.
- Emit an `error` event.
- Avoid exposing internal implementation details.

---

## 13. Implementation Phases

### Phase 1: Project setup and contracts

Tasks:

- Create the repository and package structure.
- Configure TypeScript.
- Configure the backend `pyproject.toml`.
- Configure independent `package.json` files for the SDK and demo.
- Configure Docker Compose for PostgreSQL and Redis.
- Define SDK types.
- Define backend request and response schemas.
- Create a basic demo application.
- Add linting, formatting, and build scripts.

Deliverable: The project builds successfully and the SDK/API contracts are documented.

### Phase 2: Backend foundation

Tasks:

- Create the Python/FastAPI server.
- Add `GET /api/v1/health`.
- Implement platform-user registration.
- Hash platform-user passwords securely.
- Implement platform-user login.
- Issue and validate platform JWTs.
- Implement bot-specific session-token creation.
- Add authentication and bot-ownership checks.
- Check for an existing bot during startup and create the default bot when none exists.
- Add request validation.
- Add conversation creation.
- Add message submission.
- Add conversation history.
- Connect the selected AI provider.
- Add PostgreSQL persistence.

Deliverable: A local backend can create conversations, call the AI provider, and save messages.

### Phase 3: SDK transport and state

Tasks:

- Implement `ApiClient`.
- Implement authorization headers.
- Implement request timeouts.
- Implement API error normalization.
- Implement `ConversationStore`.
- Persist and restore the conversation ID.
- Load message history.
- Add message state updates.

Deliverable: The SDK can communicate with the backend without a UI.

### Phase 4: Chat widget

Tasks:

- Create the Web Component root.
- Build the header and message list.
- Build the input and send button.
- Add loading and error states.
- Add responsive styles.
- Add theme variables.
- Add keyboard and accessibility support.

Deliverable: A user can interact with the chatbot in the demo application.

### Phase 5: Public API

Tasks:

- Implement `mount`, `open`, `close`, and `toggle`.
- Implement `send_message`.
- Implement `clear_conversation`.
- Implement `destroy`.
- Implement event subscriptions.
- Export public types from `index.ts`.

Deliverable: Developers can use the SDK through a small, documented API.

### Phase 6: Testing and hardening

Tasks:

- Add unit tests for the client and state store.
- Add API integration tests.
- Add Playwright browser tests.
- Test unauthorized requests.
- Test network failures.
- Test rate limiting.
- Test mobile layout.
- Test keyboard navigation.
- Test conversation persistence.

Deliverable: The MVP passes automated tests and works in the demo application.

### Phase 7: Package and deployment

Tasks:

- Build the SDK bundle and declaration files.
- Publish the package to npm.
- Deploy the backend.
- Configure the production database.
- Configure environment secrets.
- Add CI/CD.
- Write installation and integration documentation.

Deliverable: An external developer can install and use the SDK against a deployed backend.

---

## 14. Testing Strategy

### Unit tests

Cover:

- Message validation
- Conversation persistence
- API request construction
- Error normalization
- Event subscription and removal
- Theme configuration

### Integration tests

Cover:

- Conversation creation
- Message submission
- Message history retrieval
- Authentication failures
- Invalid requests
- AI provider failures
- Rate limits

### Browser tests

Cover:

- Widget mounting
- Opening and closing
- Sending a message
- Displaying an assistant response
- Loading state
- Retry behavior
- Refresh and conversation restoration
- Mobile behavior
- Keyboard navigation

---

## 15. Definition of Done

The MVP is complete when:

- A developer can install the SDK with npm.
- A platform user can register and authenticate with the backend.
- An authenticated host application can obtain a short-lived SDK session token.
- The widget mounts with a few lines of code.
- A user can send and receive text messages.
- Conversations receive unique IDs.
- Conversation history is persisted on the backend.
- The SDK handles loading, errors, and retries.
- The widget is usable on desktop and mobile.
- The UI is keyboard accessible.
- Private AI credentials never reach the browser.
- The SDK exposes TypeScript declarations.
- Unit, integration, and browser tests pass.
- The README contains a working quick-start example.
- The demo works against the deployed backend.

---

## 16. Future Versions

### Version 0.2

- Streaming assistant responses using Server-Sent Events
- Custom launcher button
- Conversation reset
- More theme options
- Improved retry handling

### Version 0.3

- User authentication integrations
- Webhooks and lifecycle events
- Usage limits
- Analytics events
- Multiple chatbot configurations

### Version 0.4

- File uploads
- Tool and function calling
- RAG and document search
- Human handoff
- Admin dashboard

### Version 1.0

- Stable public API
- Production documentation
- Semantic versioning guarantees
- Framework-specific adapters where useful
- Monitoring and support policies

---

## 17. Initial Success Criteria

The implementation should optimize for simplicity rather than maximum feature coverage.

The first successful release is not the one with the most capabilities. It is the one where an external developer can do this reliably:

```ts
import { Chatbot } from "@your-company/chatbot-sdk";

const bot = new Chatbot({
  endpoint: "https://api.example.com",
  bot_id: "bot_123",
  token: "session-token"
});

bot.mount("#chatbot");
```

From there, the user should be able to open the widget, send a message, receive an AI response, and continue the conversation securely.

Streaming, tools, files, analytics, and advanced integrations should be added only after this core flow is reliable, tested, and documented.
