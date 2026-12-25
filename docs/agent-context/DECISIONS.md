# Material Decisions

## Product and deployment

- For the MVP, each backend installation has one operator. The operator
  configures and owns its bot or bots; visitors to that operator's host
  applications are chat users, not platform bot owners.
- Separate self-hosted installations are isolated. The MVP does not support
  multiple independent bot owners or tenants sharing one backend. Multi-owner
  hosting remains a possible future model.
- A trusted host backend uses an installation-scoped credential to obtain SDK
  tokens for bots owned by that installation's operator. This credential must
  remain server-side and never reach the browser SDK. `INSTALLATION_API_KEY`
  is the current key; `INSTALLATION_API_KEY_PREVIOUS` temporarily accepts the
  prior key during rotation. Both are deployment secrets and must be at least
  32 characters.
- Public self-registration for additional owners is outside the MVP. On first
  startup, `OPERATOR_EMAIL` and `OPERATOR_BOOTSTRAP_PASSWORD` provision the
  single operator. The password is only needed for that first provisioning
  and can then be removed from the deployment environment. Operator login is
  limited to the configured email; other existing user records are inactive.

- The project is self-hosted: users clone or install the repository and operate
  their own backend.
- **Public GitHub release instead of deployment/publishing (decided 2026-12-25):**
  The repository will be shared publicly on GitHub for source/self-hosted use
  rather than deployed to cloud infrastructure or published to npm. Phase 8
  cloud deployment (`AUDIT-023` production rollout), `npm publish`, and CD
  deploy/publish workflows are removed from active scope. Local Dockerfiles and
  Compose profiles, PR/push CI (plus optional backend coverage), `sdk/README.md`,
  and an optional `v0.1.0` Git tag remain in scope. `sdk/package.json` stays
  `"private": true`. `AUDIT-042` (real AI-provider smoke check) is not required
  to open-source the code, provided documentation states clearly that tests and
  local acceptance used deterministic doubles or `DEMO_REPLIES=true`.
- The MVP has no standalone customer dashboard or administration frontend.
- Host applications may use the browser SDK and its optional widget.

## Knowledge base

- The MVP includes an operator-provided knowledge base for each configured bot.
  Chat responses should use relevant content retrieved from that bot's own
  knowledge base; retrieval must never cross bot boundaries.
- **Operator management path (decided 2026-11-29):** Provide both a protected
  operator HTTP API (`/api/v1/bots/{bot_id}/knowledge/...`, authenticated via
  the operator platform JWT via `get_operator_user` and verified against
  `OPERATOR_EMAIL` and `Bot.owner_id`) and a thin local CLI (`python -m app.kb`)
  sharing the same backend service. SDK session tokens and installation keys are
  rejected on knowledge-management routes.
- **Storage & indexing (decided 2026-11-29):** Store `knowledge_documents`
  (including normalized `raw_content` and `content_sha256`) and
  `knowledge_chunks` (denormalized `bot_id` + `Vector(1024)` embedding) in
  PostgreSQL 16 using `pgvector` (`pgvector/pgvector:pg16` in
  `docker-compose.yml` + `pgvector` package) with a cosine HNSW index and
  filtered-scan safety (`hnsw.iterative_scan` / explicit `bot_id` scoping).
- **Embeddings & settings (decided 2026-11-29):** Add an `EmbeddingProvider`
  abstraction supporting both paid hosted APIs—`openai`
  (`text-embedding-3-small`) and `gemini` (`gemini-embedding-001`) via the
  installed SDKs—and open-source `Qwen/Qwen3-Embedding-0.6B` via either
  `qwen3_local` (in-process `sentence-transformers` under an optional
  `[local-embeddings]` extra) or `openai_compatible` (self-hosted Ollama/vLLM/TEI
  using `EMBEDDING_BASE_URL` and the `openai` SDK). Standardize all providers on
  `EMBEDDING_DIMENSIONS=1024` (native to `Qwen3-Embedding-0.6B`; MRL-supported
  by OpenAI `dimensions` and Gemini `output_dimensionality`) and apply Qwen3
  query-instruction framing for `task_type="query"`. Paid providers reuse
  `OPENAI_API_KEY` or `GEMINI_API_KEY`; `EMBEDDING_API_KEY` is optional for
  self-hosted endpoints. Bots with zero indexed documents skip query
  embeddings; bots with indexed documents fail closed with `502 AI_PROVIDER_ERROR`
  if query embedding fails.
