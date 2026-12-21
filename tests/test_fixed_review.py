from dataclasses import replace
import json
from pathlib import Path

import pytest

from tools import prepared_delivery as delivery
from tools.decision_scope import Score, Tally
from tools.decision_trials import generate
from tools.decision_protocol import questions
from tools.prepared_context import Prepared, Source
from tools.agent_exchange import Run


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def decisions(monkeypatch):
    sample = generate(ROOT / "config/decision-trials.json", seed=73)
    scope = next(v for v in sample.values() if v.expected()["action"] == "accept")
    cases = {"release": replace(scope, score=Score(86, 100, 99), tests=Tally(999, 1035))}
    params = dict(root=ROOT, operation="completion-review", config_sha256="config", lock_sha256="lock",
                  host="codex", model="explicit", verify=lambda *_: True)

    def prepare(root, *, task, **kwargs):
        return Prepared("completion-review", task, (Source("verification-before-completion", "sha", "body"),),
                        Run.new("pin", "candidate"), True)

    monkeypatch.setattr(delivery, "prepare", prepare)
    return cases, params


def test_no_free_text_escape_hatch_for_decisions(decisions, monkeypatch):
    _, params = decisions
    monkeypatch.setattr(delivery, "_invoke", lambda *_: pytest.fail("charged before scope validation"))
    with pytest.raises(ValueError, match="fixed scopes"):
        delivery.deliver(**params, task="Review the release")


def test_mixed_tasks_never_share_a_worker_or_denominator(decisions, monkeypatch):
    cases, params = decisions
    root = cases["release"]
    different = replace(root.task, revision=root.task.revision + 1)
    cases["other"] = replace(root, task=different, observations=())
    monkeypatch.setattr(delivery, "_invoke", lambda *_: pytest.fail("started a mixed approval"))
    with pytest.raises(ValueError, match="separately"):
        delivery.review(**params, scopes=cases)


@pytest.mark.parametrize("change", [
    "add", "drop", "wrong", "metric", "prose", "free", "swap", "duplicate", "untrusted", "ok",
])
def test_no_agent_denominator_reaches_the_consumer(decisions, monkeypatch, change):
    cases, params = decisions
    reviews = []
    def inspect(req, raw):
        reviews.append(raw)
        return change != "untrusted"

    def answer(req, *_):
        doc = json.loads(delivery._document(req).decode().splitlines()[-1])
        assert doc["task"] == questions(cases)
        assert "decisions" not in doc["task"]["release"]
        row = cases["release"].expected()
        result = {"release": row}
        if change == "add":
            row["decisions"]["extra"] = "verified"
        if change == "drop":
            row["decisions"].popitem()
        if change == "metric":
            row["score"] = {"value": 86, "maximum": 99}
        if change == "prose":
            row["reason"] = "86/99, total 1/4"
        if change == "wrong":
            row["action"] = "accept"
        if change == "free":
            result = "status 86/99, 1/4"
        if change == "swap":
            result["substitute"] = result.pop("release")
        raw = json.dumps({"receipt": req.run.run_id, "result": result})
        if change == "duplicate":
            return raw.replace('"action":', '"action": "accept", "action":')
        return raw

    params["verify"] = inspect
    monkeypatch.setattr(delivery, "_invoke", answer)
    if change != "ok":
        with pytest.raises(ValueError):
            delivery.review(**params, scopes=cases)
        assert bool(reviews) == (change == "untrusted")
        return
    output = delivery.review(**params, scopes=cases)["release"]
    assert len(reviews) == 1 and output["action"] == "hold"
    assert output["score"] == dict(value=86, maximum=100, threshold=99)
    assert output["tests"] == dict(passed=999, total=1035)
    assert output["acceptance"]["total"] == len(cases["release"].task.checks)
