"""Receipt replay must distinguish false, null, zero and string values from JSON."""
import json

import pytest

from tools import host_smoke as h


@pytest.fixture
def capture(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "_host_command", lambda *_: (None, []))
    case = {"id": "test", "prompt": "Read the source."}
    return {
        "host_versions": {}, "host_versions_before": {}, "host_versions_after": {},
        "host_models": {"cursor": "auto"},
        "probes": [h.run_probe(tmp_path, "cursor", "root", "auto")],
        "behavior_probes": [
            h.run_behavior_probe(tmp_path, "cursor", case, "auto"),
            h._skipped_behavior_probe("cursor", case, "auto", status="fail"),
        ],
    }


def attempted(row, status="pass"):
    row.update(attempted=True, fresh_session=True, passed=status == "pass", status=status,
               returncode=0 if status == "pass" else 1, workspace_unchanged=True, git_state_unchanged=True)
    if "case_id" in row:
        row["fixture_unchanged"] = True


def test_recorded_nonattempts_preserve_null_states(capture):
    assert h._valid_receipt_json_shape(capture)
    skipped = capture["behavior_probes"][1]
    skipped["fixture_unchanged"] = True
    assert not h._valid_receipt_json_shape(capture)
    del skipped["fixture_unchanged"]
    assert not h._valid_receipt_json_shape(capture)


@pytest.mark.parametrize("status", ["pass", "fail", "pending-external"])
def test_valid_binary_states_can_record_failure(capture, status):
    for row in (capture["probes"][0], capture["behavior_probes"][0]):
        attempted(row, status)
        if status == "fail":
            row["workspace_unchanged"] = False
    assert h._valid_receipt_json_shape(capture)


@pytest.mark.parametrize("collection", ["probes", "behavior_probes"])
def test_replay_rejects_ambiguous_flags_or_exit_codes(capture, collection):
    row = capture[collection][0]
    attempted(row)
    flags = ["passed", "fresh_session", "attempted", "workspace_unchanged", "git_state_unchanged"]
    if collection == "behavior_probes":
        flags.append("fixture_unchanged")
    for key in flags:
        for value in ("false", 1, None):
            row[key] = value
            assert not h._valid_receipt_json_shape(capture), (collection, key, value)
        row[key] = True
    for code in (False, 0.0, "0", None):
        row["returncode"] = code
        assert not h._valid_receipt_json_shape(capture), (collection, code)


def test_replay_rejects_numerical_fixture_flags(capture, tmp_path, monkeypatch):
    row = capture["behavior_probes"][0]
    attempted(row)
    monkeypatch.setattr(h, "_executable_attestation", lambda *_: pytest.fail("validated executable before shape"))
    receipt = tmp_path / "probe.json"
    for key in ("paths_unavailable", "executables_unavailable"):
        row["fixture_assertions"][key] = 1
        receipt.write_text(json.dumps(capture), encoding="utf-8")
        result = h.verify_receipt(tmp_path, receipt)
        assert not result["ok"] and result["problems"] == ["invalid-receipt-shape"]
        row["fixture_assertions"][key] = True


def test_policy_equality_preserves_types_across_nested_claims():
    expected = {"cursor": {"ask_mode": True}, "settings": [False, 0, 1]}
    assert h._same_json({"settings": [False, 0, 1], "cursor": {"ask_mode": True}}, expected)
    assert not h._same_json({**expected, "cursor": {"ask_mode": 1}}, expected)
    assert not h._same_json({**expected, "settings": [0, False, 1.0]}, expected)
    assert not h._same_json(11.0, 11)