- **Supported formats & limits (decided 2026-11-29):** Support `.txt`, `.md`,
  `.pdf` (text extraction via pure-Python `pypdf`; reject scanned/image-only
  PDFs with no extractable text), and `.json` (validated Q&A / document /
  section schemas). Default guardrails: 5 MiB per document, 500k extracted
  characters, 200 PDF pages, 200 documents per bot, and 10,000 chunks per bot.
- **Chunking, retrieval & no-match behavior (decided 2026-11-29):** Use
  structure-aware chunking (~1,200 chars, max 1,800, 200 overlap) preserving
  heading breadcrumbs, PDF page numbers and FAQ pairs that fit the limit.
  Oversized FAQ pairs are split without overlap. Retrieve up
  to `top_k=5` chunks with cosine similarity `>= 0.30` capped at `6,000`
  context characters, framed with source headers as untrusted reference data. On
  no-match, call the LLM with empty KB context and a strict grounding prompt
  that keeps conversational replies natural while forbidding fabricated facts.
- **Update, delete & reindex semantics (decided 2026-11-29):** Compute all
  embeddings before opening DB write transactions so failed ingestion leaves no
  partial records and failed updates preserve prior indexed chunks. Matching
  filename, `content_sha256`, metadata and model allow a no-op. Deletion
  cascades chunks (`204`). Reindex reads stored `raw_content` per document in
  independent transactions. Bot writes serialize under a short row lock.
  Reindex skips documents changed or removed since its snapshot.

## AI providers and credentials

- Supported provider adapters: OpenAI, Gemini, Claude, and OpenRouter.
- Provider-specific logic belongs behind backend adapters and a normalized
  internal contract.
- The backend will implement API-call integrations for all four providers.
  A self-hosting user selects one by importing and using that provider's
  backend integration where LLM API calls are made; provider selection will not
  use a runtime `AI_PROVIDER` setting.
