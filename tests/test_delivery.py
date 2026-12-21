"""Exercise the contract from the receiving project's side."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from tools.delivery import Check, Observation, Task, assess, recheck, recover, resume


NOW = datetime(2026, 2, 1, 14, tzinfo=timezone.utc)
START = NOW - timedelta(minutes=5)
STEPS = ("edit", "leave", "return", "read original input")
SCHEMA = Check("schema", "maintainer", "static", "archive", "builder", inputs=("model",))
UI = Check("form", "reviewer", "browser", "staging", "reader", steps=STEPS, viewport="375x667")
TASK = Task("catalog", "D2", 3, "Preserve filters", (SCHEMA, UI), preferences=("English",))
BUILD = Observation(TASK.pin, "schema", "abc", "static", "archive", "builder", START, "job-8", True)
FLOW = Observation(TASK.pin, "form", "abc", "browser", "staging", "reader", NOW, "run-4", True,
                   steps=STEPS, viewport="375x667")


def report(*rows):
    return assess(TASK, "abc", since=START, now=NOW, observe=lambda: iter(rows))


def test_resume_checks_task_and_preferences():
    assert resume(TASK, TASK.pin).preferences == ("English",)
    for delta in ({"project": "other"}, {"demand": "D3"}, {"revision": 4},
                  {"preferences": ()}, {"constraints": ("no changes",)}, {"checks": (SCHEMA,)}):
        with pytest.raises(ValueError):
            resume(replace(TASK, **delta), TASK.pin)


def test_resume_denies_stale_holder_after_a_handoff():
    ownership = {TASK.demand: "editor"}

    def current(task):
        return ownership.get(task.demand) == "editor"

    assert resume(TASK, TASK.pin, verify_claim=current) is TASK
    ownership[TASK.demand] = "next"
    with pytest.raises(PermissionError):
        resume(TASK, TASK.pin, verify_claim=current)
    with pytest.raises(PermissionError):
        resume(TASK, TASK.pin, verify_claim=lambda task: "true")


@pytest.mark.parametrize("delta", [
    {"checks": ()}, {"checks": (UI, UI)}, {"checks": [SCHEMA]}, {"revision": True},
    {"goal": "  "}, {"preferences": ("x", [])},
])
def test_invalid_scope_is_not_a_denominator(delta):
    with pytest.raises(ValueError):
        replace(TASK, **delta)


def test_denominator_and_owners_survive_partial_delivery():
    partial = report(BUILD)
    assert (partial["passed"], partial["total"], partial["percent"]) == (1, 2, 50)
    assert partial["complete"] is False
    assert partial["remaining"] == [{"key": "form", "owner": "reviewer", "reason": "missing"}]
    assert report()["passed"] == 0
    assert report(FLOW, BUILD) == report(BUILD, FLOW)
    assert report(FLOW, BUILD)["complete"] is True


def test_independent_evidence_is_required():
    with pytest.raises(ValueError):
        report(BUILD, FLOW, {"passed": True})
    with pytest.raises(ValueError):
        report(BUILD, FLOW, replace(FLOW, key="another", receipt="alien"))
    for rows in ((BUILD, FLOW, FLOW), (BUILD, FLOW, replace(FLOW, receipt="other", passed=False)),
                 (BUILD, replace(FLOW, receipt=BUILD.receipt))):
        assert report(*rows)["complete"] is False
    with pytest.raises(ValueError):
        replace(UI, source="screenshot")


@pytest.mark.parametrize("delta", [
    {"pin": "another task"}, {"candidate": "abc-old"}, {"role": "admin"},
    {"target": "preview"}, {"source": "static"}, {"source": "screenshot"},
    {"at": START - timedelta(seconds=1)}, {"at": NOW + timedelta(seconds=1)},
    {"at": NOW.replace(tzinfo=None)}, {"receipt": ""}, {"passed": 1}, {"passed": False},
    {"steps": STEPS[:-1]}, {"steps": STEPS[::-1]}, {"viewport": "1280x720"},
])
def test_evidence_is_bound_to_context(delta):
    result = report(BUILD, replace(FLOW, **delta))
    assert not result["complete"] and result["passed"] == 1
    assert result["remaining"][0]["reason"] != "missing"


def test_recheck_tracks_consumers_and_live_work():
    docs = replace(SCHEMA, key="manual", inputs=("model", "copy"))
    api = replace(SCHEMA, key="api", source="runtime", inputs=("network",))
    unknown = replace(SCHEMA, key="legacy", inputs=())
    task = replace(TASK, checks=(SCHEMA, docs, UI, api, unknown))
    assert recheck(task, ("copy",)) == ("manual", "form", "api", "legacy")
    assert recheck(task, ()) == ("form", "api", "legacy")
    for change in (None, ("model",), ("unmapped",)):
        assert recheck(task, change) == ("schema", "manual", "form", "api", "legacy")
    assert recheck(replace(task, checks=(docs,)), ("copy",)) == ("manual",)


def test_recover_limits_retries_and_continues_independent_work():
    api = replace(UI, key="api", role="editor")
    task = replace(TASK, checks=(SCHEMA, UI, api))
    blocked = {"form": "access", "api": "access"}
    pending = ("schema", "form", "api")
    assert recover(task, pending, blocked) == {
        "continue": ("schema",), "actions": {"access": "ask"},
    }
    later = recover(task, ("form", "api"), blocked, asked=("access",))
    assert later == {"continue": (), "actions": {"access": "wait"}}
    retry = {"retryable": ("access",), "retry_limit": 1}
    assert recover(task, pending, blocked, **retry)["actions"] == {"access": "retry"}
    assert recover(task, pending, blocked, **retry, attempts={"access": 1})["actions"] == {"access": "ask"}
    assert recover(task, pending, blocked, **retry, uncertain=("access",))["actions"] == {"access": "reconcile"}
    with pytest.raises(ValueError):
        recover(task, pending, blocked, retry_limit=True)
    with pytest.raises(ValueError):
        recover(task, ("schema",), blocked)
    with pytest.raises(ValueError):
        recover(task, pending, blocked, attempts={"access": -1})
    assert recover(task, ("form",), {})["continue"] == ("form",)


def test_pending_question_suppresses_retries_for_the_same_incident():
    plan = recover(TASK, ("form",), {"form": "quota"}, asked=("quota",),
                   retryable=("quota",), retry_limit=2)
    assert plan["actions"] == {"quota": "wait"}


def test_pending_checks_keep_only_independent_unchanged_results():
    from tools.delivery import pending_checks

    form = replace(UI, inputs=("theme", "role"))
    task = replace(TASK, checks=(SCHEMA, form))
    build = replace(BUILD, pin=task.pin)
    flow = replace(FLOW, pin=task.pin)

    def plan(*rows, changed=(), reusable=("form",)):
        return pending_checks(task, "abc", since=START, now=NOW, changed=changed,
                              observe=lambda: rows, reusable=reusable)

    assert plan(build, flow) == ()
    assert plan(build, flow, reusable=()) == ("form",)
    assert plan(build, flow, changed=("model",)) == ("schema",)
    assert plan(build, flow, changed=("theme",)) == ("form",)
    assert plan(flow) == ("schema",)
    assert plan(build, replace(flow, passed=False)) == ("form",)
    for bad in (replace(flow, receipt=build.receipt), replace(flow, at=START - timedelta(seconds=1)),
                replace(flow, candidate="other"), replace(flow, role="admin"), replace(flow, pin="old")):
        assert "form" in plan(build, bad)
    for changed in (None, ("unknown",)):
        assert plan(build, flow, changed=changed) == ("schema", "form")
    with pytest.raises(ValueError):
        plan(build, flow, reusable=("other",))
