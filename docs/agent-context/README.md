# Agent Context Guide

`AGENTS.md` is the canonical entry point for repository-aware coding agents.
This directory holds durable context that should guide decisions without being
copied into prompts or source code.

## Read by task

| Task | Required context |
|---|---|
| Orientation or architecture | `PROJECT.md` |
| Planning, edits, tests, or review | `WORKFLOW.md` and `STATUS.md` |
| Providers, secrets, product scope, or dependencies | `DECISIONS.md` |
| Phase implementation | The three files above plus the selected phase in `MASTER_IMPLEMENTATION_PLAN.md` |

## Ownership

- `AGENTS.md`: durable rules and source precedence
- `PROJECT.md`: repository purpose and architectural boundaries
- `DECISIONS.md`: user-approved, material decisions
- `WORKFLOW.md`: approval, editing, and verification process
- `STATUS.md`: observed implementation and verification state

## Status update rule

`STATUS.md` contains one entry per stable task or phase ID. Every agent updates
the existing entry after meaningful implementation progress; it must not create
a second entry for the same task. Each entry records completed work, files
changed, verification, remaining work, blockers, next action, and last update.
Completion percentages are not used.

Update a context file only when a user decision, observed verification result, or
material repository change would otherwise cause future agents to make a wrong
decision. Do not use these files as a task log.
