# Agent Workflow Rules

## Scope and approval

1. Identify whether the request is read-only review, planning, implementation,
   verification, or an external action.
2. Read the context required by `docs/agent-context/README.md`.
3. For implementation, identify the exact approved phase/sub-phase and its
   acceptance criteria in `MASTER_IMPLEMENTATION_PLAN.md`.
4. Make only changes needed for that scope.
5. Stop after the selected scope; do not start the next phase without approval.

## Universal status protocol

`docs/agent-context/STATUS.md` is the shared progress record for every agent.

Before implementation:

1. Identify the stable task or phase ID from the approved request or master plan.
2. Find the existing `STATUS.md` entry for that ID.
3. Create one entry only when the task is new.

After every meaningful implementation increment, including partial work, failed
verification, or a newly discovered blocker:

1. Update the existing entry for the same task or phase.
2. Record completed work and files changed.
3. Record the verification that actually ran and its result.
4. Explicitly record remaining work for the task or phase.
5. Record blockers, the next action, and the last update.

Do not create duplicate entries and do not use completion percentages. A task is
complete only when its acceptance criteria have evidence; otherwise keep its
entry in progress or blocked with the remaining work stated.

Use the same format for every entry, including audits, planning and local setup.
Keep the existing heading and ID when updating a record. For work outside a
numbered phase, describe the scope in the phase field. List each file once
per entry, one repository-relative path per bullet. Put details about moves,
deletions and commits under completed work.

```markdown
### <stable ID> — <title>

Status: <current state>

Phase: <phase number and name or scope>

Last updated: YYYY-MM-DD (IST)

Completed work:

- <change>

Files changed:

- `path/to/file`

Verification:

- <check and result, or reason it could not run>

Remaining work:

- <outstanding work or None>

Blockers: <blocker or None>

Next action: <next step or None>
```

## Change discipline

- Inspect the current worktree before editing.
- Preserve unrelated changes and untracked user files.
- Prefer existing project conventions and source-of-truth manifests.
- Do not add an unspecified AI provider, provider key, external service, commit,
  push, deployment, or destructive cleanup without explicit approval.
- Do not place secrets in example files beyond clearly fake placeholders.

## Verification

- Run the smallest relevant static or test command first.
- Run broader checks when tools and dependencies are available.
- Record unavailable tools and failed commands accurately; do not substitute
  assumed success.
- Do not mark a phase complete solely because files exist.

For each sub-phase, add and run focused automated tests, mocking external
providers and services where appropriate. Defer the consolidated live-stack
acceptance test until all implementation sub-phases in that phase are complete.
Then run one phase-level flow against the Docker application and real local
databases/services when the deliverable requires them, rather than repeating a
full live run after each sub-phase. Routine tests do not call paid AI providers.
Deployment and publishing remain separately authorized activities.

After each approved implementation phase or sub-phase, add or update focused
automated tests for its behavior and run them before marking it complete. Mock
external APIs and services where appropriate, and use fake credentials so tests
never make live provider calls. If focused tests cannot run, record the reason
and leave verification pending in the existing `STATUS.md` entry.

## Context maintenance

Update `DECISIONS.md` for material user decisions and `STATUS.md` for observed
phase progress or verification evidence. Do not update either for routine
exploration or minor formatting changes.
