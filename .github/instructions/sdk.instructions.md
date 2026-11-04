---
applyTo: "sdk/**/*.ts,sdk/**/*.tsx,sdk/package.json,sdk/tsconfig.json,sdk/tsup.config.ts,demo/**/*"
description: "SDK and demo rules for the browser-facing TypeScript packages."
---

# SDK rules

Read `AGENTS.md`, `docs/agent-context/PROJECT.md`, `DECISIONS.md`, and
`WORKFLOW.md` before changing SDK or demo files.

- Preserve the SDK as a framework-independent browser package.
- Keep private AI-provider credentials and server-side authorization decisions
  out of SDK options, bundles, logs, and browser requests.
- Keep public TypeScript contracts explicit and backward-compatible unless an
  approved phase changes the contract.
- Use the backend's normalized API contracts rather than provider-specific
  response shapes.
- Follow the shared focused-test and mock rule in `AGENTS.md` and
  `docs/agent-context/WORKFLOW.md` after each approved implementation sub-phase.
- Update the existing task or phase entry in `docs/agent-context/STATUS.md` after
  meaningful implementation progress; include remaining work and verification.
