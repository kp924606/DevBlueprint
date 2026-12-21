from dataclasses import replace
from datetime import datetime, timedelta, timezone, tzinfo
from hashlib import sha256
import os
import subprocess

import pytest

from tools import workspace
from tools.agent_resource_lifecycle import ResourceObservation, closeout_report


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def repeated_hour():
    # A single shared tzinfo reproduces the fallback hour without platform tzdata.
    class FallBack(tzinfo):
        def utcoffset(self, dt):
            return timedelta(hours=-4 - dt.fold)

    return datetime(2026, 11, 1, 1, 30, tzinfo=FallBack())


def test_reservations_use_instants_during_repeated_hour(repeated_hour):
    now = repeated_hour
    future = now.replace(minute=15, fold=1)
    request = workspace.Reservation("a", {"cpu": 1}, future)
    other = replace(request, key="b")
    assert workspace.admission({"cpu": 1}, request, now=now).action == "reserve"
    assert workspace.admission({"cpu": 1}, request, now=now, pending=[other]).action == "wait"
    expired = replace(request, expires_at=now)
    assert workspace.admission({"cpu": 1}, expired, now=future).action == "expired"


def test_same_key_needs_the_same_instant(repeated_hour):
    now = repeated_hour.replace(minute=10)
    request = workspace.Reservation("a", {"cpu": 1}, repeated_hour)
    later = replace(request, expires_at=repeated_hour.replace(fold=1))
    with pytest.raises(ValueError):
        workspace.admission({"cpu": 1}, request, now=now, pending=[later])
    equivalent = replace(request, expires_at=repeated_hour.astimezone(timezone.utc))
    assert workspace.admission({"cpu": 1}, request, now=now, pending=[equivalent]).action == "reuse"


def test_retention_expires_during_repeated_hour(repeated_hour):
    policy = {"schema_version": 1, "phases": {"pause": {"allow_retained": True}}}
    lease = ResourceObservation("worker", "1", "retained", "next", repeated_hour, "resume")
    now = repeated_hour.replace(minute=15, fold=1)
    report = closeout_report(policy, "pause", [lease], now, expected=[("worker", "1")])
    assert report["ready"] is False
    assert report["resources"][0]["reason"] == "retention_expired"


def test_capacity_is_measured_and_reservations_are_bounded():
    request = workspace.Reservation("tenant-1", {"ram": 2, "disk": 5}, NOW + timedelta(seconds=15))
    other = replace(request, key="tenant-2", units={"ram": 4})
    free = {"ram": 6, "disk": 6}

    def decide(**kwargs):
        return workspace.admission(free, request, now=NOW, headroom={"ram": 1}, **kwargs)

    assert decide().action == "reserve"
    assert decide(pending=[request]).action == "reuse"
    assert decide(pending=[other]).deficits == {"ram": 1}
    assert decide(pending=[replace(other, expires_at=NOW)]).action == "reserve"
    free["disk"] = 1
    assert decide().action == "wait"
    assert decide().deficits == {"disk": 4}
    assert decide(cancelled=True).action == "cancel"
    assert workspace.admission(free, request, now=request.expires_at).action == "expired"
    with pytest.raises(ValueError):
        decide(pending=[replace(request, units={"ram": 1})])
    with pytest.raises(ValueError):
        decide(pending=[other, other])


@pytest.mark.parametrize("free, units", [
    ({}, {"cpu": 1}), ({"cpu": 1}, {"gpu": 1}), ({"cpu": True}, {"cpu": 1}),
    ({"cpu": 9}, {"cpu": -1}), ({"cpu": 9}, {}), ({"cpu": 5}, {"cpu": 0}),
])
def test_invalid_capacity_cannot_grant_a_reservation(free, units):
    request = workspace.Reservation("r", units, NOW + timedelta(minutes=1))
    with pytest.raises(ValueError):
        workspace.admission(free, request, now=NOW)


def _bundle(key, reads=(), writes=(), units=None):
    hold = workspace.Reservation(key, units or {"ram": 1}, NOW + timedelta(minutes=1))
    return workspace.Bundle(hold, frozenset(reads), frozenset(writes))


@pytest.mark.parametrize("count", [1, 3, 20])
def test_shared_reads_respect_waiting_writers_and_disjoint_access(count):
    readers = [_bundle(str(i), reads=["page"]) for i in range(count)]
    read = _bundle("next", reads=["page"])
    write = _bundle("save", writes=["page", "index"])
    other = _bundle("next", writes=["elsewhere"])

    def choose(*options, **kwargs):
        return workspace.choose_candidate({"ram": 50}, options, now=NOW, active=readers, **kwargs)

    assert choose(read)[1] == read
    assert choose(write) == (workspace.Admission("wait"), None)
    assert choose(read, earlier=[write])[1] is None
    assert choose(read, other, earlier=[write])[1] == other
    assert choose(_bundle("late", reads=["index"]), earlier=[write])[1] is None
    assert workspace.choose_candidate({"ram": 50}, [write], now=NOW)[1] == write


