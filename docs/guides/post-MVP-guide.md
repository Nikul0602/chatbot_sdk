### What Remains in the Project

#### 1. Pre-Phase 8 Verification Gates ([PRE_PHASE_7_AND_8_AUDITS.md](file:///d:/YT/SDK/docs/reports/audit/PRE_PHASE_7_AND_8_AUDITS.md#L40-L59))
All code/security/runner audits (`Audit Phases 1–4`, `AUDIT-018`, `AUDIT-032`, `AUDIT-041`) are closed, leaving:

- **`AUDIT-042` — Real AI-provider smoke test (Open / Blocked on credentials):**
  - Routine automated and live checks use provider test doubles or `DEMO_REPLIES=true` (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `EMBEDDING_API_KEY`, and `EMBEDDING_PROVIDER` are unset in local `.env`, and `backend/.env` does not exist).
  - Needs one authorized, bounded smoke run on disposable data against real configured LLM/embedding endpoint(s) covering ingestion, vector retrieval, grounded answer quality, no-match behavior, and clean `aclose()` ([IMPLEMENTATION_AUDIT_2026-12-08.md](file:///d:/YT/SDK/docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#L164-L194)).
- **`AUDIT-012` — Optional `[local-embeddings]` Qwen3 live check (Pending only if that optional extra is used):**
  - Stubbed Linux container + live PostgreSQL caching/concurrency/shutdown tests passed; downloading and loading the real `Qwen/Qwen3-Embedding-0.6B` model with `[local-embeddings]` installed remains unchecked ([IMPLEMENTATION_AUDIT_2026-12-08.md](file:///d:/YT/SDK/docs/reports/audit/IMPLEMENTATION_AUDIT_2026-12-08.md#L835)).
- **Manual screen-reader speech check (`P5.6-SDK-WIDGET-ACCESSIBILITY-001`):**
  - Automated Chrome accessibility checks and Narrator send-progress/error announcements passed; confirming spoken loading, successful assistant replies, End chat confirmation, and silence while collapsed remains open in [STATUS.md](file:///d:/YT/SDK/docs/agent-context/STATUS.md#L4737-L4744).

#### 2. Phase 8 — Deployment & Publishing ([MASTER_IMPLEMENTATION_PLAN.md](file:///d:/YT/SDK/MASTER_IMPLEMENTATION_PLAN.md#L1053-L1089))
- **8.1 Backend Deployment (`AUDIT-023`):** Local [backend/Dockerfile](file:///d:/YT/SDK/backend/Dockerfile) and Compose `api` exist, while cloud rollout remains open:
  - Deploy to cloud with managed PostgreSQL (`pgvector`) and managed Redis (TLS + network isolation).
  - Configure all secrets/env vars via a secrets manager (never baked into images).
  - Run `alembic upgrade head` in the deployment pipeline.
  - Verify `/api/v1/health` (readiness) and `/api/v1/live` in the deployed environment and enable structured log/error monitoring.
- **8.2 SDK Publishing (`AUDIT-024`):**
  - [sdk/package.json](file:///d:/YT/SDK/sdk/package.json#L4) still sets `"private": true`; prepare package metadata for public release, verify final ESM/CJS/declaration outputs, publish via `npm publish --access public`, and tag `v0.1.0` in Git.
- **8.3 CI/CD:**
  - [.github/workflows/ci.yml](file:///d:/YT/SDK/.github/workflows/ci.yml) already runs backend Ruff/mypy/pytest and SDK/demo typecheck/tests/widget/build/exports, but still needs:
    - Backend coverage reporting on PR CI.
    - A CD workflow on tag push (build Docker image, deploy backend, publish SDK to npm).
- **8.4 Documentation:**
  - Add the public release quick-start to root `README.md`.
  - Create `sdk/README.md` (currently absent) covering installation, the 5-line quick-start, and full API reference for `ChatbotOptions`, `ChatbotTheme`, methods, and events.

#### 3. Final MVP Sign-Off & Post-v0.1 Roadmap ([MASTER_IMPLEMENTATION_PLAN.md](file:///d:/YT/SDK/MASTER_IMPLEMENTATION_PLAN.md#L1092-L1133))
- **MVP Definition of Done:** Complete the remaining release-gate checkboxes (`npm install` from registry, demo working against the deployed backend, and final release sign-off of desktop/mobile, keyboard accessibility, credential isolation, and full test pass).
- **Post-MVP Roadmap (out of v0.1 scope):**
  - **v0.2:** Streaming SSE responses (`AUDIT-022`), custom launcher, expanded theme options.
  - **v0.3:** Webhooks, usage limits, analytics events, multi-bot config.
  - **v0.4:** End-user file uploads, function calling, human handoff.
  - **v1.0:** Stable public API, framework adapters, production docs, SLA support. (Plus optional future enhancements noted in audits: blue/green embedding-index swaps in `AUDIT-008` and pinning the `pgvector/pgvector:pg16` digest in `AUDIT-041`.)