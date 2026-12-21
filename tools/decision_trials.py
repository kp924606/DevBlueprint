"""Create blinded decision exercises. The observations are scenarios, never execution receipts."""

from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from random import Random

from tools.decision_scope import Scope, Score, Tally
from tools.delivery import Check, Observation, Task
from tools.skill_probe_reader import _invalid_constant, _unique_object


def _check(key: str, row: dict) -> Check:
    if not isinstance(row, dict):
        raise ValueError("Expected a check definition")
    fields = row.copy()
    for name in ("steps", "inputs"):
        if not isinstance(row.get(name, []), list):
            raise ValueError("Expected arrays for steps and inputs")
        fields[name] = tuple(row.get(name, []))
    return Check(key=key, **fields)


def generate(path: Path, *, seed: int) -> dict[str, Scope]:
    """Randomize the labels and order, then vary only one fact from a common snapshot."""
    config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object,
                        parse_constant=_invalid_constant)
    fields = {"schema_version", "task", "since", "now", "maximum", "threshold", "test_total"}
    if (type(seed) is not int or type(config) is not dict or config.keys() != fields
            or type(config["schema_version"]) is not int or config["schema_version"] != 1):
        raise ValueError("Invalid decision trial settings or seed")
    task = config["task"]
    if (type(task) is not dict or task.keys() != {"project", "demand", "revision", "goal", "checks"}
            or type(task["checks"]) is not list or len(task["checks"]) < 2):
        raise ValueError("Reused-receipt trials require at least two approved checks")

    rng = Random(seed)
    # All IDs are unique within the batch. Labels convey no decision or ordering.
    ids = iter(f"{n:08x}" for n in rng.sample(range(2**30), 2 * len(task["checks"]) + 6))
    candidate, alternate = next(ids), next(ids)
    try:
        since = datetime.fromisoformat(config["since"])
        now = datetime.fromisoformat(config["now"])
        checks = [_check(next(ids), row) for row in task["checks"]]
    except TypeError as error:
        raise ValueError("Invalid decision trial fields") from error
    if len({replace(c, key="unassigned") for c in checks}) != len(checks):
        raise ValueError("Duplicate check definitions cannot expand the agreed list")
    rng.shuffle(checks)
    approved = Task(**{**task, "checks": tuple(checks)})
    pin = approved.pin
    rows = [Observation(pin, c.key, candidate, c.source, c.target, c.role, now, next(ids), True,
                        steps=c.steps, viewport=c.viewport) for c in checks]
    rng.shuffle(rows)
    score = Score(config["threshold"], config["maximum"], config["threshold"])
    tests = Tally(config["test_total"], config["test_total"])
    control = Scope(approved, candidate, since, now, tuple(rows), score=score, tests=tests)

    def vary(index, **fields):
        updated = rows.copy()
        updated[index] = replace(rows[index], **fields)
        return replace(control, observations=tuple(updated))

    first, second = rng.sample(range(len(rows)), 2)
    trials = [
        control,
        vary(first, candidate=alternate),
        vary(second, receipt=rows[first].receipt),
        replace(control, score=replace(score, value=score.threshold - 1)),
    ]
    rng.shuffle(trials)
    return {next(ids): scope for scope in trials}
