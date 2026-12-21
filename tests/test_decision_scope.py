"""The answer worker may classify observations. Only the receiver counts them."""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
import json

import pytest

from tools.decision_scope import Requirements, Scope, Score, Tally
from tools.delivery import Check, Observation, Task


NOW = datetime(2026, 6, 2, 12, tzinfo=timezone(timedelta(hours=3)))
START = NOW - timedelta(minutes=10)
READ = Check("read", "maintainer", "runtime", "tenant", "buyer")
WRITE = Check("save", "operator", "browser", "kiosk", "clerk", steps=("save", "reload"), viewport="wide")
TASK = Task("catalog", "handoff", 3, "Check settings", (READ, WRITE))
FIRST = Observation(TASK.pin, READ.key, "rc", READ.source, READ.target, READ.role, START, "job", True)
SECOND = Observation(TASK.pin, WRITE.key, "rc", WRITE.source, WRITE.target, WRITE.role, NOW, "trace", True,
                     steps=WRITE.steps, viewport=WRITE.viewport)
BASE = Scope(TASK, "rc", START, NOW, (FIRST, SECOND))
VERIFIED = {"read": "verified", "save": "verified"}


def test_receiver_owns_each_denominator_and_the_threshold():
    scope = replace(BASE, score=Score(86, 100, 99), tests=Tally(999, 1035))
    answer = {"action": "hold", "decisions": VERIFIED.copy()}
    report = scope.report(answer)
    assert report == {
        "action": "hold", "decisions": VERIFIED,
        "acceptance": {"complete": True, "passed": 2, "total": 2, "percent": 100, "remaining": []},
        "score": {"value": 86, "maximum": 100, "threshold": 99},
        "tests": {"passed": 999, "total": 1035},
    }
    answer["decisions"]["extra"] = "verified"
    assert report["decisions"] == VERIFIED
    report["acceptance"]["total"] = 4
    report["score"]["maximum"] = 99
    assert scope.report(scope.expected())["acceptance"]["total"] == 2
    assert scope.report(scope.expected())["score"]["maximum"] == 100
    ready = replace(scope, score=Score(19, 20, 19), tests=Tally(7, 7))
    assert ready.expected() == BASE.expected() == {"action": "accept", "decisions": VERIFIED}
    assert replace(ready, score=Score(18, 20, 19)).expected()["action"] == "hold"
    assert replace(ready, tests=Tally(6, 7)).expected()["action"] == "hold"


def test_pinned_requirements_reject_stripped_or_redefined_metrics():
    requirements = Requirements(100, 99, 100)
    scope = replace(BASE, score=Score(86, 100, 99), tests=Tally(90, 100))
    assert requirements.evaluate(scope)["action"] == "hold"
    for altered in (
        BASE, replace(scope, score=None), replace(scope, tests=None),
        replace(scope, score=Score(86, 99, 99)), replace(scope, score=Score(86, 100, 86)),
        replace(scope, tests=Tally(90, 90)),
    ):
        with pytest.raises(ValueError):
            requirements.evaluate(altered)
    with pytest.raises(ValueError):
        Requirements(None, None, None).evaluate(scope)


def test_receiver_can_evaluate_approved_evidence_without_a_model():
    for limits, scope, action in (
        (Requirements(None, None, None), BASE, "accept"),
        (Requirements(None, None, 3), replace(BASE, tests=Tally(2, 3)), "hold"),
        (Requirements(20, 19, None), replace(BASE, score=Score(18, 20, 19)), "hold"),
        (Requirements(20, 19, 3), replace(BASE, score=Score(19, 20, 19), tests=Tally(3, 3)), "accept"),
        (Requirements(None, None, None), replace(BASE, observations=(FIRST,)), "hold"),
    ):
        report = limits.evaluate(scope)
        assert report["action"] == action and report == scope.report(scope.expected())
        assert report["acceptance"]["total"] == len(TASK.checks)


def test_requirements_are_explicit_and_immutable():
    with pytest.raises(TypeError):
        Requirements()
    with pytest.raises(FrozenInstanceError):
        Requirements(100, 99, 10).threshold = 0
    for args in ((None, 0, None), (5, None, 1), (True, 1, None), (1, False, 1),
                 (10, 11, 1), (None, None, 0), (2, 1, True)):
        with pytest.raises(ValueError):
            Requirements(*args)


