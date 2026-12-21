"""Evaluate a pinned scope from observations supplied by a trusted receiver."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import KW_ONLY, asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json


def _text(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def _strings(values: tuple[str, ...]) -> bool:
    return type(values) is tuple and all(map(_text, values))


@dataclass(frozen=True)
class Check:
    key: str
    owner: str
    source: str
    target: str
    role: str
    _: KW_ONLY
    steps: tuple[str, ...] = ()
    viewport: str = ""
    inputs: tuple[str, ...] = ()

    def __post_init__(self):
        if not all(map(_text, (self.key, self.owner, self.target, self.role))):
            raise ValueError("Every check needs a key, owner, target and role")
        if not _strings(self.steps) or not _strings(self.inputs):
            raise ValueError("Use tuples of nonempty steps and dependencies")
        if not _text(self.source) or self.source not in ("static", "runtime", "browser"):
            raise ValueError("Unsupported evidence source")
        if self.source == "browser":
            if not self.steps or not _text(self.viewport):
                raise ValueError("Browser checks need a viewport and ordered interactions")
        elif self.viewport != "":
            raise ValueError("Only browser checks have a viewport")


@dataclass(frozen=True)
class Task:
    project: str
    demand: str
    revision: int
    goal: str
    checks: tuple[Check, ...]
    _: KW_ONLY
    constraints: tuple[str, ...] = ()
    preferences: tuple[str, ...] = ()

    def __post_init__(self):
        if not all(map(_text, (self.project, self.demand, self.goal))):
            raise ValueError("A task needs a project, demand and goal")
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("Use a positive integer for revision")
        if not _strings(self.constraints) or not _strings(self.preferences):
            raise ValueError("Use tuples of nonempty constraints and preferences")
        if type(self.checks) is not tuple or not self.checks or not all(
            type(check) is Check for check in self.checks
        ):
            raise ValueError("Supply a nonempty tuple of checks")
        if len({check.key for check in self.checks}) != len(self.checks):
            raise ValueError("Check keys must be unique")

    @property
    def pin(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Observation:
    pin: str
    key: str
    candidate: str
    source: str
    target: str
    role: str
    at: datetime
    receipt: str
    passed: bool
    _: KW_ONLY
    steps: tuple[str, ...] = ()
    viewport: str = ""


def resume(
    task: Task, pin: str, *, verify_claim: Callable[[Task], bool] | None = None,
) -> Task:
    """Compare an incoming pin with the receiver's current task, without transferring grants."""
    if not _text(pin) or pin != task.pin:
        raise ValueError("Select the original demand and reconcile the current revision")
    if verify_claim is not None and verify_claim(task) is not True:
        raise PermissionError("The current worker does not hold a verified claim")
    return task


def _aware(at: datetime) -> bool:
    return isinstance(at, datetime) and at.utcoffset() is not None


def _reason(
    check: Check, row: Observation, pin: str, candidate: str, since: datetime, now: datetime,
) -> str | None:
    if row.pin != pin or row.candidate != candidate:
        return "scope_changed"
    if (row.source, row.target, row.role, row.steps, row.viewport) != (
        check.source, check.target, check.role, check.steps, check.viewport
    ):
        return "wrong_context"
    if not _aware(row.at) or not since <= row.at.astimezone(timezone.utc) <= now:
        return "outside_window"
    return None if row.passed is True else "not_passed"


