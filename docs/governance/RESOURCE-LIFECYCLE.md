# Account for resources before handoff

Track each workload separately, even when workloads share a host. The
[policy schema](../../config/agent-resource-lifecycle.schema.json) controls
what can stay active in each phase. An observation describes what happened.
Neither the policy nor an observation authorizes a release.

## Pick a policy

Use stable, project-defined names. For example, permit a worker lease at a
checkpoint and require release at finish.

```json
{
  "schema_version": 1,
  "phases": {
    "finish": {"allow_retained": false},
    "checkpoint": {"allow_retained": true, "retained_kinds": ["worker"]}
  }
}
```

When retention is enabled, omitting `retained_kinds` permits any kind. An
empty list permits none. A retained resource needs a successor, a reason
and a future expiry with a UTC offset. Expiry calls for a fresh check.
It never proves a resource has stopped.

## Verify a scope

1. Before launch, record the owner, run and endpoint outside any disposable
   worktree. Add exact identities as soon as they are known, even if startup
   later fails. Include child resources. Keep the controls until release.
2. Establish the complete expected set from those records and independent
   discovery at that endpoint. Preserve the records of released resources.
   If discovery fails, use `expected=None`. Never derive the expected set
   from the observations you are evaluating.
3. Observe every identity in that scope. Use `released` only after observing
   release. Use `unknown` for an uncertain state or identity. Compare all
   observations with the inventory, including any unexpected observations.

```python
from datetime import datetime, timezone

from tools.agent_resource_lifecycle import ResourceObservation, closeout_report


def finish_report(policy, expected_pairs, observed_rows):
    return closeout_report(
        policy, "finish",
        [ResourceObservation(kind, key, state) for kind, key, state in observed_rows],
        datetime.now(timezone.utc),
        expected=expected_pairs,
    )
```

Check the report's top-level `ready`. Surface both the report and resource
`reason` and `next_action` fields when present. The evaluator rejects duplicate
identities, invalid policy and unknown phases.

**Migration.** Existing four-argument calls still return reports. They now
return `ready=False` with `inventory_unverified`. Supply a separate iterable
of unique `(kind, resource_id)` tuples. Use `expected=[]` only after verifying
that the scope had no resources. Missing or extra observations block closeout
even if every reported resource is marked released.

## Release within an authorized scope

Use [resource_closeout](../../tools/resource_closeout.py) with the host's
own adapter and authorized release order. Scope each run to an exact
`ResourceScope(owner, run, endpoint)`. Choose instance identifiers that
distinguish replacements, including a start time or equivalent when a PID,
port, name or path could be reused.

```python
from tools.resource_closeout import reconcile_resources, run_with_closeout


def run_and_close(plan, adapter, work):
    def closeout():
        return reconcile_resources(
            plan.scope,
            plan.approved,
            observe=adapter.observe,
            release=adapter.release,
        )

    return run_with_closeout(work, closeout)
```

- `observe` must query the live endpoint. Return `Inventory.complete=True`
  only for full coverage of that exact scope. Return an incomplete inventory
  or raise on query failure. An empty **live** set after release still requires
  accounting for every original identity in the finish report.
- `release` must recheck identity, ownership, authorization and dependencies
  at the write boundary. Hold an exclusive claim or use a conditional operation.
  If the host cannot provide that guarantee, leave the resource intact.
- `reconcile_resources` observes after each change. It stops on unexpected
  identities or side effects. A retry skips verified absences.
- `run_with_closeout` attempts cleanup on return, nonzero result and exception.
  A cleanup exception retains the work exception as its cause. If a process
  dies before cleanup, recover the original scope from the external records,
  revalidate authority and rerun reconciliation. Preserve neighbors and
  durable evidence. Report work and cleanup separately.

## Keep the reservation until release is confirmed

For a shared quota, persist the unique allocation identity, owner, endpoint
and supervisor generation before the first side effect. Register child
identities as they appear. Keep the release capability with the supervisor
or the host's secure recovery service. Never put it in a worker transcript.

Pass the approved reservation as the last resource and provide an independent
reader. The existing observer must include both the allocation and its live
dependents, even for a failed startup. The reader returns a
`ReleaseReceipt(scope, reservation, "released")` only for a matching final
event and a current check with no pending cleanup or resumed work. A missing
or contradictory event stays unconfirmed. Preserve this check after archival.

```python
from tools.resource_closeout import reconcile_resources


def close_allocation(scope, children, slot, host):
    return reconcile_resources(
        scope, (*children, slot), observe=host.inventory, release=host.release_if_owned,
        reservation=slot, read_receipt=host.current_receipt,
    )
```

If the reply is lost, retain the scope and reconcile again. A verified
absence skips the write. A changed identity or unknown inventory stops it.
A parked allocation may still have live dependents. Never use a free port,
a missing PID, a timeout or a registry flag alone as release evidence.

If the owner disappeared before binding, first verify that no supervisor,
handoff, retained resource, startup or child is outstanding. With explicit
authority, compare the exact original hold and generation again inside the
host transaction. Cancel only the unchanged empty hold and record one
durable receipt. If ownership or state is uncertain, preserve the hold
and use another compatible resource when available.

## Recover an idle reservation from another worker

A trusted recovery worker may return an unused allocation under the host's
recovery policy. Keep the original owner's scope and unique allocation ID.
An expired timer is a reason to inspect the allocation. It grants no release
authority. Use this operation only for an empty reservation.

Have the adapter return `IdleObservation(inventory, revision, observed_at, idle)`.
Set `idle=True` only after checking the full scope for work in progress,
supervisors, listeners, dependents, handoffs and retention. Protect live and
unknown states. The revision must change on every use, renewal, transfer,
restart or retention change, even if the resource is idle again by the next
probe. Use one trusted clock with a UTC offset for all observations.

Save the first idle observation. Keep working elsewhere while the configured
idle interval elapses. Then call the optional helper.

```python
from tools.resource_closeout import reclaim_idle_reservation


def recover(scope, slot, first, host, policy):
    return reclaim_idle_reservation(
        scope, slot, first=first, observe=host.observe_idle,
        release_if_idle=host.release_if_idle, read_receipt=host.current_receipt,
        min_idle=policy.min_idle, max_age=policy.max_probe_age, clock=host.now,
    )
```

Both durations are positive `timedelta` values. The helper requests a fresh
observation and allows at most `max_age` beyond the idle interval. Restart
observation if the window is missed or the revision changes.
Inside `release_if_idle(scope, slot, revision)`, atomically check the current
worker's authority, exact allocation, revision and continued inactivity.
Release only that hold and record its receipt. Never stop a service or delete
retained data through this callback. Return an empty, complete inventory for
the retired allocation on the next probe. Reuse capacity only after the
independent receipt check succeeds. A retry with the original identity skips
the write if the hold is already absent.

See [workspace operations](WORKSPACE.md) for capacity and Git isolation.
