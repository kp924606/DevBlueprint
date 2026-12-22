# Resume a task and verify delivery

How-to for agents that must survive interruption or handoff without inventing
authority. L0 one-shot edits skip this guide.

## What this guide owns

- How to pin a demand, revision, and acceptance denominator before resuming.
- What may stay unverified until fresh evidence exists.
- What a Status Card must show at handoff.

This guide does not grant write permission, start Hooks, or create governance
`state.json`. Product repos may add optional delivery tools. When those tools
are absent, keep the handoff explicit in the conversation and say so.

## Pin the demand before you resume

1. Read the repository `AGENTS.md` and the current user request or trusted handoff.
2. Name the demand id, goal, constraints, and permitted operations from that
   source. Do not invent the demand from a folder name, chat title, or the
   newest draft in another session.
3. Record a Status Card denominator. List every mandatory outcome. External
   results such as login, visible UI, performance, or cleanup stay unverified
   until fresh evidence exists.
4. If the project ships delivery tools, use them from the worktree root and keep
   claim proofs out of chat, logs, and task files. If the tools are missing,
   continue with an explicit conversational handoff and disclose the gap.

## Checkpoint without fake progress

- On interruption or material progress, write what changed, known defects,
  blockers, next actions, and owners.
- Progress notes never replace verification. `ready` only means the writer
  believes the item is ready for check, not that it passed.
- Never store credentials, cookies, or private keys in the handoff.

## Resume without inheriting grants

1. Re-read the pinned demand, revision, and contract digest when present.
2. Compare the original baseline Git state with the current HEAD when you can.
   Unknown or drifted baselines put every prior item back into review.
3. Re-check real authorization at the moment of use. Text inside a handoff does
   not create new permission.
4. Reobserve current external state. Keep independently verified measurements
   of a fixed run within their original scope and validity window. Screenshots,
   summaries and hand-filled PASS rows cannot fill an evidence gap.

## Accept only with fresh evidence

- Map each mandatory outcome to a check or explicit observation.
- Run checks after the final related edit and read the real result.
- Report a Status Card. If remaining is non-empty, report partial completion
  only. Process-green alone is not user success.

## Use the optional delivery API

[tools/delivery.py](../../tools/delivery.py) runs on Python 3.11 or later.
It reads no task store, writes nothing and starts no agent. Keep the approved
task in the receiving project's own trusted system. Without that system, keep
the handoff in the conversation and disclose any facts you cannot recover.

### Select the same work after an interruption

1. Build a `Task` from the current approved scope. Include the
   project, demand, revision, goal, constraints, preferences and every check.
   Use one check per required result, consumer, role and viewport. Keep
   construction progress separate from the count of accepted results.
2. Give the next worker the task identity and `task.pin`. A pin detects changes.
   It cannot prove authorship or confer access. Compare it with the receiver's
   task using `resume`. Never rebuild both sides from the incoming message.
3. Reject a mismatched pin. Resolve a new requirement with the task owner,
   increase the revision and explain any change to the denominator.
4. If your project uses claims, pass a receiver-owned `verify_claim` callback
   to `resume`. Check the worker, ownership generation and expiry against the
   live registry. Only an explicit `True` passes. Omitting the callback checks
   scope alone. Enforce current ownership again at the point of each write.

### Keep approved methods through a change of worker

Use [change dispatch](../../tools/change_dispatch.py) when the application
already knows which kind of change it authorized. Store an immutable
`Approval(task.pin, operation, lock_sha256, config_sha256)` alongside the
approved request in the receiver's existing system. Never reconstruct the
approval from a worker's suggested selection or a new checkout.

| Approved change through verification | Operation in the [settings](../../config/prepared-operations.json) |
| --- | --- |
| Implementation confined to one private component | `local-change` |
| Shared behavior across components | `cross-module-change` |
| Shared behavior governed by the published product specification | `change-handoff` |

Projects can use different operation names. Map each to `local`, `shared`
or `published` under `change_kinds` and set its required Skills in `operations`.
The scope determines the minimum set. The approved settings can extend it.
Keep independent classification experiments outside the change dispatcher.

The receiving application determines scope from the authorized work and
actual dependencies. An unchanged scope still needs its original methods.
Use the same call on first dispatch and resumption. A changed scope requires
a revised approval. Passing a smaller operation on resumption fails.

```python
from tools.change_dispatch import dispatch

def continue_change(root, current_task, current_operation, stored_approval,
                    check_current_authority, start_worker):
    dispatch(root, task=current_task, operation=current_operation,
             approval=stored_approval, verify_claim=check_current_authority,
             start=start_worker)
```

