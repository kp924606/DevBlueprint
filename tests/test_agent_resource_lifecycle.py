import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from tools.agent_resource_lifecycle import ResourceObservation, closeout_report


NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
POLICY = {
    "schema_version": 1,
    "phases": {
        "finish": {"allow_retained": False},
        "pause": {"allow_retained": True},
        "remove": {"allow_retained": False},
    },
}


def test_integer_valued_json_version_matches_schema():
    policy = json.loads('{"schema_version":1.0,"phases":{"finish":{"allow_retained":false}}}')
    assert closeout_report(policy, "finish", [], NOW, expected=[])["ready"] is True


def test_unknown_inventory_never_counts_as_empty():
    released = ResourceObservation("worker", "1", "released")
    for observations in ([], [released]):
        result = closeout_report(POLICY, "finish", observations, NOW)
        assert result["ready"] is False
        assert result["reason"] == "inventory_unverified"
        assert result["next_action"] == "verify_inventory"
    assert closeout_report(POLICY, "finish", [], NOW, expected=())["ready"] is True


def test_inventory_requires_an_exact_match():
    approved = [("worker", "1"), ("job", "2")]
    first = ResourceObservation("worker", "1", "released")
    other = ResourceObservation("job", "3", "released")
    result = closeout_report(POLICY, "finish", [first, other], NOW, expected=iter(approved))
    assert result["ready"] is False
    assert [(r["resource_id"], r["reason"]) for r in result["resources"]] == [
        ("1", "released"), ("3", "unexpected_resource"), ("2", "missing_observation")
    ]
    second = ResourceObservation("job", "2", "released")
    assert closeout_report(POLICY, "finish", [second, first], NOW, expected=approved)["ready"] is True


@pytest.mark.parametrize("invalid", ["", {}, [("x", "1"), ("x", "1")], [("x", " ")], ["xy"]])
def test_invalid_inventory_never_passes_as_checked(invalid):
    with pytest.raises(ValueError):
        closeout_report(POLICY, "finish", [], NOW, expected=invalid)


def test_closeout_reports_live_and_unverified_resources():
    resources = [
        ResourceObservation("process", "closed", "released"),
        ResourceObservation("process", "live", "active"),
        ResourceObservation("network", "unchecked", "unknown"),
    ]

    report = closeout_report(POLICY, "finish", resources, NOW,
                             expected=[("process", "closed"), ("process", "live"), ("network", "unchecked")])

    assert report["phase"] == "finish"
    assert report["ready"] is False
    assert [(row["resource_id"], row["ready"], row["reason"], row["next_action"])
            for row in report["resources"]] == [
        ("closed", True, "released", "none"),
        ("live", False, "active", "verify_and_release"),
        ("unchecked", False, "ownership_unknown", "verify_ownership"),
    ]
    assert closeout_report(POLICY, "finish", resources[:1], NOW, expected=[("process", "closed")])["ready"] is True


def test_valid_retention_requires_a_phase_that_allows_it():
    until = NOW + timedelta(minutes=10)
    lease = ResourceObservation("process", "run-1", "retained", "next-agent", until, "resume smoke")

    paused = closeout_report(POLICY, "pause", [lease], NOW, expected=[("process", "run-1")])
    removed = closeout_report(POLICY, "remove", [lease], NOW, expected=[("process", "run-1")])

    assert paused["ready"] is True
    assert paused["resources"][0] == {
        "kind": "process",
        "resource_id": "run-1",
        "state": "retained",
        "ready": True,
        "reason": "retained",
        "next_action": "continue_with_retention",
        "successor": "next-agent",
        "retain_until": until.isoformat(),
        "retain_reason": "resume smoke",
    }
    assert removed["ready"] is False
    assert removed["resources"][0]["reason"] == "retention_disallowed"


@pytest.mark.parametrize(("successor", "expiry", "reason", "expected"), [
    ("next", NOW, "resume", "retention_expired"),
    ("next", None, "resume", "retention_incomplete"),
    (None, NOW + timedelta(minutes=1), "resume", "retention_incomplete"),
    ("next", NOW + timedelta(minutes=1), " ", "retention_incomplete"),
    ("next", NOW.replace(tzinfo=None), "resume", "retention_incomplete"),
])
def test_expired_or_incomplete_retention_keeps_closeout_pending(successor, expiry, reason, expected):
    lease = ResourceObservation("network", "run-2", "retained", successor, expiry, reason)

    report = closeout_report(POLICY, "pause", [lease], NOW, expected=[("network", "run-2")])

    assert report["ready"] is False
    assert report["resources"][0]["reason"] == expected
    assert report["resources"][0]["next_action"] == "verify_and_release"


@pytest.mark.parametrize("bad_policy", [
    {"schema_version": True, "phases": {"pause": {"allow_retained": True}}},
    {"schema_version": 1, "phases": {"pause": {"allow_retained": "true"}}},
    {"schema_version": 1, "phases": {"pause": {"allow_retained": True, "retained_kinds": "network"}}},
    {"schema_version": 1, "phases": {"pause": {"allow_retained": True, "retained_kinds": ["network", "network"]}}},
    {"schema_version": 1, "phases": {"pause": {"allow_retained": True, "foo": False}}},
    {"schema_version": 1, "phases": {"finish": {"allow_retained": False}, "pause": {}}},
])
def test_invalid_policy_cannot_make_a_closeout_ready(bad_policy):
    with pytest.raises(ValueError):
        closeout_report(bad_policy, "pause", [], NOW, expected=[])


def test_unknown_phase_and_duplicate_resource_identity_are_rejected():
    resource = ResourceObservation("process", "run-3", "released")

    with pytest.raises(ValueError):
        closeout_report(POLICY, "unconfigured", [], NOW, expected=[])
    with pytest.raises(ValueError):
        closeout_report(POLICY, "pause", [resource, resource], NOW, expected=[("process", "run-3")])


def test_a_different_project_drives_the_same_core_with_its_process_observation(tmp_path):
    policy_file = tmp_path / "lifecycle.json"
    policy_file.write_text(json.dumps({
        "schema_version": 1,
        "phases": {"checkpoint": {"allow_retained": True, "retained_kinds": ["worker"]}},
    }), encoding="utf-8")
    policy = json.loads(policy_file.read_text(encoding="utf-8"))
    child = subprocess.Popen(
        [sys.executable, "-B", "-c", "import sys; sys.stdin.read()"],
        stdin=subprocess.PIPE,
    )
    try:
        assert child.poll() is None
        pid = str(child.pid)
        live = ResourceObservation("worker", pid, "active")
        inventory = [("worker", pid)]
        assert closeout_report(policy, "checkpoint", [live], NOW, expected=inventory)["ready"] is False
        retained = ResourceObservation("worker", pid, "retained", "maintainer", NOW + timedelta(minutes=2), "handover")
        assert closeout_report(policy, "checkpoint", [retained], NOW, expected=inventory)["ready"] is True
        excluded_kind = ResourceObservation("helper", pid, "retained", "maintainer", NOW + timedelta(minutes=2), "handover")
        excluded = closeout_report(policy, "checkpoint", [excluded_kind], NOW, expected=[("helper", pid)])
        assert excluded["resources"][0]["reason"] == "retention_disallowed"
    finally:
        assert child.stdin is not None
        child.stdin.close()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
    assert child.returncode == 0
    released = ResourceObservation("worker", str(child.pid), "released")
    assert closeout_report(policy, "checkpoint", [released], NOW, expected=inventory)["ready"] is True
