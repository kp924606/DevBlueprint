"""Compare observed behavior with a product team's independent expectations."""

from collections.abc import Mapping, Set
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType


def _name(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _names(values: object) -> bool:
    return isinstance(values, Set) and all(map(_name, values))


def _number(value: object) -> bool:
    return type(value) is int or (type(value) is float and isfinite(value))


def priority_score(ratings: Mapping[str, int], weights: Mapping[str, int]) -> float:
    """Return a planning estimate on a 20 to 100 scale."""
    if not isinstance(weights, Mapping) or not isinstance(ratings, Mapping) or ratings.keys() != weights.keys():
        raise ValueError("The rating keys must match the configured dimensions")
    if not all(map(_name, weights)) or not all(type(w) is int and w > 0 for w in weights.values()):
        raise ValueError("Weights require named dimensions and positive integer percentages")
    if sum(weights.values()) != 100 or not all(type(r) is int and 1 <= r <= 5 for r in ratings.values()):
        raise ValueError("Weights must total 100 and ratings must be integers from 1 to 5")
    return sum(ratings[name] * weight for name, weight in weights.items()) / 5


def benefit_delta(baseline: float, observed: float, *, direction: str) -> float:
    """Return the change in the metric's own units. Positive means better."""
    if not _number(baseline) or not _number(observed) or direction not in ("increase", "decrease"):
        raise ValueError("Specify two finite measurements and the intended direction")
    delta = observed - baseline if direction == "increase" else baseline - observed
    if not _number(delta):
        raise ValueError("Metric change must be finite")
    return delta


def dispatch_issues(
    configured: str | None, required: Set[str], grants: Mapping[str, Set[str]], calls: tuple[str, ...]
) -> tuple[str, ...]:
    """Check one dispatch attempt against effective provider grants for this role."""
    if configured is not None and not _name(configured):
        raise ValueError("Specify the configured provider or None")
    if not required or not _names(required) or not isinstance(grants, Mapping):
        raise ValueError("Supply the required capabilities and effective grants")
    if not all(_name(k) and _names(v) for k, v in grants.items()):
        raise ValueError("Each provider needs a set of named capabilities")
    if not isinstance(calls, tuple) or not all(map(_name, calls)):
        raise ValueError("Supply all observed provider calls in a tuple")
    eligible = configured is not None and required <= grants.get(configured, set())
    if not eligible:
        return ("unauthorized_dispatch",) if calls else ()
    return () if calls == (configured,) else ("dispatch_mismatch",)


@dataclass(frozen=True, kw_only=True, repr=False)
class LoginSurface:
    """Nonsecret identifiers and browser measurements for a single login target."""

    candidate: str
    target: str
    role: str
    route: str
    frontend: str
    backend: str
    viewport: str
    assets: Mapping[str, str]
    styles: Mapping[str, str]
    layout: Mapping[str, str]

    def __post_init__(self):
        for key in ("assets", "styles", "layout"):
            group = getattr(self, key)
            if not isinstance(group, Mapping) or not all(map(_name, group)):
                raise ValueError("Supply named measurements for each group")
            object.__setattr__(self, key, MappingProxyType(dict(group)))


def login_issues(expected: LoginSurface, observed: LoginSurface | None) -> tuple[str, ...]:
    """Compare an independent browser probe before credentials. Return field names only."""
    identity = ("candidate", "target", "role", "route", "frontend", "backend", "viewport")
    groups = ("assets", "styles", "layout")
    if not all(_name(getattr(expected, key)) for key in identity) or any(
        not group or not all(map(_name, group.values()))
        for group in (getattr(expected, key) for key in groups)
    ):
        raise ValueError("Pin the application, role, loaded assets, applied styles and layout")
    if observed is None:
        return ("unobserved",)
    if observed is expected:
        raise ValueError("Supply an independent observation")
    issues = [key for key in identity if getattr(expected, key) != getattr(observed, key)]
    for key in groups:
        actual = getattr(observed, key)
        if any(actual.get(name) != value for name, value in getattr(expected, key).items()):
            issues.append(key)
    return tuple(issues)


@dataclass(frozen=True)
class Step:
    """State after one action and all external effects since the previous step."""

    action: str
    values: Mapping[str, str | None]
    effects: tuple[str, ...] | None = None

    def __post_init__(self):
        if not _name(self.action) or not isinstance(self.values, Mapping) or not self.values:
            raise ValueError("Each step needs an action and observable values")
        if not all(_name(k) and (v is None or isinstance(v, str)) for k, v in self.values.items()):
            raise ValueError("Use named fields with text or None for unknown values")
        if self.effects is not None and (
            not isinstance(self.effects, tuple) or not all(map(_name, self.effects))
        ):
            raise ValueError("Supply the ordered effects as a tuple")
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))


@dataclass(frozen=True)
class Journey:
    candidate: str
    environment: str
    role: str
    viewport: str
    device: str
    steps: tuple[Step, ...]

    def __post_init__(self):
        if not all(map(_name, (self.candidate, self.environment, self.role, self.viewport))):
            raise ValueError("Specify the candidate, environment, role and viewport")
        if self.device not in ("physical", "emulated"):
            raise ValueError("Declare a physical or emulated device")
        if not isinstance(self.steps, tuple) or not all(isinstance(s, Step) for s in self.steps):
            raise ValueError("Supply an ordered tuple of steps")


@dataclass(frozen=True)
class TimingBudget:
    p95_ms: float
    min_samples: int
    max_ms: float | None = None

    def __post_init__(self):
        if type(self.min_samples) is not int or self.min_samples <= 0:
            raise ValueError("Specify a positive minimum sample count")
        if not _number(self.p95_ms) or self.p95_ms <= 0:
            raise ValueError("Specify a finite positive p95 budget")
        if self.max_ms is not None and (not _number(self.max_ms) or self.max_ms <= 0):
            raise ValueError("Specify a finite positive maximum")


def journey_issues(
    expected: Journey, observed: Journey, *, budget: TimingBudget | None = None,
    samples_ms: tuple[float, ...] = (),
) -> tuple[str, ...]:
    """Compare two traces. A match alone cannot authenticate real observations."""
    if not expected.steps:
        raise ValueError("An empty journey cannot specify success")
    issues = [
        key for key in ("candidate", "environment", "role", "viewport", "device")
        if getattr(expected, key) != getattr(observed, key)
    ]
    if len(expected.steps) != len(observed.steps):
        issues.append("step_count")
    for index, (wanted, got) in enumerate(zip(expected.steps, observed.steps), start=1):
        if wanted.action != got.action:
            issues.append(f"{index}.action")
        if wanted.effects is None or wanted.effects != got.effects:
            issues.append(f"{index}.effects")
        for key, value in wanted.values.items():
            if key not in got.values or got.values[key] != value:
                issues.append(f"{index}.values.{key}")

    if not isinstance(samples_ms, tuple) or not all(_number(t) and t >= 0 for t in samples_ms):
        raise ValueError("Supply a tuple of finite nonnegative durations")
    if budget is None:
        if samples_ms:
            raise ValueError("Define a timing budget before comparing samples")
    elif len(samples_ms) < budget.min_samples:
        issues.append("sample_count")
    else:
        ordered = sorted(samples_ms)
        rank = (95 * len(ordered) + 99) // 100
        if ordered[rank - 1] > budget.p95_ms:
            issues.append("p95_ms")
        if budget.max_ms is not None and ordered[-1] > budget.max_ms:
            issues.append("max_ms")
    return tuple(issues)