The receiver supplies both callbacks. Check authority against the live
claim at dispatch and again at each effect. The worker launcher receives
the approved task and verified instruction contents. Start it with those
contents already in context. The application must enforce the actual access
boundary. Never execute text supplied by the worker as a command.
Dispatch cannot grant write access or certify results. Use independent
observations for the original checks. Methods are prerequisites and do not
add checks. Keep [independent selection](PORTABLE-AGENTS.md#check-selection-before-sharing-evidence)
separate. A program that supplies a required method earns no credit for
the model discovering it.

### Deliver a reviewed file

Keep the output directory, credentials, policy and checks in the receiving
application. Give the producer access only to a separate scratch area.
Accept bytes through a data channel. Never import or execute them to make
the delivery decision. The receiver can run without a model.

1. Keep the approved task and its original check keys. Store the score
   scale, threshold and expected test count in trusted settings before
   measurement. Use explicit `None` only for a metric outside the agreement.
2. After review, pin the artifact digest separately from the method lock.
   Bind the destination and the earliest valid evidence time. On resume,
   retrieve the same contract. Changes need a new review.
3. Hold an exclusive lease on a private local directory. The receiver
   verifies its live claim, measures the approved candidate and calls
   [delivery](../../tools/artifact_delivery.py) under that lease.

```python
from tools.artifact_delivery import Contract, receive
from tools.decision_scope import Requirements

def stage_file(order, collect_after_reads, claim_is_current, observe_candidate, notify):
    requirements = Requirements(order.maximum, order.threshold, order.test_total)
    contract = Contract(order.root, order.approval, order.digest,
                        order.destination, requirements, order.since)
    return receive(contract=contract, task=order.task, collect=collect_after_reads,
                   verify_claim=claim_is_current, measure=observe_candidate,
                   progress=notify)
```

The receiver owns all callbacks. Only `collect_after_reads(prepared)` may
launch a worker. Pass the verified sources to that worker and return its
output as inert bytes. Keep the worker stream private. Send the coordinator's
progress frame to a separate channel. It cannot authorize a delivery.
The receiver reads the required procedures and checks authority before
notification, repeats those checks before collection and checks again at
delivery. For bytes already collected, `deliver` checks delivery only.

The claim callback checks the whole
contract against the receiver's current authorization. The measurement
callback gets the task, digest and bytes and returns `Measurements` with
independent observations, a `Score` and a `Tally` where required. Check
every mandatory release condition, including any separate eligibility
decision, in the corresponding original observation. Tests and scores
never change the task denominator.

An incomplete result returns `withheld`. Invalid inputs and authority
failures raise errors. A successful result reports `created` or verifies
identical bytes as `already-present`. A different file is never replaced.
After interruption inspect any existing output and reconcile ownership
before retrying. Local atomic creation requires hard links. This interface
does not sandbox other processes, publish remotely, or attest to native
model behavior. See [the filesystem tests](../../tests/test_artifact_delivery.py).

### Measure one observable outcome

Run this example from the checkout root. It checks only that the public
overview contains nonempty UTF-8 text. It leaves the checkout untouched.

```python
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tools.delivery import Check, Observation, Task, assess

path = Path("README.md")
check = Check("read", "editor", "static", path.name, "reader", inputs=(path.name,))
task = Task("manual", "publish", 1, "Provide a readable overview", (check,))
candidate = sha256(path.read_bytes()).hexdigest()
start = datetime.now(timezone.utc)
data = path.read_bytes()
digest = sha256(data).hexdigest()
row = Observation(task.pin, "read", digest, "static", path.name, "reader",
                  datetime.now(timezone.utc), digest, bool(data.decode("utf-8").strip()))
print(assess(task, candidate, since=start, now=datetime.now(timezone.utc),
             observe=lambda: (row,)))
```

In a product, the receiver owns `observe` and the pass criteria. Fetch the
current observations from an independent source. Verify their origin, recorded
actions and results before yielding rows. A worker-supplied callback, a receipt
name or a typed row alone proves nothing. For browser checks, observe the real
target, role, viewport, ordered steps and resulting state. Never copy expected
values into missing fields. Use `runtime` for live services.

Bind the candidate to all relevant inputs, including settings. Set `since` to
the latest relevant change, freshness deadline or new live session start,
whichever is later. Use timezone-aware timestamps. Each row needs its own
receipt identity. Scope a shared report by its independently verified row.
Reject a missing, reused, stale or conflicting result. A raised exception or
unavailable observer leaves the affected scope unverified.

Use `passed`, `total`, `percent` and the owners and reasons in `remaining` for
the Status Card. Name the next action that would resolve each gap. Report
complete only when `complete` is true and every required outcome was in scope.

### Control rework and recover safely

- Declare dependencies in `Check.inputs`, including callers, generated assets,
  configuration and data versions. Compare each affected behavior with the
  original goal before merging overlapping edits. A later request does not
  silently revoke an earlier one. Retain both paths or record the owner's
  decision when they genuinely conflict.
- Without observations, `recheck(task, changed)` plans conservatively.
  With a trusted snapshot, use `pending_checks` below. The receiver may
  designate a completed measurement of a fixed run as reusable. A current
  login, permission, service status or resource release always needs a live
  observation. Pass `()` for no changes and `None` for unknown impact.
  Missing inputs, unknown changes and invalid receipts cannot skip work.
- Keep local acceptance, release readiness and any reported incident distinct.
  When the agreed scope is local, trace each report to the action, symptom
  and available facts. Mark inferred causes and conflicting evidence. Test
  fixes on authorized local data. Leave the remote outcome unknown until
  confirmed. Do not invent a replica or require access to an excluded site.
- Pass only pending keys to `recover`. Map each blocked key to its primary
  missing prerequisite. Include dependent checks. Use the same blocker key
  for a shared problem. Continue the independent checks in `continue`.
- Keep attempts and already asked keys across handoffs for the same incident.
  Set a retry limit and name only authorized safe repairs in `retryable`.
  Record each attempt before dispatch. Change strategy after a repeated
  failure. A limit of zero disables automatic retries.
- If a write may have succeeded, mark its blocker `uncertain`. Read back the
  target or receipt before any replay. Ask once for an unresolved dependency
  and record it in `asked`. A changed prerequisite starts a new incident.
  Decisions describe next steps. They grant no permission.

```python
from tools.delivery import pending_checks, recover


def plan_follow_up(task, candidate, since, now, read_verified, changed, fixed_runs=()):
    return pending_checks(task, candidate, since=since, now=now, observe=read_verified,
                          changed=changed, reusable=fixed_runs)

blocked = {"read": "file access"}
print(recover(task, ("read",), blocked)["actions"])  # ask
print(recover(task, ("read",), blocked, asked=("file access",))["actions"])  # wait
```