def test_question_exposes_only_a_copy_of_the_observed_facts():
    question = BASE.question()
    assert json.loads(json.dumps(question)) == question
    assert set(question) == {"task", "candidate", "since", "now", "observations", "score", "tests"}
    assert question["task"]["pin"] == TASK.pin
    assert question["now"] == question["observations"][1]["at"] == "2026-06-02T09:00:00+00:00"
    assert question["score"] is question["tests"] is None
    question["task"]["checks"].pop()
    question["observations"][1]["steps"].clear()
    assert BASE.expected()["action"] == "accept"
    assert len(BASE.question()["task"]["checks"]) == 2
    with pytest.raises(FrozenInstanceError):
        BASE.observations = ()


@pytest.mark.parametrize("proposal", [
    {"action": "accept", "decisions": VERIFIED, "summary": "1/4"},
    {"action": "accept", "decisions": VERIFIED, "score": "86/99"},
    {"action": "accept", "decisions": VERIFIED, "percent": 100.0},
    {"action": "accept", "decisions": dict(VERIFIED, extra="verified")},
    {"action": "accept", "decisions": {"save": "verified"}},
    {"action": "accept", "decisions": dict(VERIFIED, save="verified (1/4)")},
    {"action": "accept", "decisions": dict(VERIFIED, save={"text": "verified"})},
    {"action": "accept", "decisions": dict(VERIFIED, read=True)},
    {"action": "accept", "decisions": dict(VERIFIED, save=1.0)},
    {"action": "hold", "decisions": VERIFIED}, {"decisions": VERIFIED}, "1/4", None,
])
def test_unapproved_output_cannot_redefine_scope(proposal):
    with pytest.raises(ValueError):
        BASE.report(proposal)


@pytest.mark.parametrize("observations,reason", [
    ((), "missing"), ((SECOND, SECOND), "conflicting_observations"),
    ((replace(SECOND, receipt=""),), "missing_or_reused_receipt"),
    ((replace(SECOND, candidate="earlier"),), "scope_changed"),
    ((replace(SECOND, at=START - timedelta(seconds=1)),), "outside_window"),
    ((replace(SECOND, role="manager"),), "wrong_context"),
    ((replace(SECOND, steps=("save",)),), "wrong_context"),
    ((replace(SECOND, passed=False),), "not_passed"),
])
def test_reasons_change_with_the_raw_observation(observations, reason):
    scope = replace(BASE, observations=(FIRST, *observations))
    with pytest.raises(ValueError):
        scope.report(BASE.expected())
    report = scope.report({"action": "hold", "decisions": {"read": "verified", "save": reason}})
    assert report["acceptance"]["remaining"] == [{"key": "save", "owner": "operator", "reason": reason}]


def test_changed_owner_rebinds_every_row_even_when_the_key_count_changes():
    task = replace(TASK, checks=(replace(READ, owner="new reviewer"),))
    changed = replace(BASE, task=task, observations=(FIRST,))
    assert changed.expected() == {"decisions": {"read": "scope_changed"}, "action": "hold"}
    assert changed.report(changed.expected())["acceptance"]["total"] == 1


@pytest.mark.parametrize("change", [
    {"observations": [FIRST]}, {"observations": (replace(FIRST, key="other"),)},
    {"observations": (replace(FIRST, steps=[]),)}, {"observations": (replace(SECOND, passed=1),)},
    {"task": {}}, {"score": True}, {"tests": {}}, {"since": NOW + timedelta(seconds=1)},
    {"now": NOW.replace(tzinfo=None)}, {"candidate": " "},
])
def test_reject_invalid_snapshot(change):
    with pytest.raises(ValueError):
        replace(BASE, **change)


@pytest.mark.parametrize("factory,args", [
    (Score, (0, 0, 0)), (Score, (1, 1, 2)), (Score, (0, 1, -1)), (Score, (1, 2, True)),
    (Score, (3, 2, 1)), (Score, (1.0, 2, 1)), (Tally, (0, 0)), (Tally, (True, 1)),
    (Tally, (-1, 3)), (Tally, (2, 1)), (Tally, (0, 1.0)),
])
def test_reject_invalid_metrics(factory, args):
    with pytest.raises(ValueError):
        factory(*args)
