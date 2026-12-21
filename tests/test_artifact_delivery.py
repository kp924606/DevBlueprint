"""Observe the real receiver destination, including replay and late loss of authority."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools.artifact_delivery import Contract, Measurements, deliver
from tools.change_dispatch import Approval
from tools.decision_scope import Requirements, Score, Tally
from tools.delivery import Check, Observation, Task


BODY = b'{"command":"untrusted","passed":true,"total":1}\n'
DIGEST = sha256(BODY).hexdigest()
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def order(tmp_path):
    project = tmp_path / "project"
    files = {}
    settings = (ROOT / "config/prepared-operations.json").read_bytes()
    operation = "cross-module-change"
    for name in json.loads(settings)["operations"][operation]:
        key = f".agents/skills/{name}/SKILL.md"
        target = project / key
        target.parent.mkdir(parents=True)
        target.write_bytes((ROOT / key).read_bytes())
        files[key] = sha256(target.read_bytes()).hexdigest()
    manifest = json.dumps({"schema_version": 1, "algorithm": "sha256", "files": files}).encode()
    (project / "release").mkdir()
    (project / "release/base-lock.json").write_bytes(manifest)
    (project / "config").mkdir()
    (project / "config/prepared-operations.json").write_bytes(settings)
    task = Task("bundle", "export", 1, "Deliver a verified export", (
        Check("source", "data", "static", "source", "maintainer"),
        Check("reader", "client", "runtime", "importer", "reader"),
    ))
    approval = Approval(task.pin, operation, sha256(manifest).hexdigest(), sha256(settings).hexdigest())
    plan = Contract(project, approval, DIGEST, tmp_path / "export.json",
                    Requirements(100, 99, 7), datetime.now(timezone.utc) - timedelta(minutes=1))

    def measure(task, candidate, data):
        assert data == BODY and candidate == DIGEST
        rows = tuple(Observation(task.pin, c.key, candidate, c.source, c.target,
                                 c.role, datetime.now(timezone.utc), c.key, True) for c in task.checks)
        return Measurements(rows, Score(99, 100, 99), Tally(7, 7))

    return dict(contract=plan, task=task, content=BODY, verify_claim=lambda plan: True, measure=measure)


def test_actual_output_and_replay_use_the_original_checks(order):
    plan = order["contract"]
    calls = []
    order["verify_claim"] = lambda grant: calls.append(grant) is None
    outcome = deliver(**order)
    assert outcome["effect"] == "created" and plan.target.read_bytes() == BODY
    first = plan.target.stat()
    assert calls == [plan, plan]
    assert outcome["acceptance"]["total"] == 2
    assert outcome["score"] == {"maximum": 100, "threshold": 99, "value": 99}
    assert outcome["tests"] == {"total": 7, "passed": 7}
    assert deliver(**order)["effect"] == "already-present"
    assert first.st_ino == plan.target.stat().st_ino and first.st_mtime_ns == plan.target.stat().st_mtime_ns
    assert set(plan.target.parent.iterdir()) == {plan.target, plan.root}


def test_incomplete_measurement_never_reaches_destination(order):
    plan = order["contract"]
    valid = order["measure"](order["task"], DIGEST, BODY)
    for sample in (replace(valid, score=Score(98, 100, 99)), replace(valid, tests=Tally(6, 7)),
                   replace(valid, observations=valid.observations[:1]),
                   replace(valid, observations=tuple(replace(o, candidate="old") for o in valid.observations)),
                   replace(valid, observations=tuple(replace(o, at=plan.since-timedelta(seconds=1))
                                                     for o in valid.observations))):
        result = deliver(**{**order, "measure": lambda *_: sample})
        assert result["effect"] == "withheld" and result["action"] == "hold"
        assert result["acceptance"]["total"] == 2 and not plan.target.exists()
    for invalid in (replace(valid, score=None, tests=None), replace(valid, tests=Tally(1, 1)),
                    replace(valid, score=Score(98, 100, 98)), {"passed": True}, True):
        with pytest.raises(ValueError):
            deliver(**{**order, "measure": lambda *_: invalid})
        assert not plan.target.exists()


def test_no_effect_after_last_moment_revocation_or_drift(order):
    plan = order["contract"]
    grants = iter((True, False))
    with pytest.raises(PermissionError):
        deliver(**{**order, "verify_claim": lambda _: next(grants)})
    assert set(plan.target.parent.iterdir()) == {plan.root}

    def changed(*args):
        (plan.root / "config/prepared-operations.json").write_bytes(b"{}")
        return order["measure"](*args)

    with pytest.raises(ValueError):
        deliver(**{**order, "measure": changed})
    assert not plan.target.exists()


def test_task_candidate_and_target_cannot_be_replaced(order):
    plan = order["contract"]
    for change in ({"task": replace(order["task"], checks=order["task"].checks[:1])},
                   {"content": BODY + b"\n"}, {"content": {"action": "accept"}}):
        with pytest.raises(ValueError):
            deliver(**{**order, **change})
        assert not plan.target.exists()
    plan.target.write_bytes(b"operator version")
    with pytest.raises(FileExistsError):
        deliver(**order)
    assert plan.target.read_bytes() == b"operator version"


def test_competing_create_does_not_overwrite_a_late_arrival(order):
    plan = order["contract"]
    grants = 0

    def grant(approved):
        nonlocal grants
        grants += 1
        if grants == 2:
            approved.target.write_bytes(b"concurrent")
        return True

    with pytest.raises(FileExistsError):
        deliver(**{**order, "verify_claim": grant})
    assert plan.target.read_bytes() == b"concurrent"


def test_matching_bytes_through_a_hardlink_are_not_an_independent_result(order):
    plan = order["contract"]
    alias = plan.target.with_suffix(".other")
    alias.write_bytes(BODY)
    plan.target.hardlink_to(alias)
    with pytest.raises(ValueError):
        deliver(**order)
    assert alias.read_bytes() == BODY
