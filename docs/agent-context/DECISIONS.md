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

## Process

- `MASTER_IMPLEMENTATION_PLAN.md` is the implementation authority.
- Implementation proceeds one approved phase or sub-phase at a time.
- Known documentation issues are intentionally tracked and will be resolved
  after the master-plan implementation unless reprioritized by the user.
