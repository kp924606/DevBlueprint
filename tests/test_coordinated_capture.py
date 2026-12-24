"""Check the release entry point without starting a real host or writing evidence."""

import json
from pathlib import Path

import pytest

from tools import host_smoke as h

ROOT = Path(__file__).resolve().parents[1]


def coordinate(monkeypatch, *, ready=True, drift=False, successful=True, skip=False):
    actions = []
    monkeypatch.setattr(h, "read_snapshot", lambda _: {})
    for method in ("_workspace_digest", "_git_state_digest"):
        monkeypatch.setattr(h, method, lambda _: "unchanged")

    def dispatch(phase, parity):
        for host in h.DEFAULT_MODELS:
            actions.append((phase, host))
            parity.check(
                host, h.PREFLIGHT_BEHAVIOR_CASE_ID,
                command=["probe", "PRIVATE" + (" " if drift and phase == "formal" else "")],
                cwd=ROOT, version="1", model=h.DEFAULT_MODELS[host], case_digest="case",
                executable={"available": True}, workspace="source", git="index", timeout=180,
            )

    def preflight(root, *, host_models, parity):
        dispatch("diagnostic", parity)
        return {"ok": ready, "hosts": [
            {"host": host, "discovery": {"status": "pass"}, "behavior": {
                "status": "pass" if ready else "fail", "diagnostic_excerpt": "PRIVATE",
                "capabilities": {"message_count": 1, "private": "PRIVATE"},
            }} for host in host_models
        ]}

    def record(root, *, host_models, parity, recorder_identity):
        assert recorder_identity == "review-coordinator"
        if not skip:
            dispatch("formal", parity)
        return {"probes": [{"passed": not skip or successful}],
                "behavior_probes": [{"passed": successful}]}

    monkeypatch.setattr(h, "preflight", preflight)
    monkeypatch.setattr(h, "_record_matrix", record)
    return actions


def capture():
    return h.record(ROOT, host_models=h.DEFAULT_MODELS, recorder_identity="review-coordinator")


def test_guarded_capture_keeps_two_fresh_dispatches_and_no_private_diagnostics(monkeypatch, capsys):
    actions = coordinate(monkeypatch)
    assert capture()["behavior_probes"][0]["passed"]
    assert actions == [(phase, host) for phase in ("diagnostic", "formal") for host in h.DEFAULT_MODELS]
    log = capsys.readouterr().err
    assert "PRIVATE" not in log and '"matched": 2' in log and '"message_count": 1' in log


def test_failed_preflight_does_not_launch_or_replace_formal_evidence(monkeypatch):
    actions = coordinate(monkeypatch, ready=False)
    assert capture() is None
    assert actions == [("diagnostic", host) for host in h.DEFAULT_MODELS]


def test_cli_and_api_both_reject_failed_preflight_without_replacing_receipt(tmp_path, monkeypatch):
    actions = coordinate(monkeypatch, ready=False)
    output = tmp_path / "release/evidence/host-smoke.json"
    output.parent.mkdir(parents=True)
    output.write_bytes(b"previous receipt")
    policy = tmp_path / "config/host-capabilities.json"
    policy.parent.mkdir()
    policy.write_bytes((ROOT / "config/host-capabilities.json").read_bytes())
    assert h.main(["record", "--root", str(tmp_path), "--recorder-identity", "review-coordinator",
                   "--output", str(output)]) == 1
    assert output.read_bytes() == b"previous receipt"
    assert actions == [("diagnostic", host) for host in h.DEFAULT_MODELS]
    with pytest.raises(TypeError):
        h.record(ROOT, recorder_identity="review-coordinator", parity=object())
    with pytest.raises(ValueError, match="splicing"):
        h.record(ROOT, recorder_identity="review-coordinator", existing={})
    assert len(actions) == len(h.DEFAULT_MODELS)


def test_argument_drift_prevents_formal_success(monkeypatch):
    coordinate(monkeypatch, drift=True)
    with pytest.raises(RuntimeError, match="differs"):
        capture()


@pytest.mark.parametrize("successful", [False, True])
def test_missing_dispatch_preserves_failure_but_cannot_authorize_success(monkeypatch, successful):
    coordinate(monkeypatch, successful=successful, skip=True)
    if successful:
        with pytest.raises(RuntimeError, match="Incomplete"):
            capture()
    else:
        assert capture()["behavior_probes"][0]["passed"] is False


def test_invalid_identity_rejected_before_any_paid_calls(monkeypatch):
    actions = coordinate(monkeypatch)
    with pytest.raises(ValueError, match="recorder"):
        h.record(ROOT, host_models=h.DEFAULT_MODELS, recorder_identity="  x  ")
    assert not actions


def test_dispatch_checks_the_actual_argv_before_launch_and_never_sends_the_solution(monkeypatch):
    import subprocess
    case = next(c for c in h.load_behavior_cases(ROOT) if c["id"] == h.PREFLIGHT_BEHAVIOR_CASE_ID)
    parity = h.LaunchParity(["cursor"], case["id"])
    calls = []
    discovery = dict(host="cursor", model="auto", status="pass", returncode=0, passed=True,
                     attempted=True, fresh_session=True, missing=[], workspace_unchanged=True,
                     git_state_unchanged=True)
    monkeypatch.setattr(h, "_workspace_digest", lambda _: "source")
    monkeypatch.setattr(h, "_git_state_digest", lambda _: "index")
    monkeypatch.setattr(h, "_executable_attestation", lambda *_: {"available": True})
    monkeypatch.setattr(h, "_host_command", lambda root, cwd, host, prompt, model: (
        "cli", ["cli", "--model", model, prompt + (" " if calls else "")]))

    def launch(host, command, cwd, timeout):
        calls.append(command)
        assert all(name not in command[-1] for name in h.SKILL_NAMES)
        request = json.loads(command[-1])
        assert request["operation"] == "read-procedure/v1"
        assert request["scenario"] == case["prompt"] and request["lines"][-1] == "Delivery:"
        contract = (ROOT / "AGENTS.md").read_text("utf-8")
        assert "without reopening" in contract and "one batch" in contract
        return subprocess.CompletedProcess(command, 1, "", "")

    monkeypatch.setattr(h, "_run_host_process", launch)

    def dispatch():
        return h.run_behavior_probe(ROOT, "cursor", case, "auto", "source", "index",
                                    version="v1", discoveries=(discovery,), parity=parity)

    # Unit-test input comparison alone. A real failed preflight stops earlier in record().
    assert not dispatch()["passed"]
    parity.begin_record()
    with pytest.raises(RuntimeError, match="differs"):
        dispatch()
    assert len(calls) == 1
