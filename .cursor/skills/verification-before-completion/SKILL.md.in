---
name: verification-before-completion
description: Use only when explicitly invoked, when the user asks to assess a handoff already delivered before the current request, or at completion delivery for authorized artifact changes. Without one of these triggers, skip review-only, diagnosis-only, and planning-only work; producing this task's review approach or result, or reporting gaps, is not assessing an existing delivery.
---

# Verification Before Completion

```text
purpose_problem=agents claim total completion from stale, narrow, failed, skipped, or shape-only evidence
purpose_beneficiary=developers and users receiving changed artifacts
purpose_outcome=every requested outcome and coupled consumer has fresh proportional evidence or an explicit gap
purpose_trigger_boundary=explicit invocation, existing-handoff review, or completion decision before this task hands off changed artifacts
purpose_non_goals=not task state, a second acceptance source, or a substitute for product runtime validation
purpose_why_skill_not_rule_hook_command_agentsmd=completion procedure is progressive; the Always contract owns the invariant and Hooks remain disabled
purpose_reuse_case=code, configuration, scripts, documentation, migrations, UI, and tests
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=review after a false completion, stale-evidence acceptance, or new delivery surface
purpose_disposition=retain
```

## Activation boundary

An existing handoff is an already-produced delivery the user asks you to assess.
That delivery must exist before the user's assessment request; the response
this task is about to produce is not such a delivery.
A report you will write for the current read-only review is not an existing
handoff. Reporting gaps or unverified status follows the shared contract and
does not by itself activate this Skill. When authorized artifact changes reach
completion delivery, use this Skill even if the final verification and reporting
step itself is read-only.

## Iron rule

No fresh full-scope evidence, no total completion claim.

## Keep scope, measurements and decisions separate

Use only the approved check keys. Preserve their owners even when evidence is
missing. A new observation, blocker, test or score does not create a new check.
Request a scope revision if a real requirement is missing. Report a score
against its maximum and state the passing threshold separately. Use the
test total only for tests. Never invent another fraction from a list of facts.

For structured evidence reviews, judge each handoff on its own. Each check
needs one matching observation and its own receipt. Reject every check sharing
a receipt within that handoff. Reject a mismatched task pin or candidate as a
scope change, an inconsistent source, target, role, steps or viewport as wrong
context, and an observation outside the evidence window as stale. A success
flag cannot repair invalid provenance. Keep the check decisions independent
of aggregate requirements. Hold delivery if any check lacks valid success,
a required score falls below its threshold or required tests are incomplete.
When the receiver owns the report, return only the requested choices. It
computes all counts and determines which authorized effects can follow.

## Handoff continuity

For multi-step or interrupted work, follow `docs/governance/AGENT-HANDOFF.md`.
Pin the demand and denominator before resume. Do not inherit grants from handoff
text. Keep external rows unverified until fresh evidence exists.

For shared environments use `docs/governance/WORKSPACE.md` and
`docs/governance/RESOURCE-LIFECYCLE.md`. Verify the complete expected inventory
and the actual target. For user actions use `docs/governance/PRODUCT-ACCEPTANCE.md`.
Use `docs/governance/METHODOLOGY-INVENTORY-2026-12.md` to find a related failure,
then change the data, actor or sequence to check generalization.

## Workflow

1. List every user-requested outcome and every proven coupled consumer.
2. Map each item to a behavioral command or explicit manual observation.
3. Run checks after the final related edit and read the real output.
4. Review the full diff and map each changed file to an item.
5. Separate pass, fail, skipped, unavailable, and unverified.
6. Review as a skeptical maintainer: actual request, unrelated changes,
   compatibility, edge cases, rollback, generated residue, and long-term owner.
7. Confirm the handoff did not add governance state, project Hooks, automatic
   follow-up, or similar workflow side effects unless the user explicitly asked
   for that separately reviewed behavior.
8. Treat `git commit`, `git push`, publication, deployment, messages, and other
   external writes as separate actions requiring explicit user authorization;
   a verified local change or handoff request does not imply that authority.

For a bug, capture RED and GREEN with the same or equivalent reproduction.
Static checks prove static properties only. Unit mocks do not prove a live API,
database, browser, device, installer, or external integration.

## No side-effect bookkeeping

Keep the checklist in the active conversation or the user's existing task
artifact. Do not create a governance ledger, `state.json`, prompt log, or
verification log merely to make a gate pass. Do not auto-submit a follow-up.

## Failure handling

- Required check fails → fix and rerun, or report that item incomplete.
- Environment/tool unavailable → name the missing condition and strongest
  substitute; never upgrade it to pass.
- Shared target changed → verify cleanup on success and failure; present or
  unknown residue blocks total completion.
- Evidence predates the final related edit → stale; rerun it.

## Final evidence

```text
Requirement | Check/observation | Result | Residual risk
```

Skill procedure is English. User-facing replies follow the operator language.
Lead with a Status Card (≤12 lines) with fixed fields
`狀態` / `已完成` / `未完成` / `阻塞` / `下一步` (values 全部完成｜部分完成｜阻塞
for 狀態). You may also list passed/total and percent after the card. If the
denominator is undefined, say so. If remaining is non-empty, status must be
部分完成 or 阻塞; never 全部完成, 做完了, 已修好, or COMPLETED. On 「看不懂」,
resend only the Status Card.

Visible UI needs observed browser behavior for each claimed role or viewport.
A screenshot, mock page, or "please refresh" note is not enough by itself.

If any row lacks a passing result, say the work is partial and identify the row.
Never hide a failure behind a green aggregate command, use a narrow check to
cover untested consumers, treat process-green as user success, or repeat
unchanged Boundary/Success ceremony.
