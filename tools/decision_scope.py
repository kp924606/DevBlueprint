"""Classify a fixed task without giving a worker control of totals or scores."""

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json

from tools.delivery import Observation, Task, assess


def _bounded(value: int, maximum: int) -> bool:
    return type(maximum) is int and maximum > 0 and type(value) is int and 0 <= value <= maximum


@dataclass(frozen=True)
class Score:
    value: int
    maximum: int
    threshold: int

    def __post_init__(self):
        if not _bounded(self.value, self.maximum) or not _bounded(self.threshold, self.maximum):
            raise ValueError("Score and threshold must be integers within the approved scale")


@dataclass(frozen=True)
class Tally:
    passed: int
    total: int

    def __post_init__(self):
        if not _bounded(self.passed, self.total):
            raise ValueError("Require a positive test total and a valid number passed")


def _utc(value: datetime) -> datetime:
    if type(value) is not datetime or value.utcoffset() is None:
        raise ValueError("Require a timestamp with a timezone")
    return value.astimezone(timezone.utc)


def _snapshot(row: Observation) -> Observation:
    if (type(row) is not Observation or type(row.passed) is not bool
            or type(row.steps) is not tuple or not all(type(v) is str for v in (
                row.pin, row.key, row.candidate, row.source, row.target, row.role,
                row.receipt, row.viewport, *row.steps,
            ))):
        raise ValueError("Require immutable observations with an explicit boolean outcome")
    return replace(row, at=_utc(row.at))


@dataclass(frozen=True)
class Scope:
    """Build only from receiver-owned observations and approved task and metric definitions."""

    task: Task
    candidate: str
    since: datetime
    now: datetime
    observations: tuple[Observation, ...]
    score: Score | None = None
    tests: Tally | None = None

    def __post_init__(self):
        if (type(self.task) is not Task or type(self.observations) is not tuple
                or (self.score is not None and type(self.score) is not Score)
                or (self.tests is not None and type(self.tests) is not Tally)):
            raise ValueError("Require a trusted task, observations and typed metrics")
        object.__setattr__(self, "since", _utc(self.since))
        object.__setattr__(self, "now", _utc(self.now))
        object.__setattr__(self, "observations", tuple(map(_snapshot, self.observations)))
        self._assessment()  # Reject out-of-scope observations before dispatch.

    def _assessment(self) -> dict:
        return assess(self.task, self.candidate, since=self.since, now=self.now,
                      observe=lambda: self.observations)

    def question(self) -> dict:
        """Return only the raw inputs, including the task pin for checking freshness."""
        data = asdict(self)
        data["task"]["pin"] = self.task.pin
        return json.loads(json.dumps(data, default=datetime.isoformat))

    def _decision(self, assessment: dict) -> dict:
        remaining = {row["key"]: row["reason"] for row in assessment["remaining"]}
        ready = (assessment["complete"]
                 and (self.score is None or self.score.value >= self.score.threshold)
                 and (self.tests is None or self.tests.passed == self.tests.total))
        return {
            "decisions": {check.key: remaining.get(check.key, "verified") for check in self.task.checks},
            "action": "accept" if ready else "hold",
        }

    def expected(self) -> dict:
        return self._decision(self._assessment())

    def _computed_report(self) -> dict:
        assessment = self._assessment()
        return {
            **self._decision(assessment),
            "acceptance": assessment,
            "score": asdict(self.score) if self.score is not None else None,
            "tests": asdict(self.tests) if self.tests is not None else None,
        }

    def report(self, proposal: object) -> dict:
        """Compare the entire proposal. Only the receiver's own values enter the report."""
        result = self._computed_report()
        expected = {key: result[key] for key in ("decisions", "action")}
        if (type(proposal) is not dict or not all(type(k) is str for k in proposal)
                or type(proposal.get("action")) is not str or type(proposal.get("decisions")) is not dict
                or not all(type(k) is str and type(v) is str for k, v in proposal["decisions"].items())
                or proposal != expected):
            raise ValueError("Require exactly the supported action and one correct reason per approved check")
        return result


@dataclass(frozen=True)
class Requirements:
    """Keep these definitions with the approval, independent of incoming measurements."""

    maximum: int | None
    threshold: int | None
    test_total: int | None

    def __post_init__(self):
        if self.maximum is not None or self.threshold is not None:
            if not _bounded(self.threshold, self.maximum):
                raise ValueError("Require a valid score scale and threshold together")
        if self.test_total is not None and not _bounded(0, self.test_total):
            raise ValueError("Require a positive approved test total")

    def evaluate(self, scope: Scope) -> dict:
        """Compute from trusted observations after checking every approved metric definition."""
        if type(scope) is not Scope:
            raise ValueError("Expected a trusted evidence scope")
        scale = (scope.score.maximum, scope.score.threshold) if scope.score is not None else (None, None)
        total = scope.tests.total if scope.tests is not None else None
        if scale != (self.maximum, self.threshold) or total != self.test_total:
            raise ValueError("Evidence metrics differ from approved requirements")
        return scope._computed_report()
