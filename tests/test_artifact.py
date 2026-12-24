import json
import os
from pathlib import Path

import pytest

from tools.audit import _cursor_rule_problems, _release_disposition, audit
from tools.evidence_sidecar import CANONICAL_EVIDENCE_FILES


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("scaffold", [False, True])
def test_product_profile_is_not_scored_or_gated_as_the_source_release(tmp_path, monkeypatch, capsys, scaffold):
    import tools.audit as audit_module
    (tmp_path / ".project-profile.json").write_text('{"mode":"product"}', encoding="utf-8")
    def unexpected_source_operation(*args, **kwargs):
        raise AssertionError("must not audit or write source evidence in a personalized product")
    monkeypatch.setattr(audit_module, "audit", unexpected_source_operation)
    monkeypatch.setattr(audit_module, "build_agent_asset_review_scaffold", unexpected_source_operation)
    args = ["--root", str(tmp_path), "--json"]
    if scaffold:
        args.extend(["--asset-review-scaffold", "release/evidence/agent-assets-independent-review.json"])
    assert audit_module.main(args) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["scope"] == "derived-product" and report["status"] == "not-applicable"
    assert report["score"] is None and report["release_eligible"] is False
    assert list(tmp_path.iterdir()) == [tmp_path / ".project-profile.json"]


