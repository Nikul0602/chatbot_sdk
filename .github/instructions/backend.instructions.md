---
applyTo: "backend/**/*.py,backend/pyproject.toml,requirements.txt"
description: "Backend-specific rules for the Python/FastAPI service and its dependency configuration."
---

# Backend rules

Read `AGENTS.md`, `docs/agent-context/PROJECT.md`, `DECISIONS.md`, and
`WORKFLOW.md` before changing backend code or Python dependencies.

- Keep HTTP routes thin and place business logic in services.
- Validate external input with Pydantic schemas.
- Keep provider integrations behind backend adapters; never expose provider keys
  or raw provider errors to browser clients.
- Treat PostgreSQL as durable state and Redis as temporary/rate-limit state.
- Follow the shared focused-test and mock rule in `AGENTS.md` and
  `docs/agent-context/WORKFLOW.md` after each approved implementation sub-phase.
- Update the existing task or phase entry in `docs/agent-context/STATUS.md` after
  meaningful implementation progress; include remaining work and verification.
