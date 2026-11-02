# Agent Workflow Rules

## Scope and approval

1. Identify whether the request is read-only review, planning, implementation,
   verification, or an external action.
2. Read the context required by `docs/agent-context/README.md`.
3. For implementation, identify the exact approved phase/sub-phase and its
   acceptance criteria in `MASTER_IMPLEMENTATION_PLAN.md`.
4. Make only changes needed for that scope.
5. Stop after the selected scope; do not start the next phase without approval.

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

## Context maintenance

Update `DECISIONS.md` for material user decisions and `STATUS.md` for observed
phase progress or verification evidence. Do not update either for routine
exploration or minor formatting changes.
