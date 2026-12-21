import json
from dataclasses import replace
from pathlib import Path

import pytest

from tools import product_acceptance as product


def test_priority_and_sensitivity():
    weights = json.loads((Path(__file__).parents[1] / "config/benefit.json").read_text(encoding="utf-8"))
    ratings = dict.fromkeys(weights, 5)
    assert product.priority_score(ratings, weights) == 100
    assert product.priority_score({**ratings, "reach": 3}, weights) == 94
    assert product.priority_score({"impact": 4, "risk": 2}, {"impact": 70, "risk": 30}) == 68


@pytest.mark.parametrize("ratings,weights", [
    ({}, {}), ({"a": 4}, {"b": 100}), ({"a": True}, {"a": 100}),
    ({"a": 0}, {"a": 100}), ({"a": 6}, {"a": 100}), ({"a": 4}, {"a": 90}),
    ({"a": 5, "b": 1}, {"a": 110, "b": -10}), ({" ": 2}, {" ": 100}),
])
def test_priority_refuses_unusable_policy(ratings, weights):
    with pytest.raises(ValueError):
        product.priority_score(ratings, weights)


def test_benefit_against_baseline():
    assert product.benefit_delta(25, 18, direction="decrease") == 7
    assert product.benefit_delta(7, 5, direction="increase") == -2
    assert product.benefit_delta(0, 0, direction="increase") == 0
    for baseline, result, direction in [(0, float("nan"), "increase"), (True, 0, "decrease"),
                                        (None, 5, "increase"), (1, 3, "either")]:
        with pytest.raises(ValueError):
            product.benefit_delta(baseline, result, direction=direction)


def test_dispatch_uses_configured_capable_provider():
    for provider in ("editor", "region-b/reviewer"):
        role = {provider: {"read", "sort"}, "fallback": {"send"}}
        assert not product.dispatch_issues(provider, {"read"}, role, (provider,))
        assert product.dispatch_issues(provider, {"read"}, role, ())
        assert product.dispatch_issues(provider, {"read"}, role, ("fallback",))
        assert product.dispatch_issues(provider, {"read"}, role, (provider, provider))
        assert not product.dispatch_issues(provider, {"send"}, role, ())
        assert product.dispatch_issues(provider, {"send"}, role, (provider,))
        assert product.dispatch_issues(provider, {"read"}, {}, (provider,))
        assert product.dispatch_issues(None, {"read"}, role, ("fallback",))
    with pytest.raises(ValueError):
        product.dispatch_issues(None, set(), {}, ())


def _login():
    return product.LoginSurface(
        candidate="r7", target="test/east", role="editor", route="/sign-in",
        frontend="web-3", backend="api-2", viewport="390x844",
        assets={"app.css": "css-v3", "app.js": "js-v3"},
        styles={"form.display": "grid"}, layout={"icon.width": "16px"},
    )


def test_login_requires_independent_identity_and_rendering_before_credentials():
    expected = _login()
    assert not product.login_issues(expected, _login())
    assert product.login_issues(expected, None) == ("unobserved",)
    with pytest.raises(ValueError):
        product.login_issues(expected, expected)
    for key in ("candidate", "target", "role", "route", "frontend", "backend", "viewport"):
        changed = replace(_login(), **{key: "other"})
        assert product.login_issues(expected, changed) == (key,)
    for key in ("assets", "styles", "layout"):
        missing = replace(_login(), **{key: {}})
        assert product.login_issues(expected, missing) == (key,)
        with pytest.raises(ValueError):
            product.login_issues(missing, _login())
    with pytest.raises(ValueError):
        product.login_issues(replace(expected, styles={"color": " "}), _login())


def test_login_rejects_partial_assets_and_loaded_but_unapplied_styles():
    assets = {"app.js": "js-v3"}
    observed = replace(_login(), assets=assets)
    assets["app.css"] = "css-v3"
    assert product.login_issues(_login(), observed) == ("assets",)
    unstyled = replace(_login(), styles={"form.display": "block"}, layout={"icon.width": "160px"})
    assert product.login_issues(_login(), unstyled) == ("styles", "layout")