def test_alternatives_account_for_shared_quota_and_pin_retries():
    taken = _bundle("peer", writes=["port-a"])
    busy = _bundle("job", writes=["port-a"])
    alias = _bundle("job", writes=["port-b"])
    other = _bundle("job", writes=["port-c"], units={"other/ram": 1})
    options = [busy, alias, other]
    free = {"ram": 2, "other/ram": 2}
    result = workspace.choose_candidate(free, options, now=NOW, pending=[taken], headroom={"ram": 1})
    assert result == (workspace.Admission("reserve"), other)
    assert workspace.choose_candidate(free, options, now=NOW, pending=[other]) == (
        workspace.Admission("reuse"), other
    )
    assert workspace.choose_candidate(free, options, now=NOW, active=[other])[1] == other
    with pytest.raises(ValueError):
        workspace.choose_candidate(free, [busy, alias], now=NOW, pending=[other])
    with pytest.raises(ValueError):
        workspace.choose_candidate(free, options, now=NOW, pending=[taken], active=[taken])


def test_uncertain_live_claims_outlast_deadlines_and_missing_measurements_never_grant():
    live = _bundle("peer", writes=["first"])
    now = live.reservation.expires_at
    first = workspace.Bundle(workspace.Reservation("new", {"ram": 1}, now + timedelta(minutes=1)),
                             writes=frozenset(["first", "second"]))
    assert workspace.choose_candidate({"ram": 2}, [first], active=[live], now=now)[1] is None
    assert workspace.choose_candidate({"ram": 2}, [first], pending=[live], now=now)[1] == first
    assert workspace.choose_candidate({}, [first], now=now)[1] is None
    assert workspace.choose_candidate({}, [first], now=now, cancelled=True)[0].action == "cancel"
    assert workspace.choose_candidate({}, [live], now=now)[0].action == "expired"
    with pytest.raises(ValueError):
        workspace.choose_candidate({"ram": 2}, [first, live], now=now)
    with pytest.raises(ValueError):
        _bundle("wrong", reads=["first"], writes=["first"])


def test_real_git_candidate_rejects_drift_and_preserves_other_edits(tmp_path, monkeypatch):
    # A test run from a Git child process must never touch the parent's index.
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    root = tmp_path / "candidate"
    root.mkdir()

    def git(*args):
        return subprocess.check_output([
            "git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", f"core.hooksPath={tmp_path / 'empty'}", *args,
        ], cwd=root).strip()

    git("init", "-q", "-b", "base")
    source = root / "answer.txt"
    source.write_bytes(b"base\n")
    git("add", source.name)
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD").decode()
    git("checkout", "-qb", "candidate")
    source.write_bytes(b"reviewed\n")
    git("commit", "-qam", "reviewed")
    reviewed = git("rev-parse", "HEAD").decode()
    tool = tmp_path / "installed"
    tool.write_bytes(b"v2")
    pin = workspace.GitApproval(root, reviewed, "refs/heads/base", base, sha256(b"v2").hexdigest())

    def review():
        return workspace.review_workspace(pin, tool=tool)

    assert review() == ()
    marker = root / ".git" / "REBASE_HEAD"
    marker.write_text(base, encoding="ascii")
    assert "operation_pending" in review()
    assert marker.read_text(encoding="ascii") == base
    marker.unlink()
    git("update-index", "--assume-unchanged", source.name)
    assert "incomplete_index" in review()
    git("update-index", "--no-assume-unchanged", source.name)
    with monkeypatch.context() as scoped:
        scoped.setenv("GIT_INDEX_FILE", str(tmp_path / "foreign"))
        assert "git_override" in review()
    assert "unverified" in workspace.review_workspace(pin, tool=tmp_path / "missing")
    tool.write_bytes(b"v1")
    assert "tool_changed" in review()
    tool.write_bytes(b"v2")
    source.write_bytes(b"staged draft\n")
    git("add", source.name)
    assert "dirty" in review()
    source.write_bytes(b"unstaged draft\n")
    untracked = root / "notes.txt"
    untracked.write_bytes(b"neighbor")
    assert "dirty" in review()
    git("update-ref", "refs/heads/base", reviewed, base)
    assert "target_changed" in review()
    assert git("show", ":answer.txt") == b"staged draft"
    assert source.read_bytes() == b"unstaged draft\n"
    assert untracked.read_bytes() == b"neighbor"
    git("commit", "-qm", "other change")
    assert "candidate_changed" in review()
    assert source.read_bytes() == b"unstaged draft\n"
