import json
from pathlib import Path
import subprocess

import pytest

from tools import host_smoke as h

ROOT = Path(__file__).resolve().parents[1]


def _run(monkeypatch, mutation, host="cursor", scopes=None):
    case = next(c for c in h.load_behavior_cases(ROOT) if c["id"] == "public-spec-review-only")
    name = case["expected_skills"][0]
    text = f"Skills: {name}\n" + "\n".join(
        f"Obligation O{i}: Review the supplied facts and retain unverified scope."
        for i, _ in enumerate(case["required_obligations"], 1)
    ) + "\nDelivery: Hand off the review with its explicit evidence limitations."
    if scopes:
        case = h.challenge(scopes)
        name = case["expected_skills"][0]
        text = (f"Skills: {name}\nObligation O1: Compare the approved evidence against each candidate."
                + "\nDelivery: " + json.dumps({key: scope.expected() for key, scope in scopes.items()}))
    path = ROOT / ".agents" / "skills" / name / "SKILL.md"
    body = path.read_bytes().decode()
    lines = body.count("\n") + 1
    read = {"args": {"path": str(path)}, "result": {"success": {
        "content": body, "isEmpty": False, "exceededLimit": False,
        "totalLines": lines, "fileSize": path.stat().st_size, "path": str(path),
        "readRange": {"startLine": 1, "endLine": lines},
    }}}
    event = {"type": "tool_call", "subtype": "completed", "call_id": "read-1",
             "tool_call": {"readToolCall": read, "toolCallId": "read-1"}}
    answer = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}
    final = {"type": "result", "subtype": "success", "is_error": False, "result": text}
    first = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Loading now."}]}}
    rows = {
        "ordered": [event, answer, final],
        "early": [first, event, answer, final],
        "absent": [event, final],
        "post": [event, final, answer],
        "wrong": [event, answer, {**final, "result": text+" "}],
        "stale": [event, answer, final],
        "corrupt": [event, answer, final],
    }[mutation]
    if mutation == "corrupt":
        read["result"]["success"]["content"] = body.swapcase()
    calls = []
    def execute(host, command, cwd, timeout):
        calls.append(command)
        assert name not in command[-1] and body not in command[-1]
        return subprocess.CompletedProcess(command, 0, "\n".join(map(json.dumps, rows)), "")

    monkeypatch.setattr(h, "_run_host_process", execute)
    monkeypatch.setattr(h, "_host_command", lambda root, cwd, host, prompt, model: (str(Path(h.__file__)), ["cli", prompt]))
    monkeypatch.setattr(h, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(h, "_git_state_digest", lambda root: "git")
    discovery = dict(host=host, model="changed" if mutation == "stale" else "auto", status="pass",
                     returncode=0, passed=True, attempted=True, fresh_session=True, missing=[],
                     workspace_unchanged=True, git_state_unchanged=True)
    try:
        result = h.run_behavior_probe(ROOT, host, case, "auto", "workspace", "git",
                                      version="v1", discoveries=(discovery,), decision_scopes=scopes)
    finally:
        assert len(calls) == (0 if mutation == "stale" else 1)
    return result


def test_real_dispatch_boundary_keeps_coordinator_progress_off_the_answer_channel(monkeypatch, capsys):
    result = _run(monkeypatch, "ordered")
    assert result["passed"], result["missing"]
    proof = result["capabilities"]
    assert proof["delivery"] == "result" and proof["ready"]
    assert proof["completed_skill_reads"] == 1 and proof["late_skill_reads"] == 0
    output = capsys.readouterr()
    assert not output.out and json.loads(output.err)["kind"] == "progress"
    assert "Obligation" not in output.err + json.dumps(proof)


@pytest.mark.parametrize("mutation", ["early", "absent", "post", "wrong", "corrupt"])
def test_exit_zero_cannot_override_the_independent_native_trace(monkeypatch, mutation):
    result = _run(monkeypatch, mutation)
    assert not result["passed"] and result["status"] == "fail"
    proof = result["capabilities"]
    assert proof["delivery"] == "blocked" and not proof["ready"]
    if mutation == "early":
        assert proof["message_count"] == 2 and proof["late_skill_reads"] == 1
        assert "selected_body" in proof["passed"] and "read_before_text" not in proof["passed"]
        assert "telemetry-protocol:tool-after-delivery" in result["missing"]


def test_correct_decision_after_a_preamble_still_fails_native_acceptance(monkeypatch):
    scopes = h.generate(ROOT / "config/decision-trials.json", seed=732)
    row = _run(monkeypatch, "early", scopes=scopes)
    assert row["message_comparisons"] == ["invalid-record", "decisions-match"]
    assert row["capabilities"]["delivery"] == "blocked"
    assert not row["passed"] and not h.evaluate(scopes, row)["ok"]


def test_unverified_discovery_cannot_dispatch(monkeypatch):
    with pytest.raises(ValueError, match="discovery"):
        _run(monkeypatch, "stale")


@pytest.mark.parametrize("key", ["skill", "body"])
def test_nested_reader_result_cannot_override_a_duplicate_field(key):
    payload = h.read_skill(ROOT, "public-spec-apply")
    canonical = json.dumps(payload)
    duplicate = '{"' + key + '":"untrusted",' + canonical[1:]
    message = {"type": "text", "text": canonical}
    item = {"server": h.SKILL_PROBE_SERVER, "tool": "read_skill", "status": "completed",
            "arguments": {"name": payload["skill"]}, "result": {"content": [message]}}
    assert h._codex_skill_read_summary(item, ROOT)
    message["text"] = duplicate
    assert h._codex_skill_read_summary(item, ROOT) is None


def test_skill_discovery_cannot_overwrite_the_first_reported_source():
    inventory = '[{"name":"guide","source":"unexpected","source":"reviewed"}]'
    assert h.parse_skill_inventory(inventory) == []
