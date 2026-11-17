# Chatbot SDK: Revised Project Review and Next Steps

Revision of the earlier review of the Chatbot SDK master plan (status as of Phase 2.10, before Phase 2.11). This version folds in the comments and the verdict table added to the first report, so each recommendation now carries its security caveats and sequencing.

## Overall take

This is a well-run project. The contracts-first approach, the one-entry-per-task `STATUS.md`, the "never expose provider keys to the browser" principle, and the anonymous-session design (server-generated IDs, Redis revocation, delete on End chat) are better than what most SDK side projects have. As engineering and portfolio work, it's strong.

As a product, a generic "embed a chat widget backed by an LLM" is a crowded space (Intercom Fin, Crisp, Tidio, Chatbase, Botpress, Voiceflow, plus developer libraries like Vercel AI SDK, assistant-ui, and CopilotKit). Winning on the basics is unlikely, so the project needs a clear wedge.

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
- Treat the default bot as a dev/demo bot owned by the system account, and issue its demo token through a seed script rather than the normal user path.
- **Treat the demo credential as public.** Anything shipped to a browser can be extracted, so a demo token must never become a permanent, unrestricted credential embedded in the public SDK or demo site. Make it short-lived or rotated, limited to the demo bot, rate-limited and budget-capped, and assume it will be abused if exposed. This changes how the existing `DEMO_SESSION_TOKEN` setting should be used.
- **Add bot creation to the plan.** The API contract currently has no endpoint for a user to create or configure a bot, so a registered user would have no bot to request tokens for.

## Gaps in the plan

### Authentication model

The plan needs two clearly separated kinds of authentication:

1. **Platform authentication:** a developer logs into the platform to manage their account and bots.
2. **Integration authentication:** the developer's own backend talks to the platform to issue or manage chat sessions for their website.

Today `session_token` requires a platform JWT that expires in one hour, and a host backend can't realistically log in hourly. Integration authentication should use revocable, hashed, per-tenant API keys. Those keys live only on the developer's backend and must never be placed in the browser SDK. The browser receives only a short-lived, restricted session token.

### Abuse and cost control

Cost abuse is the biggest real risk. Rate limiting is per token, but an anonymous visitor can mint new sessions. Add per-bot limits, per-IP limits, and a daily token budget per bot to the MVP rather than v0.3. IP-based limits are imperfect: many legitimate users share an IP, and attackers can rotate IPs. Use IP as one signal, not as the whole abuse-prevention strategy.

### Expiry enforcement versus data deletion

These are two separate responsibilities and the architecture should say so explicitly.

- **Enforcement:** a session becomes unauthorized the moment it expires or is revoked, even if no cleanup has run yet. Every request must check session status.
- **Deletion:** a Redis TTL expiring doesn't delete anything in PostgreSQL. Phase 2.13 needs a periodic sweeper (or last-active timestamps in the database), because Redis keyspace notifications aren't reliable enough to depend on. Deletion can lag without weakening access control, because enforcement doesn't depend on it.

### Origin allowlisting

The allowlist is currently global. Allowed origins should be per bot, so a token for one site can't be used from another. But CORS and origin allowlisting are not authentication. A non-browser client can forge an Origin header. The real security boundary is the server-side session token, its permissions, and its bot and session association. Origin validation is an additional browser-embedding restriction layered on top.

### Context growth

Sending the full history every turn will eventually exceed the model's context window. Plan truncation or summarization in `chat_service`.

### Security by layer

The earlier "widget safety" item is better split into three concerns.

**Frontend**

- Sanitize rendered Markdown and HTML, and prevent XSS.
- Avoid unsafe HTML insertion.
- Validate URLs before rendering links.
- Treat AI-generated output as untrusted input.

**Backend**

- Never expose provider API keys.
- Never trust tenant IDs or bot ownership information supplied by the browser.
- Validate every conversation against its authorized bot and session.
- Avoid leaking internal errors, prompts, credentials, or stack traces.

**Prompt**

- Don't assume a system prompt stays secret just because it lives on the backend. Treat extraction attempts as expected.
- Never put real secrets, credentials, or sensitive business data in system prompts.

Add explicit security tests for cross-tenant access and conversation ID manipulation. Prompt leakage is a concern, but unauthorized data access is considerably more serious, so test priority should follow that order.

### Retention

Retention policy is undefined for authenticated conversations. Fine for now, but decide before launch.

### Streaming

Waiting 5-20 seconds with a spinner feels poor, but streaming should not be rushed ahead of a reliable request-response flow. Preferred order:

1. Complete the normal chat request lifecycle.
2. Verify persistence and error handling.
3. Verify conversation authorization.
4. Implement SSE.
5. Handle client disconnections, cancellation, partial responses, and interrupted streams.

A broken streaming implementation is worse than a working non-streaming one, so SSE comes right after the MVP is proven reliable, not before.

## Verdict on each recommendation

| Recommendation | Verdict |
| --- | --- |
| Separate default demo bot | Agree, with the demo credential treated as public |
| Add bot creation | Strongly agree |
| Tenant API keys | Agree, backend-only, never in the browser |
| Multi-level rate limiting | Strongly agree, IP as one signal only |
| PostgreSQL cleanup mechanism | Strongly agree, kept separate from expiry enforcement |
| Per-bot origin allowlist | Strongly agree, as a secondary control, not authentication |
| Context management | Agree |
| Markdown sanitization | Strongly agree, within the wider frontend, backend and prompt security split |
| Retention policy | Strongly agree |
| Prioritize SSE | Agree, after core reliability |

## Process risk to address now

Almost everything is verified only with mocks. The migrations have never run against PostgreSQL, Redis was never exercised live, and the SDK has never been installed or built. Deferring this was reasonable early on, but the risk compounds with every phase. Before 2.11, do one checkpoint: bring up Docker Compose, apply both migrations, hit the auth endpoints against live services, and install Node to build the SDK once. Surprises there are much cheaper to fix now than after Phase 5.

## Suggested next steps

1. Decide the default-bot rule above, including how the demo credential is restricted, and update `DECISIONS.md`.
2. Run the live-infrastructure checkpoint.
3. Add bot CRUD, tenant API keys, and the platform-versus-integration authentication split to the plan, since they affect 2.11's design.
4. Add multi-level rate limits and per-bot budgets to the MVP scope.
5. Then proceed with 2.11.

Once a wedge is chosen (privacy-first, developer SDK, or agency white-label), the roadmap can be reordered around it.
