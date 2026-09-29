# Implementation Plan: Small, Minimalist Chatbot SDK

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
       +------+------+
       |             |
       v             v
+-------------+  +-------------+
| PostgreSQL  |  | AI Provider |
+-------------+  +-------------+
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

- Node.js
- TypeScript
- Fastify or Express
- Zod for validation
- PostgreSQL
- Prisma or Drizzle ORM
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
chatbot-sdk/
├── packages/
│   ├── sdk/
│   │   ├── src/
│   │   │   ├── client/
│   │   │   │   └── Chatbot.ts
│   │   │   ├── conversation/
│   │   │   │   └── ConversationStore.ts
│   │   │   ├── events/
│   │   │   │   └── EventEmitter.ts
│   │   │   ├── transport/
│   │   │   │   └── ApiClient.ts
│   │   │   ├── ui/
│   │   │   │   ├── ChatWidget.ts
│   │   │   │   ├── MessageList.ts
│   │   │   │   ├── MessageInput.ts
│   │   │   │   └── styles.ts
│   │   │   ├── types.ts
│   │   │   └── index.ts
│   │   ├── tests/
│   │   ├── package.json
│   │   └── tsconfig.json
│   │
│   └── shared/
│       └── src/
│           └── schemas.ts
│
├── apps/
│   ├── api/
│   │   ├── src/
│   │   │   ├── server.ts
│   │   │   ├── routes/
│   │   │   │   ├── conversations.ts
│   │   │   │   └── messages.ts
│   │   │   ├── services/
│   │   │   │   ├── aiService.ts
│   │   │   │   └── conversationService.ts
│   │   │   └── middleware/
│   │   │       ├── auth.ts
│   │   │       └── rateLimit.ts
│   │   └── package.json
│   │
│   └── demo/
│       ├── index.html
│       └── src/
│
├── README.md
├── package.json
├── pnpm-workspace.yaml
├── .env.example
└── LICENSE
```

A smaller prototype may use a single repository with `sdk/`, `api/`, and `demo/` folders instead of a full monorepo.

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
  token: "short-lived-session-token",
  welcomeMessage: "Hi! How can I help?",
  theme: {
    primaryColor: "#2563eb"
  }
});

bot.mount("#chatbot");
```

### Configuration

```ts
export interface ChatbotOptions {
  endpoint: string;
  token?: string;
  conversationId?: string;
  userId?: string;
  persistConversation?: boolean;
  initiallyOpen?: boolean;
  welcomeMessage?: string;
  placeholder?: string;
  theme?: ChatbotTheme;
}

export interface ChatbotTheme {
  primaryColor?: string;
  backgroundColor?: string;
  textColor?: string;
  borderRadius?: string;
  width?: string;
  height?: string;
  position?: "bottom-right" | "bottom-left";
}
```

### Methods

```ts
bot.mount(target: string | HTMLElement): void;
bot.open(): void;
bot.close(): void;
bot.toggle(): void;
bot.sendMessage(content: string): Promise<void>;
bot.clearConversation(): Promise<void>;
bot.destroy(): void;
```

### Events

```ts
bot.on("open", () => {});
bot.on("close", () => {});
bot.on("message", (message) => {});
bot.on("conversationCreated", ({ conversationId }) => {});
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
  createdAt: string;
}
```

---

## 7. Backend API Contract

The backend should expose a small REST API.

### Create a conversation

```http
POST /v1/conversations
Authorization: Bearer SESSION_TOKEN
Content-Type: application/json
```

Request:

```json
{
  "userId": "optional-user-id",
  "metadata": {}
}
```

Response:

```json
{
  "conversationId": "conv_123",
  "createdAt": "2026-09-29T10:00:00.000Z"
}
```

### Send a message

```http
POST /v1/conversations/conv_123/messages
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
  "userMessage": {
    "id": "msg_1",
    "role": "user",
    "content": "Hello",
    "createdAt": "2026-09-29T10:00:01.000Z"
  },
  "assistantMessage": {
    "id": "msg_2",
    "role": "assistant",
    "content": "Hi! How can I help you?",
    "createdAt": "2026-09-29T10:00:02.000Z"
  }
}
```

### Get conversation history

```http
GET /v1/conversations/conv_123/messages
Authorization: Bearer SESSION_TOKEN
```

Response:

```json
{
  "conversationId": "conv_123",
  "messages": []
}
```

### Health check

```http
GET /health
```

---

## 8. Conversation Flow

### On initialization

1. The host application creates a `Chatbot` instance.
2. The SDK mounts the widget.
3. The SDK checks for an existing conversation ID.
4. If no ID exists, the SDK creates a conversation through the backend.
5. The SDK stores the ID in `sessionStorage` or `localStorage`.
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
external_user_id  nullable
created_at        timestamp
updated_at        timestamp
metadata          jsonb
```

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
Browser SDK
    |
    | short-lived session token or restricted public client token
    v
Your Backend
    |
    | private server-side credential
    v
AI Provider
```

### Required protections

- Store private AI credentials in environment variables or a secret manager.
- Use HTTPS in production.
- Validate all request bodies with Zod or equivalent schema validation.
- Limit message length and request body size.
- Apply rate limiting per token, user, IP, or origin.
- Validate conversation ownership on every request.
- Configure allowed origins explicitly.
- Expire short-lived session tokens.
- Do not return stack traces or provider secrets to the browser.
- Sanitize or safely render assistant content.
- Log failures without storing sensitive data unnecessarily.

### Environment variables

```env
PORT=4000
DATABASE_URL=postgresql://...
AI_PROVIDER_API_KEY=...
ALLOWED_ORIGINS=http://localhost:5173
SESSION_TOKEN_SECRET=...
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
- Configure the package manager and workspace.
- Define SDK types.
- Define backend request and response schemas.
- Create a basic demo application.
- Add linting, formatting, and build scripts.

Deliverable: The project builds successfully and the SDK/API contracts are documented.

### Phase 2: Backend foundation

Tasks:

- Create the Node.js server.
- Add `GET /health`.
- Add authentication middleware.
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
- Implement `sendMessage`.
- Implement `clearConversation`.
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
  token: "session-token"
});

bot.mount("#chatbot");
```

From there, the user should be able to open the widget, send a message, receive an AI response, and continue the conversation securely.

Streaming, tools, files, analytics, and advanced integrations should be added only after this core flow is reliable, tested, and documented.
