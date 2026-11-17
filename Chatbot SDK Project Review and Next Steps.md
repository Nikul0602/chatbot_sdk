# Chatbot SDK: Project Review and Next Steps

Review of the Chatbot SDK master plan and current status (as of Phase 2.10), with suggestions before Phase 2.11.

## Overall take

This is a well-run project. The contracts-first approach, the one-entry-per-task `STATUS.md`, the "never expose provider keys to the browser" principle, and the anonymous-session design (server-generated IDs, Redis revocation, delete on End chat) are better than what most SDK side projects have. As engineering and portfolio work, it's strong.

As a product, a generic "embed a chat widget backed by an LLM" is a crowded space (Intercom Fin, Crisp, Tidio, Chatbase, Botpress, Voiceflow, plus developer libraries like Vercel AI SDK, assistant-ui, and CopilotKit). Winning on the basics is unlikely.

## Where it could be useful in the real world

The plan already contains the seeds of a real wedge. Pick one and let it shape priorities:

1. **Privacy-first and self-hosted.** Anonymous chats that are deleted when the visit ends, with no vendor holding transcripts, is a real selling point for clinics, legal, education, and companies under GDPR or India's DPDP Act. Most SaaS tools do the opposite and retain everything.
2. **Secure embedding for developers.** The host-backend-issues-short-lived-token pattern is the right way to do this, and many tutorials get it wrong. A small, well-documented, auditable SDK has value for teams that don't want a full platform.
3. **Bring-your-own-model and white-label.** The provider adapter already supports this. Agencies could deploy it for clients on their own keys.

The honest gap is that a chatbot with only a system prompt isn't very useful to a business. What businesses pay for is answers grounded in their own content (RAG), actions (function calling), and human handoff. All three are in v0.4. Bringing a minimal knowledge-base feature forward would turn this from a demo into a tool.

## Open question before Phase 2.11: the default bot

Don't share the default bot across all users. Bots should stay owned by a tenant, because ownership is what makes per-bot rate limits, cost caps, system prompts, and allowed origins possible. A shared bot breaks all of that and lets one tenant burn another's LLM budget.

Suggested resolution:

- Keep the ownership check in `create_session_token`.
- Treat the default bot as a dev/demo bot owned by the system account, and let the demo use `DEMO_SESSION_TOKEN` (already in settings) minted by a seed script, not through the normal user path.
- **Add bot creation to the plan.** The API contract currently has no endpoint for a user to create or configure a bot, so a registered user would have no bot to request tokens for.

## Gaps noticed in the plan

- **No server-to-server credential.** `session_token` requires a platform JWT that expires in one hour. A host backend can't realistically log in hourly. Add revocable, hashed API keys per tenant.
- **Cost abuse is the biggest real risk.** Rate limiting is per token, but an anonymous visitor can mint new sessions. Add per-bot and per-IP limits and a daily token budget per bot to the MVP, not v0.3.
- **Expiry cleanup needs a real mechanism.** A Redis TTL expiring doesn't delete anything in PostgreSQL. Phase 2.13 needs a periodic sweeper (or last-active timestamps in the DB), since Redis keyspace notifications aren't reliable enough to depend on.
- **Origin allowlist is global.** Allowed origins should be per bot, so a token for one site can't be used from another.
- **Context growth.** Sending the full history every turn will eventually exceed the model's context window. Plan truncation or summarization in `chat_service`.
- **Widget safety.** If assistant output is rendered as Markdown, sanitize it (XSS), and treat system prompt leakage as a known risk.
- **Retention policy is undefined** for authenticated conversations. Fine for now, but decide before launch.
- **Streaming.** Waiting 5-20 seconds with a spinner feels poor. The reliable-first sequencing is sound, but SSE should come right after the MVP rather than waiting for v0.2 polish.

## Process risk to address now

Almost everything is verified only with mocks. The migrations have never run against PostgreSQL, Redis was never exercised live, and the SDK has never been installed or built. Deferring this was reasonable early on, but the risk compounds with every phase. Before 2.11, do one checkpoint: bring up Docker Compose, apply both migrations, hit the auth endpoints against live services, and install Node to build the SDK once. Surprises there are much cheaper to fix now than after Phase 5.

## Suggested next steps

1. Decide the default-bot rule as above and update `DECISIONS.md`.
2. Run the live-infrastructure checkpoint.
3. Add bot CRUD and tenant API keys to the plan, since they affect 2.11's design.
4. Then proceed with 2.11.

Once a wedge is chosen (privacy-first, developer SDK, or agency white-label), the roadmap can be reordered around it.
