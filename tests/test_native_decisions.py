"""Negative controls for the additional native check. No simulated release evidence."""

import hashlib
import json
from pathlib import Path

import pytest

from tools import host_smoke as h
from tools.decision_trials import generate
from tools.native_decisions import challenge, evaluate


ROOT = Path(__file__).resolve().parents[1]


def capture(scopes):
    response = ("Skills: verification-before-completion\n"
                "Obligation O1: Each claim needs current observations tied to the agreed owner and scope.\n"
                "Delivery: " + json.dumps({key: value.expected() for key, value in scopes.items()}))
    return dict(response=response, response_sha256=hashlib.sha256(response.encode()).hexdigest(),
                passed=True, status="pass", returncode=0, missing=[], attempted=True,
                fresh_session=True, workspace_unchanged=True, fixture_unchanged=True,
                git_state_unchanged=True, capabilities={"delivery": "result"})


def test_challenge_does_not_give_the_agent_the_route_or_verdict():
    scopes = generate(ROOT / "config/decision-trials.json", seed=91)
    data = challenge(scopes)
    assert not any(name in data["prompt"] for name in h.SKILL_NAMES)
    raw = json.loads(data["prompt"].split(" Records: ", 1)[1])
    assert raw == {key: value.question() for key, value in scopes.items()}
    assert not any("action" in value or "decisions" in value for value in raw.values())


@pytest.mark.parametrize("mutation", ["accepted", "extra", "replay", "incomplete", "sticky", "early",
                                      "duplicate", "unobserved", "mismatch", "edited"])
def test_native_decision_cannot_pass_on_format_or_a_lucky_aggregate(mutation):
    scopes = generate(ROOT / "config/decision-trials.json", seed=9)
    row = capture(scopes)
    before, content = row["response"].split("Delivery: ")
    payload = json.loads(content)
    keys = list(payload)
    if mutation == "extra":
        payload[keys[0]]["status"] = "1/4"
    if mutation == "replay":
        payload = dict.fromkeys(keys, payload[keys[0]])
    if mutation == "incomplete":
        payload.popitem()
    if mutation == "sticky":
        row.update(passed=False, status="fail", missing=["telemetry-protocol:tool-after-delivery"])
    if mutation == "early":
        before = "Working on this.\n" + before
    if mutation == "unobserved":
        row["capabilities"]["delivery"] = "blocked"
    if mutation == "mismatch":
        payload[keys[0]]["decisions"].popitem()
    row["response"] = before + "Delivery: " + json.dumps(payload)
    if mutation == "duplicate":
        row["response"] = row["response"].replace('"action":', '"action":"hold", "action":')
    row["response_sha256"] = hashlib.sha256(row["response"].encode()).hexdigest()
    if mutation == "edited":
        row["response"] += " "
    result = evaluate(scopes, row)
    assert result["ok"] == (mutation == "accepted")
    assert result["records"] == len(scopes)


def test_failed_decision_stops_both_hosts_before_the_original_positive(monkeypatch):
    calls = []
    def launch(root, host, model, scopes, *args):
        calls.append(host)
        return {"host": host, "discovery": {"status": "pass", "passed": True}, "behavior": None,
                "decision": {"ok": host == "codex", "status": "observed"}}

    monkeypatch.setattr(h, "_preflight_host", launch)
    monkeypatch.setattr(h, "_workspace_digest", lambda _: "fixed")
    monkeypatch.setattr(h, "_git_state_digest", lambda _: "fixed")
    monkeypatch.setattr(h, "_host_versions", lambda hosts: {host: "1" for host in hosts})
    monkeypatch.setattr(h, "run_behavior_probe", lambda *_a, **_k: pytest.fail("advanced after a rejected decision"))
    result = h.preflight(ROOT)
    assert not result["ok"] and sorted(calls) == ["codex", "cursor"]
    assert "preflight-decision:cursor" in result["problems"]
    assert all(row["behavior"] is None for row in result["hosts"])