def assess(
    task: Task, candidate: str, *, since: datetime, now: datetime,
    observe: Callable[[], Iterable[Observation]],
) -> dict[str, object]:
    """Read one current snapshot. Never accept a producer's submitted verdict as observe."""
    if not _text(candidate) or not _aware(since) or not _aware(now):
        raise ValueError("Supply a candidate and timezone-aware observation window")
    since, now = since.astimezone(timezone.utc), now.astimezone(timezone.utc)
    if since > now:
        raise ValueError("Invalid observation window")
    by_key: dict[str, list[Observation]] = {check.key: [] for check in task.checks}
    receipts = Counter()
    for row in observe():
        if type(row) is not Observation or not _text(row.key) or row.key not in by_key:
            raise ValueError("Observation outside the agreed scope")
        by_key[row.key].append(row)
        if _text(row.receipt):
            receipts[row.receipt] += 1

    pin = task.pin
    remaining = []
    for check in task.checks:
        rows = by_key[check.key]
        if not rows:
            reason = "missing"
        elif len(rows) != 1:
            reason = "conflicting_observations"
        elif not _text(rows[0].receipt) or receipts[rows[0].receipt] != 1:
            reason = "missing_or_reused_receipt"
        else:
            reason = _reason(check, rows[0], pin, candidate, since, now)
        if reason:
            remaining.append({"key": check.key, "owner": check.owner, "reason": reason})
    total = len(task.checks)
    passed = total - len(remaining)
    return {
        "complete": not remaining, "passed": passed, "total": total,
        "percent": passed * 10_000 // total / 100, "remaining": remaining,
    }


def recheck(task: Task, changed: tuple[str, ...] | None) -> tuple[str, ...]:
    """Plan checks to run. This does not turn prior receipts into fresh observations."""
    return _affected(task, changed, ())


def _affected(task: Task, changed: tuple[str, ...] | None, reusable: tuple[str, ...]) -> tuple[str, ...]:
    if changed is not None and not _strings(changed):
        raise ValueError("Supply changed input keys or None for unknown impact")
    known = {name for check in task.checks for name in check.inputs}
    changes = set(changed or ())
    full = changed is None or not changes.issubset(known)
    return tuple(
        check.key for check in task.checks
        if full or not check.inputs or changes.intersection(check.inputs)
        or (check.source != "static" and check.key not in reusable)
    )


def pending_checks(
    task: Task, candidate: str, *, changed: tuple[str, ...] | None,
    since: datetime, now: datetime, observe: Callable[[], Iterable[Observation]],
    reusable: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Plan only missing, invalid, affected or current-state checks for this candidate.

    The receiver may explicitly retain measurements of a fixed run. Live state
    still needs observation. This plan never alters an observation or a verdict.
    """
    if not _strings(reusable) or not set(reusable).issubset(check.key for check in task.checks):
        raise ValueError("Only known checks may be designated reusable")
    pending = set(_affected(task, changed, reusable))
    report = assess(task, candidate, since=since, now=now, observe=observe)
    pending.update(row["key"] for row in report["remaining"])
    return tuple(check.key for check in task.checks if check.key in pending)


def recover(
    task: Task, pending: tuple[str, ...], blocked: Mapping[str, str], *,
    asked: tuple[str, ...] = (), uncertain: tuple[str, ...] = (),
    retryable: tuple[str, ...] = (), retry_limit: int = 0,
    attempts: Mapping[str, int] | None = None,
) -> dict[str, object]:
    """Plan work for the current snapshot. The caller enforces grants and counts attempts."""
    if not all(_strings(group) for group in (pending, asked, uncertain, retryable)):
        raise ValueError("Supply tuples of work and blocker keys")
    keys = tuple(check.key for check in task.checks)
    if len(set(pending)) != len(pending) or not set(pending).issubset(keys):
        raise ValueError("Pending checks must belong to this task exactly once")
    if not set(blocked).issubset(pending) or not all(map(_text, blocked.values())):
        raise ValueError("Map pending checks to their current blocker")
    counts = {} if attempts is None else attempts
    if type(retry_limit) is not int or retry_limit < 0 or any(
        not _text(key) or type(count) is not int or count < 0 for key, count in counts.items()
    ):
        raise ValueError("Attempt counts and limits must be nonnegative integers")

    actions = {}
    for blocker in dict.fromkeys(blocked[key] for key in keys if key in blocked):
        if blocker in uncertain:
            actions[blocker] = "reconcile"
        elif blocker in asked:
            actions[blocker] = "wait"
        elif blocker in retryable and counts.get(blocker, 0) < retry_limit:
            actions[blocker] = "retry"
        else:
            actions[blocker] = "ask"
    return {
        "continue": tuple(key for key in keys if key in pending and key not in blocked),
        "actions": actions,
    }
