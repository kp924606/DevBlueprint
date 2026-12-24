# Share capacity and isolate Git changes

Use the optional [workspace functions](../../tools/workspace.py) from a
trusted host. They keep no state, allocate nothing and never update a ref.
Choose a single coordinator or a transactional store for shared claims. A
single agent can hold the same scope without a second tool or service.

## Reserve measured capacity

1. Choose integer units per dimension, a workload estimate and headroom from
   project settings. Measure **free** capacity at the actual endpoint.
   Account for startup peaks as well as steady use. Reject missing, failed
   or stale measurements. Recheck even when no other work is registered.
2. Under a lock for that endpoint, read all pending reservations and the
   measurement. Count pending demand only until the same demand is visible
   in the measurement. Keep enough reserved for any remaining startup cost.
3. Use a unique key per attempt and an absolute deadline. Reuse the same key,
   amounts and deadline on retry. The following example runs as written.

```python
from datetime import datetime, timedelta, timezone
from tools.workspace import Reservation, admission

now = datetime.now(timezone.utc)
request = Reservation("build-42", {"memory_mib": 512}, now + timedelta(minutes=2))
result = admission({"memory_mib": 600}, request, now=now, headroom={"memory_mib": 128})
assert result.action == "wait"
assert result.deficits == {"memory_mib": 40}
```

- `reserve` means the host may persist this pending allocation **before**
  releasing the lock. Recheck authority and ownership at launch. On `reuse`,
  find the existing run and check its state before any launch.
- On `wait`, report the deficits. Release the lock, wait for a change or a
  bounded delay, then remeasure. Use a fair queue if demand persists. Keep
  independent work moving. Pass `cancelled=True` for a cancelled request.
- On `cancel` or `expired`, withdraw only that request's unconsumed hold.
  Only never-started holds may expire automatically. Check an uncertain
  startup before releasing capacity or launching again. Track live resources
  until [observed closeout](RESOURCE-LIFECYCLE.md), even after a crash.

Store active holds separately from historical evidence. Retain evidence
outside disposable checkouts. Compact completed entries under the same
coordination lock. Treat storage size as a maintenance signal. If a store
cannot safely accept a reservation, stop allocation and report why. Test
recovery from a backup without overwriting live work.

## Choose a compatible bundle

Use the same decision for a single agent or a team. Give each endpoint,
partition or port a physical identity. A reader can share a stable snapshot.
Treat a side effect, even on a nominal read path, as a write. Include all
identities needed together in one `Bundle`. List compatible choices in
preference order. Reserve the whole result or none of it.

```python
from datetime import datetime, timedelta, timezone
from tools.workspace import Bundle, Reservation, choose_candidate

now = datetime.now(timezone.utc)
deadline = now + timedelta(minutes=2)
current = Bundle(Reservation("view", {"node/ram": 1}, deadline),
                 reads=frozenset({"site/a"}))
hold = Reservation("edit", {"node/ram": 2}, deadline)
options = [Bundle(hold, writes=frozenset({site})) for site in ("site/a", "site/b")]
decision, chosen = choose_candidate({"node/ram": 5}, options, now=now, active=[current])
assert decision.action == "reserve" and chosen == options[1]
```

Use a single transaction covering all choices. Count aliases of a shared
quota under the same dimension. Supply every dimension the choice uses.
Pass unconsumed holds as `pending` and observed running work as `active`
with consumption already deducted from free capacity. Keep live or uncertain
claims protected even past their deadline. Pass preceding, uncancelled
requests as `earlier` so late readers cannot overtake a waiting writer.
Remove cancelled tickets promptly. Retry with the original key and bundle.
A missing measurement excludes that option. On `wait`, release the lock
and remeasure. On `reuse`, inspect the existing run without starting another.

Persist the chosen reservation before leaving the transaction. Verify the
actual endpoint and bind exclusively before use. If another process won the
port, leave it running. After confirming no launch and withdrawing only your
own unused hold, try another choice. Reconcile an uncertain launch first.

## Split a demand across checkouts

Use [plan_claim](../../tools/workspace.py) in the transaction that owns the
complete set of occupied keys. Each worker has its own authenticated grant,
even when they share a demand. Use a unique attempt key for each worker.

```python
from tools.workspace import plan_claim

def plan(root, occupied):
    return plan_claim(root, "catalog", ["src/list.py", "tests/test_list.py"],
                      shared=["database/catalog"], held=occupied, allow_partial=True)
```

Supply the absolute physical Git checkout root and repository-relative file
names. The checkout identity is local to one machine. Each file and delivery
belongs to one checkout. Include canonical shared keys for external writes.
Provide every conflicting read, write and earlier claim in `held`. Persist
exactly `writes` and edit only `ready` after the grant succeeds. Omit
`allow_partial` for atomic work. A busy shared key always blocks the bundle.
Recheck physical identity and permissions before writing. A plan is a snapshot.

Use the same scheduler and key conventions for all hosts. A host on a different
machine needs a common mapping for shared storage. Do not infer ownership from
a matching demand name. Keep separate source commits and receipts. Resolve
overlapping lines when building the integration candidate, then verify both
workers' outcomes.

## Dispatch a queue

