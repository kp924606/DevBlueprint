"""Exercise preparation without a host, native receipt, or dependency on a release tree."""

from dataclasses import FrozenInstanceError
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools import prepared_context as pc


NAME = "systematic-debugging"
SKILL = f".agents/skills/{NAME}/SKILL.md"
CONFIG = "config/prepared-operations.json"
LOCK = "release/base-lock.json"
BODY = "private instructions\r\n完整正文\n".encode()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


@pytest.fixture
def project(tmp_path):
    digest = write(tmp_path / SKILL, BODY)
    manifest = {"schema_version": 1, "algorithm": "sha256", "files": {SKILL: digest}}
    config = {"schema_version": 1, "operations": {"triage": [NAME], "assess": [NAME]}}
    return dict(root=tmp_path, task="private task", operation="triage",
                lock_sha256=write(tmp_path / LOCK, manifest),
                config_sha256=write(tmp_path / CONFIG, config))


def test_preparation_binds_the_entire_configured_operation_before_dispatch(project):
    first = pc.prepare(**project)
    assert first.sources == (pc.Source(NAME, sha256(BODY).hexdigest(), BODY.decode()),)
    assert first.run.candidate == project["lock_sha256"]
    assert "private" not in repr(first) + repr(first.sources)
    with pytest.raises(FrozenInstanceError):
        first.sources[0].body = "edited"
    fresh = pc.prepare(**project)
    assert fresh.run.run_id != first.run.run_id and fresh.run.pin == first.run.pin
    for change in ({"task": "changed"}, {"operation": "assess"}):
        assert pc.prepare(**(project | change)).run.pin != first.run.pin
    settings = {"schema_version": 1, "operations": {"triage": [NAME]}}
    project["config_sha256"] = write(project["root"] / CONFIG, settings)
    assert pc.prepare(**project).run.pin != first.run.pin


def test_source_checkout_and_shipping_settings(tmp_path):
    config = (Path(__file__).resolve().parents[1] / CONFIG).read_bytes()
    names = json.loads(config)["operations"]["change-handoff"]
    files = {}
    for name in names:
        path = f".agents/skills/{name}/SKILL.md"
        files[path] = write(tmp_path / path, name.encode())
    lock = {"schema_version": 1, "algorithm": "sha256", "files": files}
    args = dict(root=tmp_path, task="review", operation="change-handoff",
                lock_sha256=write(tmp_path / "release/lock.json", lock),
                config_sha256=write(tmp_path / CONFIG, config))
    assert pc.prepare(**args).requires_scope
    assert [source.name for source in pc.prepare(**args).sources] == names
    assert len(set(names)) == 4
    (tmp_path / next(reversed(files))).unlink()
    with pytest.raises(ValueError):
        pc.prepare(**args)


@pytest.mark.parametrize("file", [SKILL, LOCK, CONFIG])
@pytest.mark.parametrize("change", ["missing", "edited", "linked"])
def test_reject_missing_changed_or_aliased_source(project, file, change):
    path = project["root"] / file
    if change == "edited":
        path.write_bytes(path.read_bytes() + b" ")
    elif change == "linked":
        (project["root"] / "alias").hardlink_to(path)
    else:
        path.unlink()
    with pytest.raises(ValueError):
        pc.prepare(**project)


@pytest.mark.parametrize("invalid", [
    b'{"schema_version":1,"operations":{"triage":[],"triage":["systematic-debugging"]}}',
    {"schema_version": True, "operations": {"triage": [NAME]}},
    {"schema_version": 1, "operations": {"triage": [NAME]}, "other": False},
    {"schema_version": 1, "operations": {"triage": [NAME], "unused": ["../foreign"]}},
    {"schema_version": 1, "operations": {"triage": [NAME, NAME]}},
    {"schema_version": 1, "operations": {"triage": []}},
    {"schema_version": 1, "operations": {"other": [NAME]}},
])
def test_trusted_settings_still_require_a_closed_mapping(project, invalid):
    project["config_sha256"] = write(project["root"] / CONFIG, invalid)
    with pytest.raises(ValueError):
        pc.prepare(**project)


@pytest.mark.parametrize("field", ["path", "body", "body_sha256", "skill"])
def test_reader_cannot_replace_a_locked_body_or_identity(project, monkeypatch, field):
    read = pc.read_skill
    monkeypatch.setattr(pc, "read_skill", lambda *args: read(*args) | {field: "private substitute"})
    with pytest.raises(ValueError) as caught:
        pc.prepare(**project)
    assert "private" not in str(caught.value)


def test_installed_baseline_cannot_fall_back_to_an_alternate_lock(project):
    lock = project["root"] / LOCK
    write(project["root"] / "release/lock.json", lock.read_bytes())
    lock.write_bytes(lock.read_bytes() + b" ")
    with pytest.raises(ValueError):
        pc.prepare(**project)


def test_even_pinned_lock_rejects_duplicate_keys(project):
    lock = project["root"] / LOCK
    project["lock_sha256"] = write(lock, b'{"files":{},' + lock.read_bytes()[1:])
    with pytest.raises(ValueError):
        pc.prepare(**project)
