# Material Decisions

## Product and deployment

- The project is self-hosted: users clone or install the repository and operate
  their own backend.
- The MVP has no standalone customer dashboard or administration frontend.
- Host applications may use the browser SDK and its optional widget.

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
- A trusted host backend obtains an anonymous visitor's SDK token through the
  platform-authenticated session-token route. A platform JWT or other backend
  credential must never be exposed to the browser SDK.
- The chatbot backend creates a cryptographically secure opaque session ID,
  stores an active bot-scoped record in Redis with a TTL no longer than the SDK
  token lifetime, and includes the session ID and bot ID in the signed SDK
  token.
- Anonymous conversation authorization is scoped to the conversation ID, bot
  ID, and active session ID. The browser must not supply the identity used for
  that check.
- An explicit End chat request revokes the current anonymous session and clears
  local SDK state. Expiry is the fallback when a leave request cannot be sent.
  Revocation prevents future access; it does not define data-retention or
  deletion behavior.
- A future schema migration will add `Conversation.external_session_id` for
  anonymous session binding. The existing `external_user_id` remains reserved
  for trusted host identities.

## Default bot startup

- The default bot is owned by a dedicated inactive internal user because
  `bots.owner_id` is required. Startup uses stable internal IDs and a reserved
  `.invalid` email address; it stores only a hash of a randomly generated
  password, which is never returned or logged.
- The default bot uses the neutral model alias `default`. The imported provider
  integration resolves that alias using its provider-specific model setting;
  startup does not select an AI provider.
- Stable IDs and PostgreSQL `ON CONFLICT DO NOTHING` keep repeated or concurrent
  startup attempts from creating duplicate system owners or default bots.

## Process

- `MASTER_IMPLEMENTATION_PLAN.md` is the implementation authority.
- Implementation proceeds one approved phase or sub-phase at a time.
- Known documentation issues are intentionally tracked and will be resolved
  after the master-plan implementation unless reprioritized by the user.
