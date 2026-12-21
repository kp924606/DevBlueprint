from dataclasses import replace
import json

import pytest

from tools.host_capabilities import Observation, Scope, assess, load_policy


SCOPE = Scope("new-host", "5.3", "local", "tree-7", "attempt-1")
BASE = ("discovery", "selected_body", "read_before_text", "single_response",
        "terminal_match", "allowed_tools", "workspace_unchanged")
ROWS = tuple(Observation(SCOPE, key, True) for key in BASE)


def test_new_brand_requires_one_complete_observation_from_trusted_reader():
    snapshots = iter([iter(ROWS), iter(())])
    result = assess(SCOPE, observe=lambda: next(snapshots))
    assert result == {"ready": True, "required": list(BASE), "passed": list(BASE), "problems": []}
    empty = assess(SCOPE, observe=lambda: next(snapshots))
    assert not empty["ready"] and len(empty["problems"]) == len(BASE)


@pytest.mark.parametrize("field", ["host", "version", "model", "candidate", "run"])
def test_even_one_stale_observation_blocks_readiness(field):
    stale = replace(SCOPE, **{field: "different"})
    result = assess(SCOPE, observe=lambda: (*ROWS[:-1], replace(ROWS[-1], scope=stale)))
    assert not result["ready"] and "scope_mismatch:workspace_unchanged" in result["problems"]
    with pytest.raises(ValueError):
        replace(SCOPE, **{field: " "})


@pytest.mark.parametrize("field", ["host", "version", "model"])
def test_missing_host_identity_cannot_be_pinned_as_a_literal_name(field):
    for marker in ("unavailable", "UNKNOWN"):
        with pytest.raises(ValueError):
            replace(SCOPE, **{field: marker})


@pytest.mark.parametrize("row", [
    replace(ROWS[2], passed=None), replace(ROWS[2], passed=False),
    replace(ROWS[2], passed="true"), replace(ROWS[2], passed=1),
    {"scope": SCOPE, "capability": BASE[2], "passed": True},
])
def test_only_an_observed_boolean_success_can_satisfy_ordering(row):
    observed = (*ROWS[:2], row, *ROWS[3:])
    result = assess(SCOPE, observe=lambda: observed)
    assert not result["ready"] and "read_before_text" not in result["passed"]


@pytest.mark.parametrize("extra", [
    ROWS[2], replace(ROWS[2], passed=False), replace(ROWS[2], capability="unknown"),
    replace(ROWS[2], scope=replace(SCOPE, run="old")), {"ready": True},
])
def test_extra_evidence_cannot_override_a_rejection(extra):
    for snapshot in [(extra, *ROWS), (*ROWS, extra)]:
        assert not assess(SCOPE, observe=lambda: snapshot)["ready"]


def test_additive_requirements_are_scoped_and_frozen(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text(json.dumps({
        "schema_version": 1, "required": [*BASE, "sandbox"],
        "additional_by_host": {SCOPE.host: ["local_read"]},
    }), encoding="utf-8")
    policy = load_policy(path)
    with pytest.raises(TypeError):
        policy.additional_by_host[SCOPE.host] = ()
    rows = (*ROWS, Observation(SCOPE, "sandbox", True))
    result = assess(SCOPE, observe=lambda: rows, policy=policy)
    assert not result["ready"] and result["problems"] == ["missing:local_read"]
    all_rows = (*rows, Observation(SCOPE, "local_read", True))
    assert assess(SCOPE, observe=lambda: all_rows, policy=policy)["ready"]
    peer = replace(SCOPE, host="remote")
    assert assess(peer, observe=lambda: (replace(r, scope=peer) for r in rows), policy=policy)["ready"]


@pytest.mark.parametrize("patch", [
    {"schema_version": True}, {"required": BASE[1:]}, {"required": [*BASE, BASE[0]]},
    {"required": {}}, {"additional_by_host": {" ": ["read"]}},
    {"additional_by_host": {"x": "read"}}, {"additional_by_host": {"x": [""]}},
    {"additional_by_host": {"x": [BASE[0]]}}, {"skip": True},
])
def test_unsupported_or_weaker_policy_is_rejected(tmp_path, patch):
    path = tmp_path / "policy.json"
    payload = {"schema_version": 1, "required": BASE, "additional_by_host": {}, **patch}
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_policy(path)


def test_duplicate_json_key_cannot_silently_drop_a_requirement(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text('{"schema_version":1,"required":' + json.dumps(BASE) +
                    ',"additional_by_host":{"x":["a"],"x":["b"]}}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_policy(path)
