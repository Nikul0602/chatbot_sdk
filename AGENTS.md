# Chatbot Platform Agent Instructions

## Purpose and authority

This is a self-hosted chatbot platform with a Python/FastAPI backend, a
TypeScript browser SDK, and an optional demo application. The repository has no
standalone customer dashboard or administration frontend.

Follow this authority order when sources disagree:

1. The current user request and explicit approval boundaries
2. This file and applicable nested agent instructions
3. `MASTER_IMPLEMENTATION_PLAN.md` for implementation scope and phase order
4. `docs/agent-context/` for durable decisions, workflow, and current status
5. Current source code, manifests, tests, and observed command output

`docs/planning/CHATBOT_SDK_IMPLEMENTATION_PLAN.md` and
`docs/planning/PYTHON_CHATBOT_PROJECT_STRUCTURE_GUIDE.md` are historical inputs
to the master plan; they are not independent implementation authority.

## Before working

1. Read `docs/agent-context/README.md`.
2. Read the context file relevant to the task:
   - `PROJECT.md` for architecture or repository orientation
   - `DECISIONS.md` for product, provider, and security decisions
   - `WORKFLOW.md` for planning, edits, validation, and approvals
   - `STATUS.md` before implementation, verification, or reporting progress
3. For phase work, read the applicable section of
   `MASTER_IMPLEMENTATION_PLAN.md` before editing.
4. Inspect `git status` and the relevant current files. Do not assume a planned
   artifact exists or that a planned check has passed.

At the beginning of a repository task, provide a concise preflight summary that
names the context files loaded, the relevant implementation phase, and any
verification/tooling limitation that affects the task. If a required context
file cannot be accessed, state that before proceeding.

Read only the context that affects the task. Do not load the entire repository
or every planning document for a small, isolated change.

## Status tracking

`docs/agent-context/STATUS.md` is the live implementation-status record for all
agents. Before implementation, locate the existing entry for the stable task or
phase ID. Create one entry only if the task is new. After every meaningful
implementation increment, update that same entry rather than adding a duplicate.

Each implementation entry must include:

- Task or phase ID and title
- Current status
- Completed work
- Files changed
- Verification results
- Remaining work for the task or phase
- Blockers, if any
- Next action
- Last update

Do not use completion percentages. Do not mark work complete without evidence,
and do not leave the remaining work implicit.

## Working rules

- Keep planning, implementation, verification, commits, deployment, and external
  side effects as separately authorized activities.
- Implement only the user-approved phase or scope. Do not begin the next phase
  automatically.
- Preserve unrelated user changes in a dirty worktree.
- Use the smallest safe change. Do not rewrite the master plan or historical
  documents unless the user requests it.
- Treat unexecuted checks as unverified. Report unavailable tools, missing
  credentials, and blockers accurately.
- Keep secrets out of source, logs, client-side SDK options, and error responses.
- Do not put private AI-provider keys in the browser SDK. Self-hosting users
  configure provider credentials in backend environment variables or deployment
  secrets.
- Use Pydantic models and typed interfaces at external boundaries. Add
  dependencies only when the selected implementation requires them.

## Provider direction

Provider adapters are implemented for OpenAI, Gemini, Claude, and OpenRouter
under the shared `LLMProvider` contract. Keep provider-specific behavior behind
backend adapters and normalized platform contracts. Self-hosting users choose
an adapter at the backend call site; there is no runtime `AI_PROVIDER` setting.
Credentials remain in backend `Settings` and deployment secrets.

## Verification and handoff

Run focused checks that are available for the changed area, then run broader
checks when the environment supports them. State exactly what ran and its result.
Do not claim a phase is complete until its acceptance criteria have observed
evidence.

For each sub-phase, run its focused automated tests with external APIs and
providers mocked where appropriate. Schedule one consolidated live-stack test
for a phase only after all of that phase's implementation sub-phases are
complete. Use the running Docker application and real local databases/services
for the phase-level acceptance flow when the deliverable requires them; do not
repeat the full live-stack run after each sub-phase. Routine tests must not make
live AI-provider calls. A live-stack test does not authorize deployment or
publishing.

After implementing each approved phase or sub-phase, add or update focused
automated tests for the implemented behavior and run them before marking the
work complete. Mock external APIs and services where appropriate, use fake
credentials, and do not make live provider calls in routine tests. If focused
tests cannot be run, record why in the existing `STATUS.md` entry and leave the
verification pending.

For reusable repository-workflow requests, use the local
`.agents/skills/repository-context/` skill when the environment supports
repository-local skills.

## Cross-agent entry points

This file is the shared repository instruction source. Tool-specific entry
points intentionally stay short and direct agents back here:

- `.github/copilot-instructions.md` and `.github/instructions/` for GitHub Copilot
- `GEMINI.md`, `.agents/rules/`, and `.agents/skills/` for Google Antigravity and
  compatible Google coding agents
- `.agents/skills/` for Codex and other agents that support repository-local skills

An agent that does not automatically discover one of these conventions must be
given `AGENTS.md` and `docs/agent-context/README.md` as conversation context by
its user or workspace configuration.
