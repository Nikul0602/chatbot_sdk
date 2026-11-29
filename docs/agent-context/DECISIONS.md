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
- The MVP has no standalone customer dashboard or administration frontend.
- Host applications may use the browser SDK and its optional widget.

## Knowledge base

- The MVP includes an operator-provided knowledge base for each configured bot.
  Chat responses should use relevant content retrieved from that bot's own
  knowledge base; retrieval must never cross bot boundaries.
- There is no administration frontend in the MVP. The operator's secure
  knowledge-management path (such as a protected backend API or local CLI) must
  be decided before implementation.
- Supported source formats and limits, embedding provider/model, content and
  index storage, chunking and retrieval behavior, no-match behavior, and
  update/delete/reindex semantics remain open technical decisions. Record them
  before implementing the knowledge-base phase.

## AI providers and credentials

- Planned provider adapters: OpenAI, Gemini, Claude, and OpenRouter.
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
- Provider key names and optional settings fields are defined in Phase 2.1. No
  provider adapter is implemented yet.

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
- Known documentation issues are intentionally tracked and will be resolved
  after the master-plan implementation unless reprioritized by the user.
