# Chatbot Platform Context

This is the Google-agent entry point for this repository.

Before planning, editing, reviewing, or running commands:

1. Read `AGENTS.md`.
2. Read `docs/agent-context/README.md` and the task-relevant context it routes to.
3. Inspect the current worktree and relevant source files.
4. For implementation, read the approved section of
   `MASTER_IMPLEMENTATION_PLAN.md`.

Before implementation, find the task or phase entry in
`docs/agent-context/STATUS.md`. After every meaningful implementation increment,
update that same entry with completed work, files changed, verification,
remaining work, blockers, next action, and last update. Do not create duplicate
entries or use completion percentages.

Do not begin an unapproved phase, expose provider credentials to browser code,
or claim that a check passed without observed evidence. The durable rules and
project decisions live in the shared documents above; do not duplicate or
override them here.

Follow the shared focused-test and mock rule in `AGENTS.md` and
`docs/agent-context/WORKFLOW.md` after each approved implementation sub-phase.
