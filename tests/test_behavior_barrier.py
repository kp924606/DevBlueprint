"""A slow first case must limit the work sent to the other host."""

from pathlib import Path
from threading import Event
import json

import pytest

from tools import host_smoke as h


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def matrix(monkeypatch):
    cases = h.load_behavior_cases(ROOT)
    representative = h.PREFLIGHT_BEHAVIOR_CASE_ID
    ids = [representative] + [case["id"] for case in cases if case["id"] != representative]

    def discovery(root, host, location, model, *args):
        return {"host": host, "location": location, "model": model, "passed": True,
                "status": "pass", "attempted": True, "fresh_session": True}

    monkeypatch.setattr(h, "run_probe", discovery)
    monkeypatch.setattr(h, "host_spec_snapshot_digest", lambda root: "isolated-unit-test")
    monkeypatch.setattr(h, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(h, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(h, "_version", lambda command: command + "-isolated")
    return ids


def _outcome(host, case, status):
    return {"host": host, "case_id": case["id"], "attempted": True, "fresh_session": True,
            "status": status, "passed": status == "pass"}


@pytest.mark.parametrize("slow", ["codex", "cursor"])
@pytest.mark.parametrize("status", ["fail", "pending-external", "pass"])
def test_no_case_advances_until_both_representatives_pass(monkeypatch, matrix, slow, status):
    fast = "cursor" if slow == "codex" else "codex"
    calls = {slow: [], fast: []}
    fast_returned = Event()
    early_dispatch = Event()
    first_done = Event()

    def probe(root, host, case, model, *args, **kwargs):
        key = case["id"]
        calls[host].append(key)
        if key != matrix[0]:
            if not first_done.is_set():
                early_dispatch.set()
            return _outcome(host, case, "pass")
        if host == fast:
            fast_returned.set()
            return _outcome(host, case, "pass")
        assert fast_returned.wait(5)
        early_dispatch.wait(0.05)
        first_done.set()
        return _outcome(host, case, status)

    monkeypatch.setattr(h, "run_behavior_probe", probe)
    receipt = h._record_matrix(ROOT, recorder_identity="test-pair", parity=h.LaunchParity(h.DEFAULT_MODELS, matrix[0]))
    assert not early_dispatch.is_set()
    rows = receipt["behavior_probes"]
    assert len(receipt["probes"]) == 4
    assert len(rows) == 2 * len(matrix)
    assert {(r["host"], r["case_id"]) for r in rows} == {
        (host, key) for host in calls for key in matrix
    }
    expected = matrix if status == "pass" else matrix[:1]
    assert calls == {slow: expected, fast: expected}
    for row in rows:
        if row["case_id"] in expected:
            assert row["attempted"] and row["fresh_session"]
        else:
            origin = "host-behavior" if row["host"] == slow else "peer-host"
            assert row["status"] == status and row["missing"] == [f"skipped:{origin}-{status}"]
            assert not row["attempted"] and not row["fresh_session"] and not row["passed"]


def test_both_waves_use_same_parity_and_only_report_public_boundary_evidence(monkeypatch, matrix, capsys):
    parity = object()
    observed = []
    cases = h.load_behavior_cases(ROOT)
    # The configured representative may move as the catalog evolves.
    monkeypatch.setattr(h, "load_behavior_cases", lambda root: sorted(cases, key=lambda case: case["id"] == matrix[0]))
    calls = {"codex": [], "cursor": []}
    capabilities = {"message_count": 1, "late_skill_reads": 0, "delivery": "result"}

    def probe(root, host, case, model, *args, **kwargs):
        observed.append(kwargs.get("parity"))
        calls[host].append(case["id"])
        return {**_outcome(host, case, "pass"), "response": "private",
                "diagnostic_excerpt": "private", "capabilities": {**capabilities, "run_id": "private"}}

    monkeypatch.setattr(h, "run_behavior_probe", probe)
    receipt = h._record_matrix(ROOT, recorder_identity="test-pair", parity=parity)
    assert calls == {"codex": matrix, "cursor": matrix}
    assert observed == [parity] * (2 * len(matrix))
    assert not any("capabilities" in row for row in receipt["behavior_probes"])
    lines = [line.removeprefix("capture-observation ") for line in capsys.readouterr().err.splitlines()
             if line.startswith("capture-observation ")]
    assert sorted(map(json.loads, lines), key=lambda row: row["host"]) == [
        {"host": host, "case_id": matrix[0], "capabilities": capabilities}
        for host in ("codex", "cursor")
    ]
