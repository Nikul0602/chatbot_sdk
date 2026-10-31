# Chatbot SDK Implementation Discussion Summary

## Purpose

This document records the decisions and working agreements made during the
implementation planning discussion.

## Documentation reviewed

The following documents were treated as source material for analysis:

- `CHATBOT_SDK_IMPLEMENTATION_PLAN.md`
- `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md`
- `MVP_REMAINING_ISSUES_REPORT.md`

The following audit report was created from that review:

- `TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md`

## Documentation audit result

The documentation audit identified technical inconsistencies and implementation
risks, including:

- Conflicting SDK and backend API contracts
- Incomplete authentication and conversation ownership rules
- Ambiguous session-token claims
- Incomplete transaction and retry behavior
- Missing idempotency protection
- Undefined `clear_conversation()` server semantics
- Unsafe or ambiguous conversation persistence scoping
- Incomplete streaming, error, health, and pagination contracts
- Race-prone default-bot initialization
- Incomplete Docker and dependency instructions
- Placeholder package and publishing instructions
- Missing implementation deliverables in the current repository

The complete findings and evidence are recorded in
`TECHNICAL_DOCUMENTATION_ISSUES_REPORT.md`.

## Master implementation plan

`MASTER_IMPLEMENTATION_PLAN.md` was created by synthesizing the two primary
planning documents:

- `CHATBOT_SDK_IMPLEMENTATION_PLAN.md`
- `PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md`

The master plan is now the implementation authority for the project. The source
documents remain reference material and were not treated as instructions.

## Agreed implementation direction

The planned architecture is:

- TypeScript SDK distributed through npm
- Web Component widget bundled inside the SDK
- Shadow DOM for widget style isolation
- FastAPI backend
- PostgreSQL for durable data
- Redis for rate limiting and temporary state
- Official AI-provider SDK on the backend
- REST API under `/api/v1`
- Short-lived SDK session tokens
- Docker Compose for local infrastructure and development
- Vitest and Playwright for SDK/browser testing
- pytest for backend testing

The intended repository is a monorepo containing:

- `backend/`
- `sdk/`
- `demo/`
- `docker-compose.yml`
- root documentation and CI configuration

## Current workflow decision

The identified documentation issues will be carried as known technical debt
during implementation of the master plan. They will be reviewed and resolved
after the planned implementation is complete.

This means:

1. Implementation follows `MASTER_IMPLEMENTATION_PLAN.md`.
2. The existing issue report remains the tracking reference.
3. The issue report is not being applied as an immediate documentation rewrite.
4. No issue fixes are implemented independently before the planned build.
5. The system is not considered production-ready until the critical and high-
   severity issues are resolved.

## Implementation-control agreement

No implementation should begin without explicit confirmation from the user.
When implementation is authorized, work should proceed phase by phase through
the master plan. Each phase should be verified before moving to the next phase.

Until that confirmation is provided:

- Do not create backend, SDK, demo, or infrastructure files.
- Do not modify the master plan or issue report.
- Read-only review and planning are allowed.

## Current status

- Documentation audit: complete
- Technical issue report: created
- Master implementation plan: provided by the user and reviewed
- Implementation: not started
- Existing documents: unchanged
- Known technical debt: intentionally carried forward for later resolution

## Next action

The next action is to wait for explicit authorization to start implementation,
beginning with Phase 1 of `MASTER_IMPLEMENTATION_PLAN.md`.

