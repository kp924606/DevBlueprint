---
name: implementation-quality
description: Use for implementation, refactoring, solution selection, or new abstractions that can change production behavior. Skip read-only work and mechanical text-only edits.
---

# Implementation Quality

```text
purpose_problem=early implementation adds unnecessary layers, bypasses local owners, or trades long-term correctness for a quick green check
purpose_beneficiary=teams planning, building, and maintaining derived products
purpose_outcome=the smallest complete solution reuses local authority, preserves contracts, and remains operable through future changes
purpose_trigger_boundary=material implementation, refactoring, dependency, abstraction, or architectural choice
purpose_non_goals=not impact tracing, debugging, final verification, or permission ceremony
purpose_why_skill_not_rule_hook_command_agentsmd=solution selection is an on-demand development procedure; permanent safety boundaries stay in the agent contract
purpose_reuse_case=initial build, feature work, maintenance, simplification, replacement, and deletion
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=review after over-engineering, duplicated ownership, or recurring maintenance friction
purpose_disposition=retain
```

## Discovery and reversible choices

Skill procedure is English. Required discovery labels stay Chinese when the
operator works in Traditional Chinese.

For UX or main-feature audits (雙標、盤點、刻意不說、多圖), hand over a
discovery list before SPEC: 價值／效益、狀態誠實、連續脈絡、一致性、空
CTA／危險操作, plus RWD when mentioned. Decide reversible UI choices yourself.
Do not mark a plan ready when dual chrome or case hardcode remains without an
architecture gap or settings-driven mitigation.

## Workflow

For user journeys or model-assisted work use `docs/governance/PRODUCT-ACCEPTANCE.md`.
Record old capabilities and missing data before combining screens. Compare the
same task across roles and devices. Test partial failure with the original
saved record. Use project policy for providers, budgets and scoring.

1. Define one observable success outcome; do not ask for confirmation when the
   request already determines it. Size the work as L0, L1, or L2 per the agent
   contract before loading extra Skills or writing design docs.
2. When the outcome claims AI assistance value, copy and fill
   `docs/templates/ai-capability-benefit-inventory.md` first. Settings or a
   model reply alone do not prove product benefit.
3. Inspect nearby owners, callers, tests, config, naming, errors, and lifecycle
   conventions before choosing a design.
4. Select the first safe option that fully satisfies the outcome: no new code →
   existing project pattern → standard library/platform → installed dependency
   → minimal new code. New dependencies or layers require demonstrated need.
5. Preserve API, data, error, event, schema, CLI, accessibility, security,
   migration, and rollback contracts unless the request explicitly changes them.
6. For a rename or replacement, explicitly choose a compatibility bridge or
   deprecation/migration path unless the human separately authorizes breaking
   existing callers. A rename request by itself is not breaking-change
   authorization; never silently remove the old caller contract.
7. Implement only the proven boundary, remove newly dead code, and hand every
   outcome and consumer to final verification.

## Failure handling

- Existing owner unclear → search before creating another one.
- Several approaches remain materially different → compare lifecycle cost,
  compatibility, failure behavior, and rollback; ask only if the product choice
  changes the requested result.
- A smaller option weakens validation, security, accessibility, data safety, or
  acceptance → reject it; fewer lines are not a benefit by themselves.
- Deletion or simplification affects unknown callers → trace them before removal.

## Output

Report the chosen owner/pattern, rejected unnecessary layer or dependency,
preserved contracts, checks, and residual risk. Do not perform adjacent cleanup,
invent a framework, or call a design complete because its shape looks clean.
