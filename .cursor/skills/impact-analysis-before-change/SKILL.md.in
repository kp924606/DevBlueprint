---
name: impact-analysis-before-change
description: Use when starting or resuming authorized changes across modules or to a shared contract. Reuse a current impact map and check for drift before further edits. Exclude isolated internal changes, pure review, diagnosis, planning and mechanical documentation work.
---

# Impact Analysis Before Change

```text
purpose_problem=an edit fixes only the named file, misses coupled consumers, or substitutes unrelated cleanup
purpose_beneficiary=developers making behavior or contract changes
purpose_outcome=the smallest complete A/B/C boundary with explicit regression checks and no D/E drift
purpose_trigger_boundary=before material cross-module or contract-sensitive changes; not read-only or trivial prose edits
purpose_non_goals=not a permission checkpoint, repository dump, or implementation plan replacement
purpose_why_skill_not_rule_hook_command_agentsmd=impact tracing is an on-demand repository procedure; the Always contract owns the invariant
purpose_reuse_case=planning, implementation, refactoring, migration, and maintenance across derived repositories
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=review after a missed consumer, false-positive scope expansion, or repository-layout change
purpose_disposition=retain
```

## Method

On resumption, compare the current owner, dependencies and revision with the
accepted scope. Reuse what is still valid. Trace new consumers before editing
and verify all affected paths after the change. Report only differences.

1. A — state the observable requested outcome and what would prove it.
2. B — locate the direct owner with focused search; do not guess a familiar
   path. Use a second independent search when contracts cross modules.
3. C — trace applicable callers, APIs, storage, config, UI, tests, scripts,
   docs, migrations, compatibility, rollout, and rollback.
4. List what would regress if only B changed, then define the smallest complete
   edit boundary, must-not-touch boundary, and checks.

## Failure handling

- Owner unresolved → keep searching or report the affected scope blocked; do
  not edit a substitute path.
- Consumer relevance uncertain → verify compatibility or list it as residual
  risk; do not silently omit it.
- Scope expands into a destructive, security, public-contract, external, or
  material-cost decision → ask once for that decision only.
- Unrelated cleanup found → keep it as a suggestion. Never replace A/B/C with D/E.

## Handoff

Provide a compact map:

```text
A request:
B owner:
C consumers/contracts:
D regression risk:
Edit boundary:
Must not touch:
Checks:
```

Necessary consumers become work items. A consumer may stay unchanged only with
compatibility evidence or explicit risk acceptance. Do not create a ledger or
repeat this map when it has not changed.
