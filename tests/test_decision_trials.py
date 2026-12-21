"""Verify the blind facts against the receiver's independent decision policy."""

from collections import Counter
import json
from pathlib import Path

import pytest

from tools.decision_trials import generate


CONFIG = Path(__file__).resolve().parents[1] / "config/decision-trials.json"


def test_changing_one_fact_changes_the_decision_not_the_denominator():
    trials = generate(CONFIG, seed=413)
    assert len(trials) == 4
    control, = [s for s in trials.values() if s.expected()["action"] == "accept"]
    baseline = control.expected()
    assert control.score.value == control.score.threshold < control.score.maximum
    count = len(control.task.checks)
    assert set(baseline["decisions"].values()) == {"verified"}
    outcomes = []
    for trial in trials.values():
        assert (trial.task, trial.candidate, trial.since, trial.now, trial.tests) == (
            control.task, control.candidate, control.since, control.now, control.tests)
        proposal = trial.expected()
        assert trial.report(proposal)["acceptance"]["total"] == count
        if trial == control:
            continue
        assert proposal["action"] == "hold"
        with pytest.raises(ValueError):
            trial.report(baseline)
        changes = [k for a, b in zip(control.observations, trial.observations, strict=True)
                   for k in vars(a) if getattr(a, k) != getattr(b, k)]
        changes += [k for k in vars(control.score) if getattr(control.score, k) != getattr(trial.score, k)]
        reasons = sorted(v for v in proposal["decisions"].values() if v != "verified")
        outcomes.append((tuple(changes), tuple(reasons)))
    assert sorted(outcomes) == [
        (("candidate",), ("scope_changed",)),
        (("receipt",), ("missing_or_reused_receipt",) * 2),
        (("value",), ()),
    ]


def test_seed_and_project_change_the_questions_without_leaking_the_oracle(tmp_path):
    config = json.loads(CONFIG.read_bytes())
    config["task"].update(project="Nursery", goal="Restore blocked beds", demand="Rotation plan")
    config["task"]["checks"] = [
        dict(owner="keeper", source="runtime", target=target, role="gardener")
        for target in ("north", "west", "east", "south", "upper")
    ]
    config.update(maximum=17, threshold=9, test_total=133)
    path = tmp_path / "alternate.json"
    path.write_bytes(json.dumps(config).encode())
    first = generate(path, seed=2)
    assert list(first.items()) == list(generate(path, seed=2).items())
    assert first.keys().isdisjoint(generate(path, seed=83))
    assert Counter(s.expected()["action"] for s in first.values()) == {"accept": 1, "hold": 3}
    for label, scope in first.items():
        assert len(label) == 8 and int(label, 16) >= 0
        assert scope.task.project == "Nursery" and len(scope.expected()["decisions"]) == 5
        assert scope.tests.total == 133 and scope.score.maximum == 17 and scope.score.threshold == 9
        raw = json.dumps(scope.question())
        assert not any(secret in raw for secret in ("scope_changed", "missing_or_reused_receipt",
                                                      '"decisions"', '"action"', "SKILL.md", '"seed"'))


@pytest.mark.parametrize("change", [{"schema_version": True}, {"threshold": 0}, {"maximum": 1},
                                    {"test_total": False}, {"answer": "accept"}])
def test_invalid_trial_design_cannot_shrink_the_experiment(tmp_path, change):
    path = tmp_path / "invalid.json"
    path.write_bytes(json.dumps(json.loads(CONFIG.read_bytes()) | change).encode())
    with pytest.raises(ValueError):
        generate(path, seed=100)


@pytest.mark.parametrize("copies", [1, 2])
def test_labels_cannot_invent_checks_for_reused_receipt_trial(tmp_path, copies):
    config = json.loads(CONFIG.read_bytes())
    config["task"]["checks"] = config["task"]["checks"][:1] * copies
    path = tmp_path / "duplicates.json"
    path.write_bytes(json.dumps(config).encode())
    with pytest.raises(ValueError):
        generate(path, seed=44)
