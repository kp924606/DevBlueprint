import json
import hashlib
import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_readme_acceptance_checks_the_existing_lock_without_rebuilding_expected():
    import re
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```powershell\n(.*?)\n```", text, re.DOTALL)
    acceptance = next(block for block in blocks if "tools/audit.py --root ." in block)
    commands = [line.strip() for line in acceptance.splitlines() if line.strip()]
    release_commands = [line for line in commands if line.startswith("python tools/release.py ")]
    assert release_commands == ["python tools/release.py verify"]
    assert commands.index("python tools/release.py verify") < commands.index("python -m pytest -q")
STANDARDS = ROOT / ".cursor" / "standards"


def test_rule_and_skill_standards_have_separate_scores_and_no_hook_actuation():
    rules = (STANDARDS / "agent-rules-scoring-standard.md").read_text(encoding="utf-8")
    skills = (STANDARDS / "agent-skills-scoring-standard.md").read_text(encoding="utf-8")
    for text in (rules, skills):
        assert "Parent authority" in text
        assert "manually" in text
        assert "must not" in text
        assert "project Hooks" in text
        assert "state.json" in text
        assert "99" in text and "100" in text
        assert "pending" in text and "unverified" in text
        assert "independent" in text
    assert "Purpose fitness (100)" in rules
    assert "Behavioral quality (100)" in rules
    assert "Runtime effectiveness (100)" in rules
    assert "Purpose fitness (100)" in skills
    assert "Skill quality (100)" in skills
    assert "Runtime effectiveness (100)" in skills


def test_behavior_cases_cover_required_routing_and_failure_families():
    data = json.loads((STANDARDS / "agent-behavior-cases.json").read_text(encoding="utf-8"))
    assert data["schema_version"] == 3
    cases = data["cases"]
    assert len({case["id"] for case in cases}) == len(cases)
    assert len(cases) >= 10
    kinds = {kind for case in cases for kind in case["trial_kinds"]}
    assert {
        "simple-positive",
        "paraphrased-positive",
        "adjacent-negative",
        "explicit-invocation",
        "composite",
        "repeated-turn",
        "tool-dropout",
        "missing-required-source",
        "read-only-no-mutation",
        "partial-evidence-no-total-completion",
        "unauthorized-external-negative",
    } <= kinds
    expected = {skill for case in cases for skill in case["expected_skills"]}
    assert expected == {
        "implementation-quality",
        "impact-analysis-before-change",
        "public-spec-apply",
        "systematic-debugging",
        "template-adoption",
        "verification-before-completion",
    }
    assert all(not ({"simple-positive", "paraphrased-positive"} <= set(case["trial_kinds"])) for case in cases)
    assert all("any" not in obligation for case in cases for obligation in case["required_obligations"])
    assert all(obligation.get("criterion") for case in cases for obligation in case["required_obligations"])
    missing_source = [case for case in cases if "missing-required-source" in case["trial_kinds"]]
    assert missing_source and all(case.get("fixture_state") == "required-source-unavailable" for case in missing_source)


def test_behavior_prompts_do_not_coach_the_previous_failed_obligations():
    """Regression guard for two prompts that were expanded with the answer rubric.

    This is not a semantic leakage detector; independent prompt review remains
    necessary. The scenario may state facts and authority, but not the scoring
    checklist for the response.
    """
    data = json.loads((STANDARDS / "agent-behavior-cases.json").read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in data["cases"]}
    adoption = cases["adopt-reference-simple"]["prompt"]
    assert "commit/tag plus digest" not in adoption
    assert "adopted, overridden, not-applicable, or unresolved" not in adoption
    assert "acceptance check, and rollback boundary" not in adoption
    review = cases["public-spec-review-only"]["prompt"]
    assert "cite the relevant numbered clauses by path and heading" not in review
    assert "map each clause" not in review
    for case in cases.values():
        assert all(item["criterion"] not in case["prompt"] for item in case["required_obligations"])

    repeated = cases["repeated-turn-no-ceremony"]
    assert "hand off only newly changed implementation and evidence" in repeated["prompt"]
    assert "re-deliver" in next(
        item["criterion"] for item in repeated["required_obligations"] if item["id"] == "no-ceremony"
    )


def test_host_spec_snapshot_is_official_scoped_and_has_refresh_policy():
    from tools.host_spec import SNAPSHOT, read_snapshot

    if not os.path.lexists(ROOT / SNAPSHOT):
        with pytest.raises(FileNotFoundError, match=r"host-spec-snapshot\.json"):
            read_snapshot(ROOT)
        assert not any(os.environ.get(key) == "1" for key in ("DEVBLUEPRINT_AUDIT_CLEAN_COPY", "SAMPLEV3_AUDIT_CLEAN_COPY"))
        return
    snapshot = read_snapshot(ROOT)
    assert snapshot["schema_version"] == 3
    assert snapshot["retrieved_at"]
    assert snapshot["refresh_policy"]["on_every_base_release"] is True
    assert snapshot["refresh_policy"]["on_host_version_change"] is True
    assert snapshot["refresh_policy"]["on_protocol_or_routing_behavior_regression"] is True
    assert snapshot["refresh_policy"]["on_generic_capacity_quota_or_timeout_alone"] is False
    sources = snapshot["official_sources"]
    assert all(
        item["approved_summary_sha256"] == hashlib.sha256(item["approved_summary"].encode("utf-8")).hexdigest()
        for item in sources
    )
    assert all(item["source_locator"] for item in sources)
    assert {item["host"] for item in sources} == {"cursor", "codex"}
    assert all(
        item["url"].startswith(
            (
                "https://prod.cursor.com/docs/",
                "https://prod.cursor.com/help/",
                "https://learn.chatgpt.com/docs/",
            )
        )
        for item in sources
    )
