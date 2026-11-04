---
name: repository-context
description: Orient safely in the Chatbot Platform repository before planning, reviewing, verifying, or changing its implementation. Use for repository work; not for unrelated general questions.
---

# Repository Context

Use this skill to load the minimum durable context needed to work safely in this
repository.

1. Read the root `AGENTS.md` first.
2. Read `docs/agent-context/README.md`, then load only the task-relevant context
   documents it identifies.
3. Inspect `git status` and the relevant current files before drawing conclusions
   or editing.
4. For implementation, read the approved section of
   `MASTER_IMPLEMENTATION_PLAN.md` and stop when that scope is complete.

Before implementation, locate or create one stable task/phase entry in
`docs/agent-context/STATUS.md`. After each meaningful implementation increment,
update that same entry with completed work, files changed, verification,
remaining work, blockers, next action, and last update. Never add a duplicate
entry or use completion percentages.

Treat `MASTER_IMPLEMENTATION_PLAN.md` as the implementation authority. Treat the
two earlier planning documents as reference material, not competing instructions.

Do not assume a planned component exists, that a command passed, or that another
phase is authorized. Keep provider keys backend-only and do not introduce a
provider-specific SDK until the relevant provider-adapter work is approved.

Follow the shared focused-test and mock rule in `AGENTS.md` and
`docs/agent-context/WORKFLOW.md` after each approved implementation sub-phase.
