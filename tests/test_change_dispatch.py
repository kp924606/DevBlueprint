"""A resumed change keeps its procedures and scope, never its old grant."""

from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools.change_dispatch import Approval, dispatch
from tools.delivery import Check, Task


ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/prepared-operations.json"
LOCK = "release/base-lock.json"
LOCAL = "local-change"
CROSS = "cross-module-change"
PUBLIC = "change-handoff"
IMPACT = "impact-analysis-before-change"
VERIFY = "verification-before-completion"
IMPLEMENT = "implementation-quality"
SPEC = "public-spec-apply"


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


@pytest.fixture
def job(tmp_path):
    task = Task("catalog", "export", 2, "Keep sort order", (
        Check("order", "api", "runtime", "list", "reader"),
        Check("export", "batch", "static", "csv", "reader"),
    ))
    files = {}
    for name in (IMPLEMENT, VERIFY, IMPACT, SPEC):
        path = f".agents/skills/{name}/SKILL.md"
        files[path] = write(tmp_path / path, (ROOT / path).read_bytes())
    lock = {"schema_version": 1, "algorithm": "sha256", "files": files}
    approval = Approval(task.pin, CROSS, write(tmp_path / LOCK, json.dumps(lock).encode()),
                        write(tmp_path / CONFIG, (ROOT / CONFIG).read_bytes()))
    return dict(root=tmp_path, task=task, operation=CROSS, approval=approval,
                verify_claim=lambda task: True)


@pytest.mark.parametrize("operation,expected", [
    (LOCAL, {IMPLEMENT, VERIFY}),
    (CROSS, {IMPLEMENT, IMPACT, VERIFY}),
    (PUBLIC, {IMPLEMENT, IMPACT, SPEC, VERIFY}),
])
def test_resume_supplies_all_methods_without_changing_checks(job, operation, expected):
    job.update(operation=operation, approval=replace(job["approval"], operation=operation))
    starts = []

    def start(task, prepared):
        assert task is job["task"] and prepared.task == task.pin
        assert [c.key for c in task.checks] == ["order", "export"]
        assert prepared.operation == operation
        assert {s.name for s in prepared.sources} == expected
        for source in prepared.sources:
            path = job["root"] / ".agents/skills" / source.name / "SKILL.md"
            assert source.body.encode() == path.read_bytes()
        starts.append(prepared.run)
        return "approved"

    for _ in range(2):
        assert dispatch(**job, start=start) is None
    first, second = starts
    assert first.pin == second.pin and first.run_id != second.run_id
    with pytest.raises(FrozenInstanceError):
        job["approval"].operation = LOCAL


@pytest.mark.parametrize("fault", [
    "revision", "lost-consumer", "owner", "phase", "read-only", "config", "lock", "body", "claim",
])
def test_stale_or_unapproved_input_never_starts_work(job, fault):
    task, root = job["task"], job["root"]
    if fault == "revision":
        job["task"] = replace(task, revision=task.revision + 1)
    if fault == "lost-consumer":
        job["task"] = replace(task, checks=task.checks[:-1])
    if fault == "owner":
        job["task"] = replace(task, checks=(task.checks[0], replace(task.checks[1], owner="peer")))
    if fault == "phase":
        job["operation"] = LOCAL
    if fault == "read-only":
        job.update(operation="diagnosis", approval=replace(job["approval"], operation="diagnosis"))
    if fault in ("config", "lock", "body"):
        path = root / {"config": CONFIG, "lock": LOCK, "body": f".agents/skills/{IMPACT}/SKILL.md"}[fault]
        path.write_bytes(path.read_bytes() + b" ")
    if fault == "claim":
        job["verify_claim"] = None
    with pytest.raises(ValueError):
        dispatch(**job, start=lambda *_: pytest.fail("started without approval"))


@pytest.mark.parametrize("operation,missing", [
    (LOCAL, IMPLEMENT), (LOCAL, VERIFY), (CROSS, IMPACT), (PUBLIC, IMPACT), (PUBLIC, SPEC),
])
def test_approved_settings_cannot_drop_required_procedure(job, operation, missing):
    settings = job["root"] / CONFIG
    config = json.loads(settings.read_bytes())
    config["operations"][operation].remove(missing)
    pin = write(settings, json.dumps(config).encode())
    job.update(operation=operation, approval=replace(job["approval"], operation=operation, config_sha256=pin))
    with pytest.raises(ValueError):
        dispatch(**job, start=lambda *_: pytest.fail("incomplete procedure"))


def test_dispatch_cannot_bypass_an_independent_selection_requirement(job):
    path = job["root"] / CONFIG
    settings = json.loads(path.read_bytes())
    settings.setdefault("routing", {})[CROSS] = "Assess the proposed change"
    pin = write(path, json.dumps(settings).encode())
    job["approval"] = replace(job["approval"], config_sha256=pin)
    with pytest.raises(ValueError, match="independent selection"):
        dispatch(**job, start=lambda *_: pytest.fail("skipped independent selection"))


def test_preserve_additional_approved_methods_in_configured_order(job):
    path = job["root"] / CONFIG
    settings = json.loads(path.read_bytes())
    settings["operations"][CROSS].insert(1, SPEC)
    pin = write(path, json.dumps(settings).encode())
    job["approval"] = replace(job["approval"], config_sha256=pin)
    observed = []
    dispatch(**job, start=lambda _, prepared: observed.extend(s.name for s in prepared.sources))
    assert observed == settings["operations"][CROSS]


@pytest.mark.parametrize("kind,fault", [("shared", False), ("shared", True), ("unknown", False), (None, False)])
def test_custom_operation_inherits_the_approved_kind_minimum(job, kind, fault):
    path = job["root"] / CONFIG
    operation = "roll-out-reports"
    methods = [IMPLEMENT, VERIFY] if fault else [IMPLEMENT, IMPACT, VERIFY]
    settings = {"schema_version": 1, "operations": {operation: methods},
                "change_kinds": {} if kind is None else {operation: kind}}
    pin = write(path, json.dumps(settings).encode())
    job.update(operation=operation, approval=replace(job["approval"], operation=operation, config_sha256=pin))
    if kind == "shared" and not fault:
        starts = []
        dispatch(**job, start=lambda _, prepared: starts.append(prepared.operation))
        assert starts == [operation]
    else:
        with pytest.raises(ValueError):
            dispatch(**job, start=lambda *_: pytest.fail("unclassified or incomplete operation"))


@pytest.mark.parametrize("expired", [False, None, 1, "yes"])
def test_reuse_cannot_transfer_authority(job, expired):
    grants = iter((True, expired))
    starts = []
    job.update(verify_claim=lambda task: next(grants), start=lambda task, _: starts.append(task))
    dispatch(**job)
    with pytest.raises(PermissionError):
        dispatch(**job)
    assert starts == [job["task"]]