def _run(*steps):
    return product.Journey("r7", "tenant-a", "reviewer", "390x844", "physical", steps)


def test_journey_preserves_capabilities_and_context():
    step = product.Step
    for field, draft in (("cost", "draft A"), ("area", "草稿")):
        contract = _run(
            step("edit", {"input": draft}, ()),
            step("details", {field: None}, ()),
            step("back", {"input": draft, "focus": "edit"}, ()),
        )
        actual = _run(
            step("edit", {"input": draft}, ()), step("details", {field: None, "unit": "x"}, ()),
            step("back", {"input": draft, "focus": "edit"}, ()),
        )
        assert not product.journey_issues(contract, actual)
        for context in ({"role": "admin"}, {"viewport": "1024x768"}, {"environment": "tenant-b"},
                        {"candidate": "r6"}):
            assert product.journey_issues(contract, replace(actual, **context))
        for values in ({field: ""}, {"unit": "x"}, {field: "0"}):
            assert product.journey_issues(contract, _run(
                actual.steps[0], step("details", values, ()), actual.steps[2]))
        stale = step("back", {"input": "different draft", "focus": "edit"}, ())
        assert product.journey_issues(contract, _run(*actual.steps[:2], stale))
        assert product.journey_issues(contract, _run())


def test_missing_effect_observation_cannot_confirm_no_write():
    expected = _run(product.Step("cancel", {"state": "draft"}, ()))
    unobserved = _run(product.Step("cancel", {"state": "draft"}))
    assert "1.effects" in product.journey_issues(expected, unobserved)


def test_journey_checks_order_and_effects():
    step = product.Step
    contract = _run(
        step("cancel", {"state": "draft"}, ()),
        step("confirm", {"state": "saved", "job": "failed"}, ("save",)),
        step("retry", {"state": "saved", "job": "done"}, ("run",)),
    )
    before, save, retry = contract.steps
    actual = _run(step("cancel", {"state": "draft"}, ()),
                  step("confirm", {"state": "saved", "job": "failed"}, ("save",)),
                  step("retry", {"state": "saved", "job": "done"}, ("run",)))
    assert not product.journey_issues(contract, actual)
    for wrong in (
        (before, retry, save), (before, save), (before, save, retry, retry),
        (replace(before, effects=("save",)), save, retry),
        (before, replace(save, effects=()), retry),
        (before, save, replace(retry, effects=("save", "run"))),
        (before, replace(save, values={"state": "failed", "job": "failed"}), retry),
    ):
        assert product.journey_issues(contract, _run(*wrong))


def test_journey_enforces_device_and_latency():
    contract = _run(product.Step("refresh", {"status": "current"}, ()))
    budget = product.TimingBudget(p95_ms=30, min_samples=20, max_ms=50)

    def compare(actual, samples):
        return product.journey_issues(contract, actual, budget=budget, samples_ms=samples)

    run = _run(product.Step("refresh", {"status": "current"}, ()))
    assert not compare(run, (16,) * 18 + (30, 49))
    assert compare(replace(run, device="emulated"), (15,) * 20)
    assert compare(run, (15,) * 19)
    assert compare(run, (15,) * 18 + (31, 34))
    assert compare(run, (15,) * 19 + (51,))
    with pytest.raises(ValueError):
        compare(run, (15,) * 19 + (float("nan"),))


def test_journey_rejects_incomplete_contracts():
    with pytest.raises(ValueError):
        product.journey_issues(_run(), _run())
    with pytest.raises(ValueError):
        product.Step("click", {})
    with pytest.raises(ValueError):
        product.Step("click", {"value": 0}, ())
    with pytest.raises(ValueError):
        product.Step("click", {"value": "0"}, effects="save")
    with pytest.raises(ValueError):
        product.TimingBudget(p95_ms=10, min_samples=0)
    with pytest.raises(ValueError):
        product.TimingBudget(p95_ms=-2, min_samples=30)
    with pytest.raises(ValueError):
        replace(_run(), role=" ")
