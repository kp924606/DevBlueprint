---
name: template-adoption
description: Use only when copying DevBlueprint into another project or converting an existing repository to this governance/public-spec base; it is the sole planning/orchestration Skill until implementation is authorized. Never use for ordinary feature work or for reviewing/applying docs/public-spec inside the current project.
---

# Adopt DevBlueprint

```text
purpose_problem=a base or reference is copied over an existing product, loses provenance, imports unsafe governance, or claims partial parity
purpose_beneficiary=teams starting or upgrading long-lived derived repositories
purpose_outcome=a collision-aware, reversible adoption with one authority per concern and verified product continuity
purpose_trigger_boundary=copying this base into a destination or planning/reviewing its adoption, including reference parity only for that adoption
purpose_non_goals=not blind overwrite, framework replacement, Git publication, or product-complete proof
purpose_why_skill_not_rule_hook_command_agentsmd=adoption and parity are explicit multi-step workflows, not permanent policy or hidden automation
purpose_reuse_case=new-project bootstrap, existing-product conversion, base upgrade, and pinned-reference comparison
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=review after an adoption collision, rollback failure, or packaging-layout change
purpose_disposition=retain
```

## Activation and composition

For planning, reference comparison, or review of adopting this base into a
destination, select this Skill alone: its
procedure already owns collisions, public-spec applicability, implementation
sequencing, impact boundaries, and acceptance planning. Do not activate every
lower-level Skill merely because those concerns appear inside the adoption
plan. Route to a lower-level Skill only when the user separately authorizes
that owned implementation, diagnosis, or changed-artifact handoff phase.
Ordinary comparison or public-spec review inside the current project does not
activate this Skill.

## Preflight

1. Inventory the destination and preserve existing user changes.
2. Identify collisions for `AGENTS.md`, `.agents`, `.cursor`, `.codex`, `docs`, `tools`,
   and `tests`; do not overwrite silently.
3. Confirm whether this is a new repository or an existing product. An existing
   product keeps its working build, test, deploy, and architecture owners.
4. When a supplied repository or product is a parity source, pin its immutable
   revision with repository identity, commit/tag, and a reproducible digest;
   state whether behavior, visual, architecture, or compatibility parity is
   requested. Build one row per observable behavior; unresolved gaps remain
   visible rather than being marked equivalent by the agent.

## Adoption

1. Merge authority and completion semantics, keeping one owner per concern.
   Preserve valid destination Rules and Skills through explicit owner,
   collision, and risk decisions; the source's six-Skill/empty-Rule inventory
   is a base-release boundary, not a product-extension prohibition. Human-led
   re-scoring assesses the resulting inventory rather than silently deleting
   product-owned assets to satisfy the source audit.
2. Install one active copy per Skill in `.agents/skills`. Use
   `--skill-layout mirrored` only if a legacy host needs `.cursor/skills`.
   Verify parity and check that each host discovers each name exactly once
   from the project root and a subdirectory.
3. Copy public specs as references, then classify each applicable item as
   `adopted`, human-approved project `overridden`, `not-applicable` with a
   reason, or `unresolved`; instantiate only the resulting project-specific
   requirements and L1 contracts.
4. Keep project hooks absent/disabled. Do not import active hooks from Sample,
   V2, user examples, or another template.
5. Add project-specific verification commands without deleting valid existing
   ones.

## Failure handling and verification

Keep source release assurance separate from destination adoption acceptance:

- **Source:** verify the release lock and artifact-release audit in the source
  repository or an unchanged release copy. A matching lock proves byte
  provenance, not release readiness. Without a passing source release audit,
  do not describe the base as verified; identify that assurance as unverified
  while independent authorized destination planning can continue.
- **Destination:** run its original build, test, deploy, and product acceptance
  checks as applicable, then verify the merged agent contract, Skill discovery and any mirrors,
  collision/applicability decisions, instantiated requirements, L1 contracts,
  and traceability. Do not require the source's pytest suite or closed-inventory
  audit as product acceptance. A green governance check never compensates for
  a broken product check.
- `release/base-lock.json` retains source provenance only. Bootstrap changes
  product identity, requirements, L1, and traceability; it does not install a
  destination `release/lock.json`. Source receipts and reviews cannot transfer
  their passing status to that changed product. If the product retains release
  tooling, its owner must define its own manifest, version, `test_commands`,
  assessed agent inventory, and fresh evidence lifecycle before making its own
  release claims. Do not auto-record evidence or add a work gate.

If a required reference repository or immutable revision is unavailable, do
not invent its contents or parity. When the destination is available, still
inventory its current owners and collisions read-only, record the original
checks and rollback boundary, and mark only reference-dependent comparisons,
applicability, and parity `unverified`. Name the missing repository identity,
immutable revision, and parity scope needed to continue.
If the target exists during bootstrap, stop without partial overwrite. If a
collision, parity gap, product decision, or original check is unresolved,
report the affected adoption as partial and preserve rollback. Report pinned
source, collisions, mapped behaviors, preserved decisions, checks, and anything
not yet instantiated. Never import Hooks, task state, Git history, or claim
product parity from file similarity.

## Output

Return the collision map, pinned provenance/parity scope (including the
immutable revision and digest), preserved owners, applicability decisions,
verification results, rollback, and remaining gaps. For each proposed item,
show its owner, collision decision, acceptance check, and rollback boundary;
do not collapse these into an unlabelled summary.
Report source assurance and destination acceptance as separate results.
Every public-spec applicability row must use exactly one visible status:
`adopted`, human-approved project `overridden`, `not-applicable` with its
reason, or `unresolved`; the word "classified" alone is not a complete map.