[dispatch](../../tools/scheduling.py) visits all tickets in arrival order.
The caller supplies one coherent sample and commits the returned grants and
remaining queue atomically. A startup costs only the part of its peak still
absent from measured usage. In this example the machine reports eight free
memory units, two of the first job's four units are already visible, and
one unit is held back for the host.

```python
from datetime import UTC, datetime, timedelta
from tools.scheduling import Measurement, Ticket, dispatch
from tools.workspace import Bundle, Reservation

now = datetime.now(UTC)
deadline = now + timedelta(minutes=2)
def build(name):
    return Bundle(Reservation(name, {"ram": 4}, deadline), writes=frozenset({name}))

batch = dispatch(
    [Ticket((build("second"),)), Ticket((build("third"),))],
    Measurement(now, {"ram": 8}, visible={"first": {"ram": 2}}),
    now=now, max_age=timedelta(seconds=5), starting=[build("first")], headroom={"ram": 1},
)
assert [d.action for d in batch.decisions] == ["reserve", "wait"]
assert batch.decisions[1].deficits == {"ram": 3}
```

Choose time limits and units from the host policy. Attribute visible usage
only to an independently identified run and only once. Omit uncertain credits.
Use `pending` for unstarted holds, `starting` for starts or uncertain launches,
and `active` once the full cost is reflected. Give cancelled keys to
`cancelled`. Withdraw only verified unstarted holds. Use
[observed recovery](RESOURCE-LIFECYCLE.md) for interrupted starts.

Keep `batch.waiting` intact ahead of new arrivals. A later grant may use
spare capacity once. Subsequent rounds protect the earlier ticket's short
dimensions even across bottleneck changes until it runs, expires or is cancelled.
A disjoint job can still run. A `conflict` names blocking attempt keys.
`capacity` reports available units after reservations, requested units,
deficits and known holds. `unmeasured` and `stale` require a fresh probe.
No action permits exceeding the measured budget.

For automatic retries call `serve(tickets, step=step, changes=wait_for_change,
poll_seconds=interval, notices=notices)`. The host's `step` reads a fresh
sample, calls `dispatch`, commits the result and hands independent grants to
workers. It returns the batch. Outside the lock, `changes(seconds)` waits
until the next event or the supplied timeout. The host can consume the
`SimpleQueue` notices asynchronously. Show the first wait, the limiting
resource, the retry interval and a cancellation option. Continue safe work
and retry without waiting for a reply. A timeout ends that attempt. Never
treat silence as approval to revoke another worker's grant.

## Borrow a live resource first

Before requesting a new instance for a read, call
[read_existing](../../tools/shared_read.py) with candidate endpoint IDs,
`lease` and `inspect`. The host supplies an authorized, nonblocking read
lease covering the whole operation. Charge its incremental cost. Yield
`False` for busy endpoints and return `None` for unavailable ones.

The probe must establish endpoint, run identity and health. Report a revision
only after checking the actual running version and clean sources. With
`revision` and `read`, only a matching stable instance may serve the
read-only callback. With neither, the call checks health and returns only a
run ID. This cannot certify a revision. Recheck the caller's revision before
accepting a product result. A changed instance invalidates the result.
Do not replay a started operation or stop a borrowed instance. Use an
isolated environment for writes or incompatible data.

## Review an isolated Git candidate

1. Give concurrent writers separate checkouts or serialize shared edits.
   Keep personal configuration, credentials and mutable tools outside the
   candidate. Never copy updates into a peer's dirty tree. Leave existing
   drafts, staged files, operations and services intact.
2. In a clean checkout, start from a trusted destination commit. Inspect
   the complete proposed change including same-file hunks, generated files,
   modes and deletions. Stage only approved content. Build and test the exact
   integration candidate in isolation. If approval to commit is pending,
   keep the proposed diff local and defer the commit check.
3. After authorization, record the reviewed commit, full destination ref,
   destination commit, absolute candidate root and digest of the approved
   tool from trusted review. For a tool set, use a verified manifest and
   check its members separately. Resolve the actual tool on **every** entry
   path, including old branches. Reject local fallbacks with stale versions.
4. Under a claim, refresh the destination from the authorized source.
   Compare the current checkout and installed tool with that independent pin.

```python
from tools.workspace import GitApproval, review_workspace


def check_candidate(root, review, installed_tool):
    pin = GitApproval(root, review.commit, review.ref, review.base, review.tool_sha256)
    return review_workspace(pin, tool=installed_tool)
```

Use absolute `Path` objects. The check needs a trusted Git binary and
checkout, a full non-sparse index and no inherited Git path overrides.
It checks local Git state only. It does not authenticate a remote, sandbox
an executable or inspect ignored build outputs. Start from a clean checkout
without such outputs. Use a separate environment for untrusted code.

Any returned reason means the candidate needs attention. Preserve unknown
or interrupted operations. Identify the owner, inspect status and history,
and use Git's supported recovery commands only with authorization. Never
delete operation markers to make a check pass. On drift, rebuild against
the new target and repeat affected checks and review. Keep the previous
verified tool available for authorized rollback.

An empty tuple describes one instant. Recheck the claim, actual remote
destination, commit and tool at the write boundary. Use the server's atomic
expected-old-ref check and restrict publication to the reviewed commit.
If the host cannot enforce the required conditions, leave publication
pending. After an uncertain write, read the destination before any retry.
Verify the published contents separately from the local candidate.
