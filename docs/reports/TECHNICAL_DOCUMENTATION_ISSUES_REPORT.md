# Technical Documentation Issues Report

## Audit scope

Reviewed every tracked project file relevant to the implementation documentation:

- `../planning/CHATBOT_SDK_IMPLEMENTATION_PLAN.md`
- `../planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md`
- `MVP_REMAINING_ISSUES_REPORT.md`
- `.gitignore`

At the time of this review only the planning documents were available.
The original findings below describe those proposals. The repository now
includes the backend, SDK, local demo, Compose profiles, migrations and CI.
For current findings and their disposition, see the [audit cross-reference](audit/IMPLEMENTATION_AUDIT_2026-12-08.md#findings-at-a-glance)
and [verification record](../agent-context/STATUS.md).

Severity:

- **Critical** — can cause a security failure, data corruption, or an unusable implementation.
- **High** — conflicting or incomplete contract that will cause integration failure or unreliable behavior.
- **Medium** — important implementation ambiguity, operational risk, or non-reproducible setup.

## Findings

### 1. Critical — The public API contract is inconsistent between documents

Evidence:

- The implementation plan uses `bot_id`, `initially_open`, `welcome_message`, and `send_message` in `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:234-285`.
- The Python guide uses `botId` in its TypeScript example at `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:662-672`.
- Conversation creation returns `conversation_id` in `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:408-415`, but `id` in `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:499-507`.
- Message submission expects `{ "content": "..." }` in `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:417-431`, but `{ "message": "..." }` in `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:509-523`.
- The REST contract uses `/conversations/{id}/messages` in `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:417-455`, while the FastAPI example exposes `/chat` and a different request/response model at `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:565-605`.
- Installation examples use both `@your-company/chatbot-sdk` and `your-chatbot-sdk` at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:227-234` and `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:654-669`.

These differences are wire-level and source-level breaking changes, not merely
style differences. An SDK generated from one document will not reliably work
with a backend generated from the other.

**Correction:** Select one canonical contract and generate or copy every SDK
type, route example, backend schema, and quick start from it. Prefer consistent
camelCase for the JavaScript API and an explicit mapping to the backend wire
format, or use snake_case everywhere and document that choice. Add an automated
OpenAPI/TypeScript contract check.

### 2. Critical — Authentication and conversation ownership are not fully defined

The documents say that a session token is scoped to a bot, but the request also
accepts a caller-supplied `bot_id` and `external_user_id`:

- `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:331-335`
- `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:373-387`
- `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:398-405`

The schema also permits `conversations.user_id` and `bots.owner_id` to be null at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:504-516` and `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:535-547`.
No token claims, subject-to-user mapping, bot authorization rule, or rule for
the ownerless default bot is defined. A backend implemented literally could
accept a valid token for one bot while processing a different `bot_id`, or could
allow a token holder to address another customer's conversation by ID.

**Correction:** Define the session-token claims and authorization algorithm:
token subject, bot ID, tenant/user ID, expiry, issuer, audience, allowed scopes,
and whether `external_user_id` is trusted or only metadata. Every conversation
lookup must constrain by the authenticated tenant/user and token bot scope.
Define the default bot owner and add database constraints/foreign keys that
enforce the chosen tenancy model.

### 3. Critical — The credential-flow diagram shows the browser SDK talking to the AI provider

In `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:585-599`, the diagram places the
`private server-side credential` edge below `Browser SDK` and points it toward
`AI Provider`. This contradicts the explicit rule at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:583` and the architecture at lines 68-88.

**Correction:** Draw the private credential and AI-provider request as a
backend-to-provider edge. The browser should only send a bearer session token
to the backend and receive the backend's response.

### 4. Critical — The FastAPI chat example has no authentication or authorization dependency

The example route at `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:580-605` only
injects a database session. It does not inject a current principal, validate a
session token, check the token's bot scope, or pass an authenticated actor to
`ChatService`. This conflicts with the ownership requirement at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:575` and the SDK responsibility boundary at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:683-689`.

**Correction:** Add an explicit authentication dependency to the example and
pass an authenticated principal/tenant into the service. The service must load
the conversation with authorization predicates before adding or reading any
message; an unscoped `conversation_id` must never be sufficient.

### 5. Critical — The documented service ignores the bot system prompt

The data model defines `bots.system_prompt` at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:408-421`, and the provider protocol
accepts `system_prompt` at lines 320-328. However, the service calls
`self.llm_service.generate_response(history)` without loading or passing the
bot's system prompt at lines 634-638.

**Correction:** Resolve the authorized bot with the conversation, load its
validated configuration, and pass the system prompt/model/settings explicitly
to the provider adapter. Add a test proving that the configured bot prompt is
included and that a caller cannot override it.

### 6. Critical — Retry behavior can duplicate messages and is treated as optional hardening

The SDK optimistically renders the user message, then offers retry behavior:
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:487-498` and `715-721`. The backend may have
persisted the message and generated a response even when the client timed out.
Retrying can therefore create duplicate user messages and duplicate provider
requests. The existing issue report calls idempotency only optional at
`MVP_REMAINING_ISSUES_REPORT.md:36-39`, but this is required for the documented
retry flow and production correctness.

**Correction:** Require a client-generated idempotency key per logical message,
scope it to the authorized conversation, enforce a unique database constraint,
persist request status/result, and return the original result for safe retries.
Specify behavior for timeout, connection loss, provider success followed by
response loss, and client cancellation.

### 7. Critical — Message transaction behavior is undefined while the example can leave partial records

The service writes the user message, calls the provider, and then writes the
assistant message in three separate operations at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:624-645`. If the provider fails or the
second write fails, the conversation can contain an unanswered user message.
The issue report identifies this at `MVP_REMAINING_ISSUES_REPORT.md:41-44` but
does not classify it as an MVP correctness requirement.

**Correction:** Define a message lifecycle (`pending`, `completed`, `failed`, or
equivalent), transaction boundaries, rollback/compensation behavior, and retry
rules. Do not claim that user and assistant messages are “stored correctly”
until those states and failure cases are specified.

### 8. High — `clear_conversation()` has no backend contract or defined semantics

The SDK exposes `clear_conversation(): Promise<void>` at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:275-285`, but the API contract defines no
delete, archive, reset, or replacement-conversation endpoint. It is unclear
whether the method only removes `sessionStorage`, deletes server data, starts a
new conversation, or is forbidden while requests are active.

**Correction:** Define a route and authorization policy if server data is
deleted, or explicitly document that the method only clears local state and
creates a new conversation on the next send. Specify UI state, in-flight
request, error, and data-retention behavior.

### 9. High — Conversation persistence is not safely scoped

The plan stores only a conversation ID in `sessionStorage` at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:478-485`, but does not define a storage key.
The configuration also accepts a caller-provided `conversation_id` at lines
252-262. Multiple bots, SDK instances, or tenants on the same origin can collide
if they use the same key. `sessionStorage` is also scoped to a browser tab, not
to all tabs in a browser session, so the documented persistence behavior is
ambiguous.

**Correction:** Define a namespaced key containing deployment, bot, tenant/user
context, and an SDK version. State the precedence between an explicit
`conversation_id` and stored state, validate that the server authorizes the
conversation, and document tab/multi-tab behavior.

### 10. High — The streaming contract is incomplete and contradicts MVP timing

The Python guide lists a streaming route at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:473-479` and shows only
`POST` plus `Accept: text/event-stream` at lines 544-551. It does not specify an
authorization header, request body, SSE event names/data schema, completion
event, error event, resume mechanism, cancellation behavior, or persistence
semantics. The implementation plan simultaneously schedules streaming for
version 0.2 at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:902-910`.

**Correction:** Mark streaming as either MVP or post-MVP in both documents. If
it is retained, specify the complete fetch/SSE protocol (including the fact that
browser `EventSource` is GET-only), authentication, event IDs/`Last-Event-ID`,
disconnect/reconnect behavior, cancellation, and when messages become durable.

### 11. High — History has no pagination or model-context policy

The API returns an unbounded `messages` array at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:452-465`, and the documented flow says the
backend loads conversation history and sends it to the provider at lines
487-495. The service example repeats this without a limit at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:634-638`.

Long-running conversations will eventually exceed provider context limits,
increase latency/cost, or make a history request too large.

**Correction:** Define cursor pagination and ordering for history, maximum page
size, retention/archival behavior, token counting, truncation/summarization,
system-prompt priority, and provider-specific context/error handling.

### 12. High — Error contracts drift and omit declared statuses

The TypeScript error union at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:687-698`
does not include `FORBIDDEN`, although the status map declares it at lines
700-709. The Python guide uses a different set (`MESSAGE_TOO_LONG`,
`DATABASE_ERROR`, and `INTERNAL_ERROR`) at lines 780-792. The guide also requires
a correlation ID at lines 794-800, but the JSON error body at lines 769-778 has
no such field.

**Correction:** Publish one versioned error schema containing code, stable
message, request/correlation ID, retryability, and optional structured details.
Keep the SDK union, HTTP mapping, OpenAPI schema, and tests synchronized.

### 13. High — Request limits are described but not part of the API contract

The security section says to limit message length and request body size at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:601-616`, but no values are defined in the
REST contract. The Python example arbitrarily uses 4,000 characters at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:565-568`; metadata is an unrestricted
JSON object at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:400-405` and
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:489-497`.

**Correction:** Define limits for message characters/bytes, metadata size and
depth, request body bytes, history page size, and provider token budget. Map
each limit to a stable error code and test it at both the HTTP and provider
boundaries.

### 14. High — Default-bot initialization is not actually specified as race-safe

The plan requires startup initialization to be idempotent at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:549-559`, but only says to check whether a
bot exists and create it when none exists. Multiple workers can pass the check
simultaneously and insert duplicate default bots. No unique key, upsert, or
database lock is specified.

**Correction:** Add a stable unique key for the default bot, use an atomic
upsert or a transaction with an appropriate lock, and define behavior when
multiple replicas start concurrently. Add a multi-worker startup test.

### 15. High — The configuration example cannot be passed directly to CORS middleware

`allowed_origins` is typed as a single `str` at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:346-364` and supplied as a
comma-unparsed value in the example at lines 372-387. FastAPI/Starlette CORS
configuration expects a collection of origin strings (unless a regex is used).
No parsing or validation is shown, so a comma-separated value can be treated as
one invalid origin or cause incorrect access decisions.

**Correction:** Use `list[str]` with a Pydantic settings parser, or explicitly
parse and normalize a comma-separated environment variable before constructing
`CORSMiddleware`. Reject wildcard origins when bearer credentials are enabled
unless the security model explicitly permits them.

### 16. High — The project structure is contradictory and gives no canonical layout

The implementation plan places UI files under `sdk/src/ui/` and names them
`chat_widget.ts`, `message_list.ts`, and `message_input.ts` at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:150-166`. The Python guide instead creates a
separate `widget/` package with different file names at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:214-233` and says the UI can be Web
Components or React at lines 57-62. It also uses `conversation_store.ts` in one
document and `chat.ts` in the other.

**Correction:** Choose one ownership model (SDK-bundled widget or separately
versioned widget), one framework strategy, and one directory/file naming scheme.
If alternatives are intentional, label them as alternatives and document their
dependency, build, versioning, and public API boundaries.

### 17. Medium — The examples claim a production-ready setup but omit required runtime details

The Compose API service at `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:892-923`
has no `command`, health checks, database migration step, or readiness behavior.
`depends_on` only controls startup ordering and does not guarantee that
PostgreSQL or Redis is accepting connections. The API may start before either
dependency is ready.

The implementation plan's Compose example at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:197-217` contains only PostgreSQL and Redis,
while the issue report still calls the API-service choice unresolved at
`MVP_REMAINING_ISSUES_REPORT.md:46-50`.

**Correction:** State whether Compose runs the API. If it does, provide the
container command, migration job/entrypoint policy, health checks, retry/readiness
behavior, and a working end-to-end command. If it does not, remove the API
service example and document the local-host workflow as the sole supported path.

### 18. Medium — Local container credentials and network exposure are not clearly bounded

The examples publish PostgreSQL and Redis ports and use a fixed PostgreSQL
password at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:199-216` and
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:905-919`. This is acceptable only for
isolated development, but the documents describe the guide as production-ready
and do not clearly state that these values must never be reused outside local
development. Redis authentication is also not configured.

**Correction:** Mark all example credentials as development-only, use environment
substitution, bind ports to localhost where appropriate, and provide a separate
production configuration policy. Add Redis authentication/TLS requirements for
non-local deployments.

### 19. Medium — Dependency and build instructions are not reproducible

The guide installs unpinned packages with `pip install` at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:97-123`, while the plans refer to
`pyproject.toml`, independent `package.json` files, and CI without showing their
versions or lockfile policy. Commands such as `npm test` and `npm run build` at
lines 852-859 do not specify whether they run from the repository root, `sdk`,
or `demo`, even though no root `package.json` is defined in the shown structure.

**Correction:** Make `pyproject.toml` and package manifests authoritative, pin
compatible version ranges, commit the selected lockfiles, define supported
Python/Node versions, and show commands with their working directory or root
workspace scripts.

### 20. Medium — Health and readiness semantics are underspecified

The API contract defines only `GET /api/v1/health` at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:468-472`, while operations require database
and Redis connectivity checks at `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:990-1003`.
There is no response schema, status policy, timeout policy, or distinction
between liveness and readiness. A health endpoint that checks the AI provider or
database on every probe can also create unnecessary dependency load.

**Correction:** Define separate liveness and readiness endpoints or explicitly
define one endpoint's dependency checks, response body, cache-control, timeout,
and HTTP statuses. Use the appropriate endpoint for container orchestration.

### 21. Medium — Public package and release instructions are placeholders, not executable documentation

The examples use placeholder package names at
`CHATBOT_SDK_IMPLEMENTATION_PLAN.md:227-234` and
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:654-669`, then instruct developers to
publish publicly with `npm publish --access public` at
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:962-969`. No real package name,
scope ownership, package metadata, versioning workflow, registry access, or
private/public distribution policy is defined.

**Correction:** Replace placeholders or clearly label them as templates. Define
`name`, `exports`, declaration files, browser/module targets, package access,
version release rules, and the exact build/publish working directory.

### 22. Medium — The documented repository deliverables do not exist

Both plans list implementation artifacts such as backend, SDK, demo, Compose,
CI, and README files. The current repository has only the three Markdown files
and `.gitignore`; there is no `README.md`, `sdk/`, `backend/`, `demo/`,
`docker-compose.yml`, or `.github/workflows/ci.yml`. Consequently, the claimed
definition of done at `CHATBOT_SDK_IMPLEMENTATION_PLAN.md:880-898` and
`PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md:1068-1085` is not currently
verifiable, and the setup instructions cannot be executed from this checkout.

**Correction:** Mark the documents as design proposals until the tree is created,
or implement the referenced files. Add a root README and CI that run the exact
commands documented by the plans.

## Recommended resolution order

1. Freeze one API/authentication contract, including tenant ownership and token claims.
2. Correct the credential flow and add authorization to all route/service examples.
3. Define message idempotency, transaction/lifecycle states, retries, and context limits.
4. Reconcile the two repository structures and choose the SDK/widget packaging model.
5. Complete the OpenAPI/error/streaming/health contracts.
6. Make local setup reproducible with authoritative manifests, Compose behavior, and CI.
7. Replace placeholders and add the missing implementation/README deliverables.

