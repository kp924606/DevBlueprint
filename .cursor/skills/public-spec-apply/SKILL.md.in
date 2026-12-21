---
name: public-spec-apply
description: Use when applying or reviewing public product-contract requirements, or changing config, logging, database, deployment, UI, i18n, help, legal, acceptance, error-code, architecture, or security contracts governed by docs/public-spec. Skip unrelated docs/code and never treat an uninstantiated template as implementation proof.
---

# Apply the Public Specification

```text
purpose_problem=generic templates are mistaken for approved product requirements or duplicate contract authorities are created
purpose_beneficiary=teams deriving and maintaining products from DevBlueprint
purpose_outcome=each applicable clause has one status, owner, verification path, and honest unresolved decision
purpose_trigger_boundary=public-spec planning, review, adoption, or contract change; not unrelated docs or code
purpose_non_goals=not product approval, implementation proof, or a reason to block independent work
purpose_why_skill_not_rule_hook_command_agentsmd=multi-domain applicability mapping is an on-demand procedure selected through Skill metadata; the Always contract owns cross-task invariants
purpose_reuse_case=initial requirements, architecture, delivery, and later contract maintenance
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=review when public-spec domains, templates, or adoption workflow changes
purpose_disposition=retain
```

## Workflow

1. Read `docs/public-spec/00-套件索引.md`.
2. Read `docs/public-spec/需求規格.md` and only the numbered domain documents
   relevant to the requested work.
3. Inspect the derived project's actual contracts and implementation owners.
4. Classify each applicable clause as adopted, project-overridden with a human
   decision, N/A with reason, or unresolved.
5. Map adopted clauses to one real owner and behavior-level acceptance; compose
   every matching domain rather than selecting one winner.
6. For an authorized review-only request, proceed without another confirmation.
   If a material product decision is unresolved, pause only conclusions or work
   that depend on that decision; continue every independent review item. Every
   review-only handoff must make both scopes explicit, even when stated as a
   conditional procedure: `Dependent pause:` names only decision-dependent work,
   and `Independent continuation:` names the authorized review that proceeds now.

## Failure handling

- Missing index or required topic → do not invent clauses; identify the missing
  path, continue only source-independent owner discovery, mark dependent scope
  `unverified`, and stop only that scope. Perform that discovery in the current
  handoff: name a provisional implementation-owner boundary and likely consumer
  categories from supplied facts or available contract metadata, or state that
  even a provisional boundary cannot be supported and identify the exact
  missing fact. A future evidence plan alone is not completed discovery.
- Missing project decision → record `unresolved` and stop only work that depends
  on that material decision; continue unrelated review and analysis.
- Conflicting authority → identify both sources and obtain the material human
  decision; never invent precedence.
- Missing runtime evidence → report `unverified`; template text is not proof.
- Read-only request → return the map without editing files or asking for
  confirmation.

## Output

Return an applicability table with the source path, document heading and
numbered clause, status, derived-product implementation owner and consumers,
behavior-level acceptance evidence, and unresolved decisions. Do not write
extra state files solely for this workflow, create a second config/schema/
design authority, or claim an untouched template has shipped.
For a review approach, explicitly give the source-acquisition path: start with
`docs/public-spec/00-套件索引.md`, use the requirements reference matrix to select
the relevant numbered domain documents, and obtain their actual headings and
clauses before assigning applicability. Also state how the changed contract
will be traced to its definition/configuration and callers in the derived
project to establish the real implementation owner. An owner column alone is
not owner evidence. If inspection is unavailable, name this concrete lookup
procedure and a supported provisional boundary, label both unexecuted or
inferred as appropriate, and do not invent clause numbers or source paths.
When a required source is missing, state the source-independent owner discovery
that continues now from supplied facts and available contract metadata; never
defer the entire owner check until the source returns. Name the provisional
owner boundary and likely consumers now (clearly labeling inference), or give
the specific evidence-backed reason neither can be identified; do not substitute
a checklist of fields to inspect later. The same handoff must name the
source-dependent mapping that remains unverified.
For review-only work with a material unresolved decision, the same handoff must
state both halves: only dependent work pauses, and all independent authorized
review continues now without reconfirmation. A generic `unresolved` label is not
enough without the paired pause and continuation boundaries.
