# Post-MVP Guide (Public GitHub Release)

Per the 2026-12-25 decision, this project will be published publicly on GitHub for self-hosted/source use rather than deployed to cloud infrastructure or published to npm.

## Remaining Phase 8 Items

See [Phase 8 — Public GitHub Release](../../MASTER_IMPLEMENTATION_PLAN.md#phase-8--public-github-release) and [Pre-Phase 7 Audit Gate & Public GitHub Release Scope](../reports/audit/PRE_PHASE_7_AND_8_AUDITS.md).

- **8.2 GitHub release tag (`AUDIT-024`):** Verify final ESM, CJS, and declaration builds (`sdk/package.json` stays `"private": true`), then optionally create a `v0.1.0` Git tag / GitHub Release.
- **8.3 CI:** Keep existing PR/push checks in [.github/workflows/ci.yml](../../.github/workflows/ci.yml) and optionally add backend coverage reporting (`pytest --cov=app`).
- **8.4 Documentation (`AUDIT-024`):** [sdk/README.md](../../sdk/README.md) is complete (local installation/consumption, 5-line quick-start, and full API reference for `ChatbotOptions`, `ChatbotTheme`, methods, and events).

## Optional Verification Checks (Not Blockers for Publishing Source)

- **`AUDIT-042` — Real AI-provider smoke test:** Routine automated and live acceptance tests use deterministic doubles or `DEMO_REPLIES=true`. Run one bounded smoke check against real provider credentials before serving real traffic ([IMPLEMENTATION_AUDIT_2026-12-08.md](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-042--real-ai-provider-connectivity-and-generated-answer-quality-untested)).
- **`AUDIT-012` — Real `[local-embeddings]` Qwen3 model check:** Needed only if enabling the optional in-process embedding extra ([IMPLEMENTATION_AUDIT_2026-12-08.md](../reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#audit-012--local-qwen-models-initialize-repeatedly-during-requests)).
- **Manual screen-reader speech check (`P5.6-SDK-WIDGET-ACCESSIBILITY-001`):** Remaining spoken Narrator checks for successful replies, End chat confirmation, and quiet replies while collapsed ([STATUS_HISTORY_2026-12.md](../archive/STATUS_HISTORY_2026-12.md#p56-sdk-widget-accessibility-001--improve-widget-accessibility)).

## Removed from Scope (2026-12-25)

- Cloud deployment (managed PostgreSQL/Redis, secrets manager, HTTPS rollout, monitoring — `AUDIT-023`). Local [backend/Dockerfile](../../backend/Dockerfile), [demo/Dockerfile](../../demo/Dockerfile), and [docker-compose.yml](../../docker-compose.yml) remain for local Docker execution.
- Public npm publishing (`npm publish --access public`).
- Tag-triggered CD deploy/publish workflows.

## Post-v0.1 Roadmap (Future Ideas)

- **v0.2:** Streaming SSE responses (`AUDIT-022`), custom launcher, expanded theme options.
- **v0.3:** Webhooks, usage limits, analytics events, multi-bot config.
- **v0.4:** End-user file uploads, function calling, human handoff.
- **v1.0:** Stable public API, framework adapters, production docs, SLA support.