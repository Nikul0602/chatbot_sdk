---
trigger: always_on
description: "Load the repository workflow and relevant project context before project work."
---

# Repository context rule

Before any repository work, read `AGENTS.md` and
`docs/agent-context/README.md`. Load only the context documents relevant to the
task, inspect the current worktree, and follow the approved phase in
`MASTER_IMPLEMENTATION_PLAN.md` for implementation work.

Before implementation, locate the task or phase in
`docs/agent-context/STATUS.md`. After meaningful progress, update that same
entry with completed work, changed files, verification, remaining work,
blockers, next action, and last update. Never create duplicate entries or use
completion percentages.

Do not start another phase automatically. Keep AI-provider keys backend-only and
report verification evidence exactly as observed.

Follow the shared focused-test and mock rule in `AGENTS.md` and
`docs/agent-context/WORKFLOW.md` after each approved implementation sub-phase.