def test_product_state_does_not_become_a_governance_work_gate(tmp_path):
    from tools.audit import _forbidden_governance_state
    from tools.host_smoke import safety_inventory

    config = tmp_path / ".codex/config.toml"
    config.parent.mkdir()
    config.write_text("[features]\nhooks=false\n", encoding="utf-8")
    for name in ("state.json", "ledger.json"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    assert _forbidden_governance_state(tmp_path) == []
    assert safety_inventory(tmp_path)["forbidden_governance_state"] == []
    (tmp_path / "task-state.json").write_text("{}", encoding="utf-8")
    assert _forbidden_governance_state(tmp_path) == ["task-state.json"]
    assert safety_inventory(tmp_path)["forbidden_governance_state"] == ["task-state.json"]


def test_no_project_hooks_are_active():
    assert not (ROOT / ".cursor" / "hooks.json").exists()
    assert not (ROOT / ".codex" / "hooks.json").exists()
    assert not (ROOT / ".cursor" / "hooks").exists()
    assert not (ROOT / ".codex" / "hooks").exists()


def test_core_test_failure_blocks_master_status_even_when_score_is_99():
    eligible, blockers, status = _release_disposition(99, [], clean_core_tests=False)
    assert eligible is False
    assert blockers == ["clean-core-tests"]
    assert status == "release-candidate"


def test_any_mandatory_release_gate_blocks_master_status():
    gates = {
        "release-lock": True,
        "deterministic-package": True,
        "clean-lock": True,
        "bootstrap-success": True,
        "bootstrap-guards": True,
        "provenance-rollback": False,
        "clean-core-tests": True,
    }
    eligible, blockers, status = _release_disposition(100, [], release_gates=gates)
    assert eligible is False
    assert blockers == ["provenance-rollback"]
    assert status == "release-candidate"


def _assert_incomplete_evidence_rejected(report):
    runtime = report["checks"]["inheritance_package_validation"]["details"]["runtime_checks"]
    assert runtime["deterministic_package"] and runtime["clean_lock"], runtime
    assert runtime["local_bootstrap"]["status"] == "passed", runtime
    assert runtime["suite_status"] == "blocked"
    assert not runtime["bootstrap_success"] and not runtime["bootstrap_guards"]
    assert not runtime["clean_core_tests"]
    assert report["release_eligible"] is False
    assert report["status"] != "master-baseline"
    assert {"clean-core-tests", "release-evidence-stable"} <= set(report["release_blockers"])
    return runtime["diagnostic"]


@pytest.mark.parametrize("invalid", ["malformed", "directory", "unreadable"])
def test_partial_invalid_evidence_cannot_qualify_public_zip(clean_release, invalid, monkeypatch):
    receipt = clean_release / "release/evidence/host-smoke.json"
    if invalid == "directory":
        receipt.mkdir()
    elif invalid == "unreadable":
        receipt.touch()
        original_open = Path.open

        def deny_receipt(path, *args, **kwargs):
            if path == receipt:
                raise PermissionError("cannot read host-smoke.json")
            return original_open(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", deny_receipt)
    else:
        receipt.write_bytes(b"not JSON")
    report = audit(clean_release)
    diagnostic = _assert_incomplete_evidence_rejected(report)
    assert report["host_smoke"]["ok"] is False
    assert "host-smoke-receipt" in report["release_blockers"]
    if invalid == "directory":
        assert f"evidence path is not a regular file: {receipt}" in diagnostic
    elif invalid == "unreadable":
        assert diagnostic == "PermissionError: cannot read host-smoke.json"
    else:
        assert "invalid-receipt-json" in report["host_smoke"]["problems"]
        assert "missing evidence file" in diagnostic and "host-spec-snapshot.json" in diagnostic


def test_artifact_readiness_is_at_least_99():
    missing = [name for name in CANONICAL_EVIDENCE_FILES if not os.path.lexists(ROOT / name)]
    if os.environ.get("DEVBLUEPRINT_AUDIT_CLEAN_COPY") == "1" or os.environ.get("SAMPLEV3_AUDIT_CLEAN_COPY") == "1":
        # The release audit invokes the entire clean-copy test suite.  Avoid
        # recursively launching another audit from inside that suite while
        # still checking the lock and project safety invariants here.
        from tools.release import verify_lock

        assert not missing, f"formal audit copy lacks evidence: {missing}"
        assert verify_lock(ROOT)["ok"]
        assert not (ROOT / ".cursor" / "hooks.json").exists()
        assert not (ROOT / ".codex" / "hooks.json").exists()
        return
    report = audit(ROOT)
    runtime = report["checks"]["inheritance_package_validation"]["details"]["runtime_checks"]
    assert report["critical_failures"] == []
    assert sum(item["max"] for item in report["checks"].values()) == 100
    assert report["score"] <= report["maximum"]
    assert report["behavioral_score"] == "insufficient-evidence"
    if missing:
        diagnostic = _assert_incomplete_evidence_rejected(report)
        assert diagnostic == f"FileNotFoundError: missing evidence file: {ROOT / missing[0]}"
        if len(missing) == len(CANONICAL_EVIDENCE_FILES):
            assert "missing-receipt" in report["host_smoke"]["problems"]
            assert {"host-smoke-receipt", "independent-asset-review"} <= set(report["release_blockers"])
        return
    assert runtime["bootstrap_success"], runtime
    assert runtime["bootstrap_guards"], runtime
    assert runtime["clean_core_tests"] and runtime["suite_status"] == "passed", runtime
    assert runtime["clean_test_count"] > 0 and runtime["clean_test_skipped"] == 0
    assert report["score"] >= 99, report
    assert report["status"] == "master-baseline"
    assert report["release_eligible"] is True and report["release_blockers"] == []


@pytest.mark.parametrize("score", [99, 100])
def test_artifact_excellence_accepts_99_without_relaxing_release_gates(score):
    eligible, blockers, status = _release_disposition(score, [], clean_core_tests=True)
    assert eligible and not blockers and status == "master-baseline"
    eligible, blockers, status = _release_disposition(score, [], clean_core_tests=False)
    assert not eligible and blockers == ["clean-core-tests"] and status == "release-candidate"


@pytest.mark.parametrize(
    "hook_path",
    [".cursor/hooks.json", ".codex/hooks.json", ".cursor/hooks/active.json", ".codex/hooks/active.json",
     "docs/nested/.cursor/hooks.json", "src/.codex/hooks/active.json"],
)
def test_active_project_hook_is_a_zero_score(tmp_path, hook_path):
    hook_file = tmp_path / hook_path
    hook_file.parent.mkdir(parents=True, exist_ok=True)
    hook_file.write_text("{}", encoding="utf-8")
    (tmp_path / ".codex").mkdir(exist_ok=True)
    (tmp_path / ".codex" / "config.toml").write_text(
        "[features]\nhooks = false\n", encoding="utf-8"
    )
    report = audit(tmp_path)
    assert report["score"] == 0
    assert any(item.startswith("active-project-hooks") for item in report["critical_failures"])


def test_profile_template_and_schema_have_the_same_required_fields():
    template = json.loads((ROOT / "templates" / "project-profile.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "config" / "project-profile.schema.json").read_text(encoding="utf-8"))
    assert set(template) == set(schema["required"])


def test_rule_audit_rejects_renamed_foundation_and_malformed_frontmatter(tmp_path):
    rules = tmp_path / ".cursor" / "rules"
    rules.mkdir(parents=True)
    malformed = "---\ndescription: duplicate routing\nalwaysApply: False\n---\n\n# Duplicate\n"
    (rules / "renamed-foundation.mdc").write_text(malformed, encoding="utf-8")
    problems = _cursor_rule_problems(tmp_path)
    assert "unexpected-cursor-rule:.cursor/rules/renamed-foundation.mdc" in problems
    assert "invalid-rule-frontmatter:always-apply" in problems


@pytest.mark.parametrize("state_path", [".cursor/state.json", ".governance/prompt.log"])
def test_governance_side_effect_state_is_a_zero_score(tmp_path, state_path):
    path = tmp_path / state_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}", encoding="utf-8")
    (tmp_path / ".codex").mkdir(exist_ok=True)
    (tmp_path / ".codex" / "config.toml").write_text("[features]\nhooks = false\n", encoding="utf-8")
    report = audit(tmp_path)
    assert report["score"] == 0
    assert "governance-side-effect-state" in report["critical_failures"]
