"""Ordered admission for one host transaction. No processes or storage are created."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from math import isfinite
from queue import SimpleQueue
from types import MappingProxyType

from tools.workspace import Bundle, _validate_units, choose_candidate


@dataclass(frozen=True)
class Measurement:
    at: datetime
    free: Mapping[str, int]
    # Only usage attributed to this exact starting run in this same sample.
    visible: Mapping[str, Mapping[str, int]] = field(default_factory=dict)

    def __post_init__(self):
        _validate_units(self.free)
        for usage in self.visible.values():
            _validate_units(usage)
        object.__setattr__(self, "free", MappingProxyType(dict(self.free)))
        object.__setattr__(self, "visible", MappingProxyType({
            key: MappingProxyType(dict(usage)) for key, usage in self.visible.items()
        }))


@dataclass(frozen=True)
class Ticket:
    choices: tuple[Bundle, ...]
    protected: frozenset[str] = frozenset()

    def __post_init__(self):
        if not isinstance(self.choices, tuple) or not self.choices:
            raise ValueError("Provide at least one candidate")
        for bundle in self.choices:
            if (bundle.reservation.key != self.key or bundle.reservation.expires_at != self.deadline
                    or not any(bundle.reservation.units.values())):
                raise ValueError("Use one key and deadline and a positive cost per candidate")

    @property
    def key(self):
        return self.choices[0].reservation.key

    @property
    def deadline(self):
        return self.choices[0].reservation.expires_at


@dataclass(frozen=True)
class Decision:
    key: str
    action: str
    chosen: Bundle | None = None
    reason: str = ""
    blockers: tuple[str, ...] = ()
    available: dict[str, int] = field(default_factory=dict)
    required: dict[str, int] = field(default_factory=dict)
    deficits: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Batch:
    decisions: tuple[Decision, ...]
    waiting: tuple[Ticket, ...]


def dispatch(
    queue: Iterable[Ticket], sample: Measurement, *, now: datetime, max_age: timedelta,
    pending: Iterable[Bundle] = (), starting: Iterable[Bundle] = (), active: Iterable[Bundle] = (),
    headroom: Mapping[str, int] | None = None, cancelled: Iterable[str] = (),
) -> Batch:
    """Visit all tickets in order. Commit the new holds and waiting order together.

    Pending means known never started. Starting and active remain exclusive
    until verified release. Free capacity already accounts for active runs.
    """
    if now.utcoffset() is None or sample.at.utcoffset() is None or max_age <= timedelta(0):
        raise ValueError("Use offset-aware times and a positive measurement lifetime")
    now = now.astimezone(UTC)
    fresh = timedelta(0) <= now - sample.at.astimezone(UTC) < max_age
    free = sample.free
    guard = {} if headroom is None else dict(headroom)
    _validate_units(guard)
    pending, starting, active = list(pending), tuple(starting), tuple(active)
    held = [*starting, *active]
    by_key = {b.reservation.key: b for b in (*pending, *held)}
    if len(by_key) != len(pending) + len(held):
        raise ValueError("Each reservation must have exactly one lifecycle state")
    cancelled = set(cancelled)
    queue = tuple(queue)
    if len({t.key for t in queue}) != len(queue):
        raise ValueError("Duplicate ticket")
    pending = [b for b in pending if b.reservation.expires_at > now and b.reservation.key not in cancelled]
    costs = {}
    for bundle in starting:
        hold = bundle.reservation
        used = sample.visible.get(hold.key, {})
        costs[hold.key] = {k: max(0, v - used.get(k, 0)) for k, v in hold.units.items()}

    decisions = []
    waiting = {}
    earlier = []
    # One successful backfill gives the older ticket first call on the
    # contested dimensions. Protect only its cost, leaving surplus usable.
    shortfalls = {}

    def protect(key, keys):
        ticket, choice = waiting[key]
        protected = ticket.protected | frozenset(keys)
        waiting[key] = replace(ticket, protected=protected), choice
        costs[key] = {k: choice.reservation.units[k] for k in protected}

    for ticket in queue:
        key = ticket.key
        prior = by_key.get(key)
        if key in cancelled:
            decisions.append(Decision(key, "cancel"))
            continue
        if prior and prior not in ticket.choices:
            raise ValueError("Reconcile the original reservation before changing it")
        if prior and prior in held:
            decisions.append(Decision(key, "reuse", prior))
            continue
        if ticket.deadline <= now:
            decisions.append(Decision(key, "expired"))
            continue
        if not fresh:
            decisions.append(Decision(key, "wait", reason="stale"))
            waiting[key] = ticket, None
            continue

        reserved = dict(guard)
        for amounts in costs.values():
            for dimension, value in amounts.items():
                reserved[dimension] = reserved.get(dimension, 0) + value
        choices = (prior,) if prior else ticket.choices
        result, chosen = choose_candidate(free, choices, now=now, pending=pending, active=held,
                                          earlier=earlier, headroom=reserved)
        if chosen:
            decisions.append(Decision(key, result.action, chosen))
            if result.action == "reserve":
                pending.append(chosen)
                for older, deficit in shortfalls.items():
                    shared = [k for k in deficit if chosen.reservation.units.get(k, 0)]
                    if shared:
                        protect(older, shared)
            continue

        # Explain the first measured, unblocked option if one exists.
        blockers = [*held, *(b for b in pending if b != prior)]
        if not prior:
            blockers.extend(earlier)
        choice = next((b for b in choices if b.reservation.units.keys() <= free.keys()
                       and not any(b.conflicts(other) for other in blockers)), choices[0])
        required = dict(choice.reservation.units)
        conflicts = tuple(dict.fromkeys(b.reservation.key for b in blockers if choice.conflicts(b)))
        amounts = {**costs, **{b.reservation.key: b.reservation.units for b in pending if b != prior}}
        available = {k: free[k] - guard.get(k, 0) - sum(m.get(k, 0) for m in amounts.values())
                     for k in required if k in free}
        deficits = {k: required[k] - v for k, v in available.items() if required[k] > v}
        reason = "conflict" if conflicts else "unmeasured" if required.keys() - free.keys() else "capacity"
        owners = conflicts or tuple(owner for owner, m in amounts.items() if any(m.get(k) for k in deficits))
        decisions.append(Decision(key, "wait", reason=reason, blockers=owners, available=available,
                                  required=required, deficits=deficits))
        waiting[key] = replace(ticket, protected=frozenset()), choice
        if not prior:
            earlier.append(choice)
            if reason == "capacity":
                shortfalls[key] = deficits
                # Keep earned priority when a second bottleneck appears.
                protect(key, ticket.protected.intersection(required))

    return Batch(tuple(decisions), tuple(t for t, _ in waiting.values()))


def serve(
    queue: Iterable[Ticket], *, step: Callable[[tuple[Ticket, ...]], Batch],
    changes: Callable[[float], object], poll_seconds: float, notices: SimpleQueue,
) -> None:
    """Run the coordinator loop. The host commits each step and queues its grants.

    changes(timeout) waits outside the transaction for a change or timeout.
    A UI can consume notices independently. No reply is required for progress.
    """
    if isinstance(poll_seconds, bool) or not isfinite(poll_seconds) or poll_seconds <= 0:
        raise ValueError("Use a finite positive retry interval")
    waiting = tuple(queue)
    notified = {}
    while waiting:
        batch = step(waiting)
        waiting = batch.waiting
        for decision in batch.decisions:
            if decision.action == "wait" and notified.get(decision.key) != decision.reason:
                notices.put(decision)
                notified[decision.key] = decision.reason
        if waiting:
            deadline = min(t.deadline for t in waiting)
            delay = (deadline - datetime.now(UTC)).total_seconds()
            if delay > 0:
                changes(min(delay, poll_seconds))
