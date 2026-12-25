# `@chatbot-platform/sdk`

Embeddable TypeScript client and optional Shadow DOM chat widget for the self-hosted Chatbot Platform backend.

> **Source package:** `sdk/package.json` is marked `"private": true` for source/local consumption from this repository (not published to npm).

## Local Build & Consumption

Requires **Node.js 24+** and **npm**.

```sh
cd sdk
npm ci
npm run build
```

This builds ESM (`dist/index.js`), CommonJS (`dist/index.cjs`), and TypeScript declaration outputs (`dist/index.d.ts`, `dist/index.d.cts`). Reference the built package locally from a host app with `"@chatbot-platform/sdk": "file:../sdk"` (see [demo/package.json](../demo/package.json)).

## Quick Start (Widget)

Obtain a short-lived `session_token` from your trusted host backend (`POST /api/v1/auth/session_token` using the server-side `INSTALLATION_API_KEY`). Never pass provider keys or `INSTALLATION_API_KEY` to browser code.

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

## Headless Usage (`ApiClient`)

`ApiClient` works in browsers or Node.js without a DOM:

```ts
import { ApiClient } from "@chatbot-platform/sdk";

const client = new ApiClient({
  endpoint: "http://127.0.0.1:8000",
  bot_id: botId,
  token: sessionToken,
});

const { conversation_id } = await client.createConversation();
const reply = await client.sendMessage(conversation_id, "Hello!");
console.log(reply.assistant_message.content);
```

## Configuration

### `ChatbotOptions`

| Option | Type | Required | Description |
|---|---|---|---|
| `endpoint` | `string` | Yes | Backend API origin (with or without trailing `/api/v1`). |
| `bot_id` | `string` | Yes | Target bot UUID owned by the operator. |
| `token` | `string` | Yes | Short-lived SDK session JWT minted by your backend. |
| `conversation_id` | `string` | No | Saved conversation ID for authenticated resumption (rejected for anonymous sessions). |
| `token_provider` | `SessionTokenProvider` | No | Async callback `({ bot_id, conversation_id? }) => Promise<string>` used to obtain a fresh scoped token for authenticated sessions. |
| `request_timeout_ms` | `number` | No | Positive timeout in ms for each HTTP request and each host token acquisition (default `30000`). |
| `initially_open` | `boolean` | No | Open the widget panel immediately on initial mount (default `false`). |
| `welcome_message` | `string` | No | Optional greeting shown before the first message. |
| `placeholder` | `string` | No | Optional textarea placeholder text. |
| `theme` | `ChatbotTheme` | No | Optional visual customization applied as `:host` CSS custom properties. |

### `ChatbotTheme`

| Property | Type | CSS Custom Property | Default |
|---|---|---|---|
| `primary_color` | `string` | `--chatbot-primary-color` | `#2563eb` |
| `background_color` | `string` | `--chatbot-background-color` | `#ffffff` |
| `text_color` | `string` | `--chatbot-text-color` | `#111827` |
| `border_radius` | `string` | `--chatbot-border-radius` | `16px` |
| `width` | `string` | `--chatbot-width` | `360px` |
| `height` | `string` | `--chatbot-height` | `560px` |
| `position` | `"bottom_right" \| "bottom_left"` | `data-chatbot-position` host attribute | Inline placement |

Ensure custom palettes preserve at least 4.5:1 contrast for regular text and 3:1 for control boundaries and focus indicators.

## Public API Reference

### Exports (`@chatbot-platform/sdk`)

- Classes: `Chatbot`, `ApiClient`
- Types: `ChatbotOptions`, `ChatbotTheme`, `Message`, `ConversationResponse`, `SendMessageResponse`, `SessionTokenProvider`, `SessionTokenProviderContext`, `ChatbotError`, `ChatbotErrorCode`, `ChatbotErrorDetail`, `ChatbotEventMap`

### `Chatbot`

- **Properties:**
  - `conversation_id: string | undefined` — Active conversation ID (if created or restored).
  - `messages: Message[]` — Copy of the current in-memory transcript.
- **Methods:**
  - `mount(target: string | HTMLElement): void` — Registers `<chatbot-widget>` and mounts it into `target`.
  - `open(): void` / `close(): void` / `toggle(): void` — Controls widget panel visibility (closing preserves the conversation).
  - `on<K>(event: K, handler: (payload: ChatbotEventMap[K]) => void): () => void` — Subscribes to an event and returns an unsubscribe function.
  - `initialize(): Promise<void>` — Restores or creates the conversation and loads the latest message page.
  - `send_message(content: string, request_id?: string): Promise<SendMessageResponse>` — Validates and sends a message; pass the same UUID `request_id` to retry a logical message safely.
  - `clear_conversation(): Promise<void>` — Starts a new conversation and clears local messages (obtaining an unbound host token for authenticated sessions).
  - `end_session(): Promise<void>` — Clears local visit state and sends `DELETE /api/v1/auth/session` (anonymous chats are deleted server-side; authenticated history is preserved).
  - `destroy(): void` — Unmounts the widget, removes listeners, cancels in-flight requests, and clears local state.

### `ApiClient`

- **Properties:**
  - `sessionExpiresAt: number | null` — Decoded `exp` hint in epoch milliseconds (never used for authorization).
- **Methods:**
  - `createConversation(): Promise<ConversationResponse>` — `POST /api/v1/conversations`.
  - `sendMessage(conversationId: string, content: string, requestId?: string): Promise<SendMessageResponse>` — `POST /api/v1/conversations/{id}/messages` (auto-generates a UUIDv4 `request_id` if omitted).
  - `getMessages(conversationId: string, page?: { limit?: number; before?: string }): Promise<Message[]>` — `GET /api/v1/conversations/{id}/messages` (pass the first message ID as `before` to page backward).
  - `endSession(): Promise<void>` — `DELETE /api/v1/auth/session` without requesting a replacement token.
  - `renewAuthenticatedSession(conversationId?: string): Promise<void>` — Obtains and scope-checks a fresh host token via `token_provider`.

### Events (`ChatbotEventMap`)

| Event | Payload | Description |
|---|---|---|
| `open` | `void` | Widget panel opened. |
| `close` | `void` | Widget panel closed. |
| `message` | `Message` | New user or assistant message added to the store. |
| `conversation_created` | `{ conversation_id: string }` | A new conversation was created. |
| `error` | `ChatbotError` | Operation or validation error occurred. |

### Error Codes (`ChatbotErrorCode`)

`NETWORK_ERROR`, `INVALID_MESSAGE`, `INVALID_REQUEST`, `UNAUTHORIZED`, `TOKEN_EXPIRED`, `SESSION_INACTIVE`, `FORBIDDEN`, `CONVERSATION_NOT_FOUND`, `MESSAGE_IN_PROGRESS`, `IDEMPOTENCY_CONFLICT`, `RATE_LIMITED`, `AI_PROVIDER_ERROR`, `SERVER_ERROR`.

## Verification

```sh
cd sdk
npm run typecheck
npm test
npm run build
npm run test:package

# Install Chromium once or set PLAYWRIGHT_CHANNEL=chrome
npm run test:widget
```