- Store keys under the provider's conventional environment variable name:
  `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or
  `OPENROUTER_API_KEY`. A deployer sets the key for the provider integration
  they import.
- Store model names under provider-specific settings: `OPENAI_MODEL`,
  `GEMINI_MODEL`, `ANTHROPIC_MODEL`, or `OPENROUTER_MODEL`. A deployer configures
  the key and model for the imported provider integration.
- A deployer supplies provider credentials through backend environment variables
  or deployment secrets.
- Provider credentials must never appear in the browser SDK, source control,
  logs, or API error responses.
- Provider key names and optional settings fields are defined in Phase 2.1.

## Validation and dependencies

- Use Pydantic validation at backend API boundaries where it applies.
- Email schemas should use Pydantic `EmailStr` when authentication schemas are
  finalized; this requires the `email-validator` dependency.
- Keep dependency version ranges rather than exact pins, with upper bounds to
  avoid unplanned major-version upgrades.
- Add provider SDKs and optional test helpers only in the phase that implements
  their supported behavior.

## Anonymous external sessions

- This policy applies to external visitors without an account. It does not
  change conversation-history behavior for registered platform users or
  authenticated host-application users.
- A trusted host backend obtains an anonymous visitor's SDK token using the
  installation-scoped credential. That credential must never be exposed to
  the browser SDK.
- The chatbot backend creates a cryptographically secure opaque session ID,
  stores an active bot-scoped record in Redis with a TTL no longer than the SDK
  token lifetime, and includes the session ID and bot ID in the signed SDK
  token.
- While an anonymous chat is active, the SDK may renew its short-lived token
  before expiry for the same active session. Renewal must not revive a revoked
  or expired session, and must not put long-lived credentials in the browser.
- Anonymous conversation authorization is scoped to the conversation ID, bot
  ID, and active session ID. The browser must not supply the identity used for
  that check.
- An explicit End chat request revokes the current anonymous session and clears
  local SDK state and immediately deletes the anonymous conversation and its
  associated session data. Expiry is the fallback when a leave request cannot
  be sent; abandoned anonymous chats should be deleted when their inactivity
  timeout expires. Revocation prevents future access while cleanup is pending.
- Anonymous users cannot resume a chat after ending it. Returning later starts
  a new session and conversation. This policy does not change conversation
  history behavior for registered platform users or authenticated
  host-application users.
- `Conversation.external_session_id` stores anonymous session binding, and
  `external_user_id` stores a trusted host identity. Both fields are present
  in the current schema.

## Authenticated conversation resumption

- A registered platform user or a user authenticated by the host application
  may resume a saved conversation after returning, subject to the configured
  conversation-retention policy.
- The backend must verify the user's identity and authorization for the
  conversation, then issue a fresh short-lived SDK access token scoped to that
  existing conversation/session. Expired access tokens are not reused.
- During an active chat, the SDK obtains a renewed short-lived access token
  through a trusted host-backend token provider before expiry. Platform JWTs
  and long-lived renewal credentials remain backend-only.
- Ending an authenticated user's active visit may revoke its current access
  session, but must not delete the saved conversation. Deletion follows the
  authenticated conversation-retention policy, whose duration remains to be
  defined.

## SDK token recovery

- The backend returns `TOKEN_EXPIRED` only for an expired signed SDK token and
  `SESSION_INACTIVE` when its Redis session is no longer active (revoked or
  expired). Missing or invalid credentials continue to return `UNAUTHORIZED`.
  All three use a generic public message; provider and token details stay
  private.
- The SDK renews an active token before expiry. If the backend reports
  `TOKEN_EXPIRED` for an authenticated session, the SDK obtains one replacement
  through the trusted host token provider and retries the request once. It
  never automatically renews an inactive session, an anonymous session after
  expiry, or an explicit End chat request.
- A missing or nonnumeric `exp` is invalid for normal SDK use. The SDK requests
  a replacement only when the decoded token identifies an authenticated
  session and a trusted host token provider is configured; otherwise it fails
  before sending the token. The host backend remains responsible for verifying
  the user and conversation scope, and the chatbot backend validates every
  replacement token on use.

## Default bot startup

- In the MVP, the default bot is the operator's configured bot, not a
  system-owned demo fixture. Visitors of the operator's host applications may
  use it through backend-issued SDK session tokens.
- Startup bootstraps the configured operator, adopts the legacy internal owner
  record when present, and assigns the configured default bot and other bots
  to that operator. Operator email, first-startup password, bot name, model,
  and system prompt come from backend deployment settings.
- The default bot uses the neutral model alias `default`. The imported provider
  integration resolves that alias using its provider-specific model setting;
  startup does not select an AI provider.
- Startup remains idempotent so repeated or concurrent startup attempts do not
  create duplicate operator or default-bot records.
- `DEFAULT_BOT_NAME`, `DEFAULT_BOT_MODEL`, and `DEFAULT_BOT_SYSTEM_PROMPT` are
  deployment settings for the installation's default bot.

## Process

- `MASTER_IMPLEMENTATION_PLAN.md` is the implementation authority.
- Implementation proceeds one approved phase or sub-phase at a time.
- **Verification cadence (decided 2026-12-05):** Run focused automated tests
  with mocked external providers/services during each sub-phase. Run one
  consolidated Docker/live-database acceptance flow for a phase only after all
  of its implementation sub-phases are complete, when its deliverable requires
  a running system. Do not repeat the full live-stack run after every sub-phase;
  routine tests do not make live AI-provider calls. Deployment and publishing
  still require separate authorization. Previously recorded sub-phase live
  checks remain valid evidence and are not being repeated retroactively.
- Known documentation issues are intentionally tracked and will be resolved
  after the master-plan implementation unless reprioritized by the user.

## Pre-Phase 6.3 hardening boundaries (decided 2026-12-14)

- **Login & session limits:** Untrusted `X-Forwarded-For` headers are ignored
  unless reverse-proxy middleware explicitly rewrites the client address; requests
  with `request.client is None` share an `"unknown"` IP login bucket. Existing
  pre-upgrade anonymous Redis session keys (`"active"`) remain usable until
  their original TTL expires, while renewal rejects them; new anonymous sessions
  cap renewals against an immutable deadline (`ANONYMOUS_MAX_LIFETIME_SECONDS`).
- **Bounded multipart knowledge uploads:** Operator authentication runs before
  body parsing. Total upload bytes stay bounded by `kb_max_document_bytes` plus a
  64 KiB multipart margin; oversized non-file `metadata` parts (`> 64 KiB`) fail
  with normalized `400 INVALID_REQUEST` via Starlette's multipart parser.
- **SDK widget lifecycle & paged history:** Same-document DOM moves preserve the
  active `<chatbot-widget>`, draft, `requestId`, pending submission, and send
  `failure`; a permanently detached widget unsubscribes client listeners while
  retaining its last rendered DOM transcript until `client = undefined` or
  `destroy()`. Cross-document `mount()` creates a fresh element in the target
  document preserving open state and store messages without copying unsubmitted
  textarea drafts across `Document` realms. The widget loads the newest 100
  messages by default while `ApiClient.getMessages(id, { limit, before })`
  exposes cursor pagination for older history.

## Local demo and sample replies (2026-12-15)

- The optional Compose profiles run the API and the demo on loopback. The
  API applies migrations on startup. The demo runs a Vite server in both
  development and preview so `POST /demo/session` stays on the page's origin.
- The demo server checks the host and origin together. It requests anonymous
  sessions for `DEMO_BOT_ID` using a server-side installation key. The browser
  cannot choose a user or supply a different bot to the exchange.
- `DEMO_REPLIES` defaults to `false`. When enabled, it changes reply generation
  for every chat with the configured bot, including clients outside the demo.
  Authorization, limits, idempotency and message persistence still apply. The
  [live suite](../guides/phase-1-to-4-live-tests.md) disables sample replies
  to exercise the provider path with test doubles.

## Pre-Phase 7 audit hardening invariants (2026-12-20)

- **Embedding vector-space compatibility (`AUDIT-008`):** Migration
  `20261220_05` adds nullable `knowledge_documents.embedding_fingerprint`
  (SHA-256 of provider, model, dimensions, query framing, and normalization).
  Retrieval verifies compatibility before provider initialization/embedding and
  again before returning results, failing closed with
  `EmbeddingModelMismatchError` (`502 AI_PROVIDER_ERROR`). Legacy `NULL` rows
  fall back to `embedding_model` matching until reindexed. Dual-version
  blue/green index swaps remain optional follow-up scope.
- **Provider timeouts, retries & local Qwen3 caching (`AUDIT-012`, `029`, `034`):**
  All LLM adapters enforce `LLM_REQUEST_TIMEOUT_SECONDS = 90.0` with zero SDK
  auto-retries (`max_retries=0` / `HttpRetryOptions(attempts=1)`). Remote
  embedding clients enforce `EMBEDDING_REQUEST_TIMEOUT_SECONDS = 30.0` with
  zero auto-retries, `120.0s` ingestion batch deadlines, and `asyncio.to_thread`
  parsing/chunking. Local `qwen3_local` encoders are cached per process and
  `(model, dimensions)` with serialized off-loop initialization, per-loop
  `Semaphore(1)` inference bounding, failure recovery, config-change eviction,
  and FastAPI shutdown cleanup (`close_shared_embedding_providers`). Each API
  worker owns its own cached model instance.
- **Health probes & cleanup transactions (`AUDIT-021`, `028`):**
  `GET /api/v1/live` is a process-only liveness probe. `GET /api/v1/health` is
  the readiness probe bounded at `HEALTH_CHECK_TIMEOUT_SECONDS = 5.0` using
  `asyncio.wait` plus per-loop single-flight probe tracking so stalled driver
  teardown (e.g. `psycopg` cancel timeouts) does not block `503` or pile up
  connections. Anonymous session cleanup scopes DB queries/deletes inside
  explicit `async with session.begin():` blocks separate from Redis calls.
- **Chat idempotency quota ordering (`AUDIT-031`):** When `request_id` is
  supplied, `ChatService.send_message()` inspects `ChatRequest` in a read-only
  transaction ahead of `enforce_session_request_limits()`. Completed replays,
  `409 MESSAGE_IN_PROGRESS`, and `409 IDEMPOTENCY_CONFLICT` do not consume AI
  request quotas; new sends and failed/expired-lease retries still consume
  allowance before reserving a lease.
