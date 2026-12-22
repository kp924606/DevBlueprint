"""Dispatch and replay must not accept a producer-selected recording profile."""

import json
from pathlib import Path

import pytest

from tools import host_smoke as h
from tools.host_capabilities import load_policy

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("config/host-capabilities.json")


@pytest.mark.parametrize("ambiguous", [
    '{"host_models": {}, "host_models": {}}',
    '{"nested": {"passed":false, "passed":true}}',
    '{"nested": [NaN]}',
])
def test_replay_rejects_ambiguous_json_at_any_depth(tmp_path, ambiguous):
    receipt = tmp_path / "receipt.json"
    receipt.write_text(ambiguous, encoding="utf-8")
    assert h.verify_receipt(ROOT, receipt)["problems"] == ["invalid-receipt-json"]


def test_missing_approval_keeps_the_original_receipt(tmp_path, monkeypatch):
    receipt = tmp_path / "release/evidence/host-smoke.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_bytes(b"prior")
    monkeypatch.setattr(h, "record", lambda *a, **k: pytest.fail("unexpected dispatch"))
    with pytest.raises(SystemExit) as failure:
        h.main(["record", "--root", str(tmp_path), "--recorder-identity", "reviewer",
                "--output", str(receipt)])
    assert failure.value.code == 2 and receipt.read_bytes() == b"prior"


@pytest.mark.parametrize("models", [
    {"cursor": "different"}, {"codex": "different"}, {"other": "auto"}, {"cursor": False},
])
def test_unapproved_profile_cannot_spend_a_host_call(monkeypatch, models):
    def unexpected(*args, **kwargs):
        pytest.fail("tried to start a host")

    monkeypatch.setattr(h, "_host_versions", unexpected)
    monkeypatch.setattr(h, "_git_state_digest", unexpected)
    with pytest.raises(ValueError, match="model"):
        h.preflight(ROOT, host_models=models)
    monkeypatch.setattr(h, "preflight", unexpected)
    with pytest.raises(ValueError, match="model"):
        h.record(ROOT, host_models=models, recorder_identity="test-recorder")


def test_receipt_cannot_approve_its_own_models(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("attempted downstream verification for an unapproved model")

    monkeypatch.setattr(h, "_executable_attestation", unexpected)
    receipt = tmp_path / "receipt.json"
    for models in ({"cursor": "different", "codex": h.DEFAULT_MODELS["codex"]},
                   {"codex": h.DEFAULT_MODELS["codex"]}, {**h.DEFAULT_MODELS, "extra": "auto"}):
        data = dict(host_models=models, host_versions={}, host_versions_before={},
                    host_versions_after={}, probes=[], behavior_probes=[])
        receipt.write_text(json.dumps(data), encoding="utf-8")
        report = h.verify_receipt(ROOT, receipt)
        assert not report["ok"] and "unapproved-host-models" in report["problems"]


def test_approved_profile_is_immutable_and_configuration_driven(tmp_path):
    path = tmp_path / CONFIG
    path.parent.mkdir()
    base = json.loads((ROOT / CONFIG).read_bytes())
    assert base["recording_models"] == h.DEFAULT_MODELS
    alternative = {"cursor": "auto", "codex": "example-approved-model"}
    path.write_text(json.dumps({**base, "recording_models": alternative}), encoding="utf-8")
    with pytest.raises(TypeError):
        load_policy(path).recording_models["codex"] = "different"
    assert h._approved_models(tmp_path, None) == alternative
    with pytest.raises(ValueError, match="model"):
        h._approved_models(tmp_path, h.DEFAULT_MODELS)
    for bad in ({"cursor": "auto"}, {**alternative, "cursor": "other"},
                {**alternative, "codex": "--other"}, [], {**alternative, "codex": True}):
        path.write_text(json.dumps({**base, "recording_models": bad}), encoding="utf-8")
        with pytest.raises(ValueError, match="model"):
            h._approved_models(tmp_path, None)
