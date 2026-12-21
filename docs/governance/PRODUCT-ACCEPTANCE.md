# Verify a product change through the user's task

Use this guide for new interactions, merged features, and AI assistance.
The [Python helpers](../../tools/product_acceptance.py) are optional.
They compare observations against expectations. The product team supplies
the probes, the trusted evidence, and the acceptance decision.

## Capture the baseline

Before writing the specification, walk the old path as each affected role.
For each finding, record the user impact, a reproduction, and the required
outcome. Include newly discovered gaps in the original scope.

| Discovery | What to check |
| --- | --- |
| Value (價值／效益) | Can the user finish the intended task? Count actions, errors, and elapsed time. |
| Truthful state (狀態誠實) | Distinguish unknown, empty, zero, stale, partial, blocked, and complete. Name the next safe action. |
| Continuity (連續脈絡) | Follow the same target and draft through navigation, interruption, retry, and reopen. |
| Consistency (一致性) | Map each old field, action, permission, keyboard path, and export to the new surface. Explain any approved removal. |
| Empty or risky actions (空 CTA／危險操作) | Exercise each action. Confirm the precise target and effect before a consequential write. Verify cancellation has no effect. |
| RWD | Test the supported viewport, input, locale, and orientation combinations. Check clipping, focus, motion, and long content during actual work. |

Set the acceptance criteria before measuring the candidate. Pin the build,
configuration, environment, tenant, role, target, data version, and device
for each required journey. Keep the expected steps independent of the
implementation. Include changes of role, data shape, and service availability.

## Check the real application before sign-in

Open the shipped entry point in a clean browser context with autofill off.
Pin the target (origin and tenant), route, build, role grant, backend identity
and viewport from trusted configuration. Observe the final destination and
running services independently. Compare actual asset digests, computed styles
and element geometry after rendering settles. A successful HTTP response
can still leave the form unstyled.

This example illustrates a rejection using invented data.

```python
from dataclasses import replace
from tools.product_acceptance import LoginSurface, login_issues

expected = LoginSurface(
    candidate="r7", target="test/east", role="editor", route="/sign-in",
    frontend="web-3", backend="api-2", viewport="390x844",
    assets={"app.css": "css-v3", "app.js": "js-v3"},
    styles={"form.display": "grid"}, layout={"icon.width": "16px"},
)
unstyled = replace(expected, styles={"form.display": "block"})
assert login_issues(expected, unstyled) == ("styles",)
```

In actual use pass a fresh browser observation, or `None` if unavailable.
Use safe labels and project-defined ranges for variable dimensions. Keep
credentials, cookies, query strings and form contents out of evidence.
The comparison cannot authenticate a probe or authorize a login.

On any mismatch, stop before accessing credentials. Check the selected
deployment, missing assets or layout first. Never patch styles, inject a
session or substitute a mock page to pass. With a current grant, use the
approved credential source for that role only. Recheck the target before
submission and verify the resulting account and tenant. Isolate roles and
discard stale sessions when switching targets. Distinguish rejected login,
insufficient permissions, throttling and unavailable services. Stop on
rejection without guessing or cycling accounts.

## Collect independent observations

1. Use an authorized test account on the actual product. Record step order,
   visible values, and focus. Compare stored state and external effects against
   independent API, storage, or provider records. Preserve duplicate events.
2. Test a fresh installation and an upgrade with prior records. Repeat the
   migration, reopen the records, and compare ownership, values, and counts.
   Check rollback on a disposable copy.
3. Interrupt between two stages. Keep the first committed result visible.
   Reconcile uncertain writes by operation ID before retry. Retry only the
   failed stage. Reopen the task and count durable effects again.
4. Change targets while a response is pending. Deliver the old response late.
   Verify the new target, draft, and result remain intact.
5. Include denied access, revoked permission, offline service, and cancellation.
   Check that the interface explains the cause without leaking private data.
6. For document workflows, use the actual upload and download controls.
   Check the downloaded content against independent expected rows, page
   references and the last page. Include inputs beyond earlier size limits.
   A partial draft or error file cannot establish a successful export.

Omitted effects are unverified, even if both traces omit them.
Keep missing or incomplete observations unverified. An empty tuple of effects
means an independent probe confirmed none occurred. Never infer that from a
missing log. Use safe labels for private values and correlate them on the
trusted side. A screenshot alone cannot establish the path or its effects.

## Compare a journey

This example shows how to define expectations and detect a duplicate write.
The invented traces illustrate the API only.

```python
from tools.product_acceptance import Journey, Step, journey_issues

context = ("build-8", "staging/west", "editor", "390x844", "emulated")
saved = Step("confirm", {"record": "saved", "job": "failed"}, ("save",))
retry = Step("retry", {"record": "saved", "job": "done"}, ("run",))
expected = Journey(*context, (saved, retry))
duplicate = Step("retry", {"record": "saved", "job": "done"}, ("save", "run"))
observed = Journey(*context, (saved, duplicate))
assert journey_issues(expected, observed) == ("2.effects",)
```

For each comparison, replace the observed trace with independently collected
steps. Use a distinct, ordered action for each checkpoint. Supply all observed
effects since the previous step. Include each required field in the expected
values. Extra display fields are allowed. Use `None` for an explicitly unknown
value, `""` for empty text, and `"0"` for zero. A missing field fails even
when the expected value is unknown.

For performance claims, choose the unit, sampling window, minimum sample count,
and acceptable limits in advance. Capture every sample during the interaction.
Separate cold and warm starts and measure first feedback separately from task
completion. Check zoom, target size, contrast, overflow and focus on each
supported layout. For frame intervals, scroll while real results arrive. Retest with
reduced motion. Report device and browser details. An emulated viewport cannot
establish physical device performance.

Pass a `TimingBudget(p95_ms=30, min_samples=100, max_ms=50)` and an ordered
`samples_ms` tuple to `journey_issues` for each population. These example
limits are inclusive. The helper uses nearest rank for the 95th percentile.
Report sample counts and outliers even if the percentile passes.

## Check AI assistance

Complete the [benefit inventory](../templates/ai-capability-benefit-inventory.md).
Resolve the configured model and tool permissions at execution time. Check the
same eligibility rules at setup, selection, and execution. Require a relevant
capability and a current grant. Explain why each skipped resource did no work.
Keep generated proposals editable until the user authorizes their effects.

```python
import json
from pathlib import Path
from tools.product_acceptance import benefit_delta, dispatch_issues, priority_score

weights = json.loads(Path("config/benefit.json").read_text(encoding="utf-8"))
ratings = dict.fromkeys(weights, 4)
assert priority_score(ratings, weights) == 80
assert priority_score({**ratings, "reach": 3}, weights) == 77
assert benefit_delta(9, 6, direction="decrease") == 3
grants = {"west/model": {"summarize"}}
assert not dispatch_issues("west/model", {"summarize"}, grants, ("west/model",))
assert dispatch_issues(None, {"summarize"}, grants, ("other/model",))
```

For each attempt supply the independently resolved provider, required capability
set, effective grants for this role, and every provider ID actually called.
An eligible slot must call the configured provider once. A disabled, missing,
or ineligible slot must make no calls. Check the visible reason in the journey.
Verify concurrent or sequential work one slot at a time and check the combined
result. Revoke one grant, change the configured model, and repeat the task.
Check cited sources and the outcome against the user's original request.

Record mismatches with evidence and an owner. An empty issue tuple means
the supplied observations match that comparison. Check every required journey
and review evidence provenance before claiming success.
