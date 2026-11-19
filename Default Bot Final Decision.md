# Default Bot: Final Decision

Decision record for how the default bot is owned and used in the Chatbot SDK platform. Recorded before Phase 2.11.

## Decision

The default bot is a **system-owned test and demo fixture only**. It is not shared with users, and it is not part of the normal product path.

## Background

- Every bot row requires an owner (`owner_id`, a non-null foreign key to a user).
- Phase 2.7 creates one default bot at startup so the full flow (SDK, backend, AI, database) can be tested before any real bot exists. It is owned by a disabled internal system account.
- Phase 2.9 `create_session_token` checks that the caller owns the requested bot. A regular user is not the system account, so they cannot request a token for the default bot.

## Rules

1. **Ownership stays strict.** A user can request a session token only for a bot they own. The check in `create_session_token` is not relaxed.
2. **The default bot belongs to the internal system account.** It exists for development and demos. No regular user is expected to use it.
3. **Real users create their own bots.** Add bot management (create, list, update, delete, scoped to the logged-in owner) to the plan. This is the actual product path.
4. **The demo uses a restricted token.** A seed script mints the demo token for the default bot, outside the normal user path. Treat that token as public once it ships in a demo site: short-lived, limited to the demo bot, rate-limited and budget-capped. It must not be committed to the repository.
5. **The default bot is optional in production.** A production deployment may disable it or skip creating it.

## Alternatives rejected

- **Share the default bot with all users.** All tenants would share one system prompt, one rate limit and one AI budget, with no isolation. One user could drain the budget for everyone.
- **Give every user a copy of the default bot.** This is equivalent to letting users create their own bots, so building bot management is the cleaner solution.

## Required plan changes before Phase 2.11

1. Record this rule in `DECISIONS.md`.
2. Add a sub-phase for bot management endpoints (create, list, update, delete).
3. Add a sub-phase for tenant API keys: revocable, hashed credentials that a developer's backend uses to request session tokens. They stay on the developer's server and never reach the browser.
4. Document that the demo token is public and restricted, and keep it out of committed code.
5. Continue with Phase 2.11, with the ownership check applying to real, user-created bots.
