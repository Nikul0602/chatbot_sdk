# Deployment Model: Single-Operator vs Multi-Owner

Status: **Open decision.** The earlier "Default Bot: Final Decision" report assumed a multi-owner installation without establishing it. It stays a draft until the model below is chosen.

## Why this needs deciding

The master plan doesn't settle it. The `bots.owner_id` column and the platform-JWT ownership check hint at multi-owner, but "self-hosted" and the "Definition of Done" read equally well for a single operator.

## The two models

| | A. Single-operator installation | B. Multi-owner installation |
|---|---|---|
| Who uses it | One operator runs the backend and configures their bot(s); only their site's visitors chat | Several independent owners register, create bots and embed them |
| Default bot | Not a fixture. It is the operator's real bot, owned by a bootstrap operator account | A system-owned demo fixture |
| Ownership check | Reduces to "the token's bot belongs to this installation" | Needed per owner, as built in Phase 2.9 |
| Bot management | Config or one admin endpoint | Full bot CRUD for each owner |
| Server credential | One key in the backend's environment | Per-owner, revocable, hashed API keys |
| Registration | Closed, or admin-only | Open |
| Limits and budgets | One installation-wide budget, plus per-session limits | Per bot and per owner, so owners can't drain each other |
| Model hosting | One model (a Colab-hosted model fits easily) | Needs a reliable host once others depend on it |

## Notes

- Both models still need rate limits and a spending cap, because anonymous visitors cost money either way.
- The "demo token is public" concern applies only to model B. In A, a public token would still be restricted, but there is no separate demo fixture.
- The existing schema already allows several bots, so choosing A now does not close off B later.
- A is much less work: it skips bot CRUD, tenant API keys and per-owner isolation, and it matches the privacy-first, self-hosted angle. B is the larger project with a harder security model.

## The deciding question

**Will anyone other than the project owner run or pay for a bot on the same backend?**

- If no: model A.
- If yes: model B.

## Next step

Once the model is chosen, rewrite the default-bot report around it and mark the other model as out of scope or future work.
