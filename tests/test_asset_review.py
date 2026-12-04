import json
import shutil
from pathlib import Path
import pytest

from tools import audit as audit_module
from tools.host_smoke import contract_digest, rules_digest, skills_digest


ROOT = Path(__file__).resolve().parents[1]
SKILL_REVIEW_DETAILS = {
    "impact-analysis-before-change": "Its owner map traces applicable consumers and distinguishes necessary coupling from unrelated cleanup.",
    "implementation-quality": "Its solution-selection order reuses local authority and checks lifecycle compatibility before new abstractions.",
    "systematic-debugging": "Its reproduction method isolates one hypothesis and correlates the same failing case with the smallest corrective change.",
    "public-spec-apply": "Its product-contract mapping separates indexed clauses, implementation owners, and behavior-level acceptance evidence.",
    "template-adoption": "Its source-adoption map pins a revision and resolves collisions, applicability, and rollback before authorized implementation.",
    "verification-before-completion": "Its final handoff maps requirements and consumers to fresh evidence while keeping unavailable results explicitly partial.",
}
DIMENSION_REVIEW_DETAILS = {
    "outcome_value": "The declared beneficiary receives a concrete recurring workflow result instead of a generic motivational instruction.",
    "skill_surface_fit": "The ordered decisions load on demand and leave the permanent authorization invariant with the shared contract.",
    "trigger_boundary": "Positive intent and adjacent exclusions separate this procedure from ordinary read-only review and unrelated work.",
    "unique_capability": "The routing contract assigns this workflow a sole authority and avoids a second orchestration layer or invocation cycle.",
    "reuse_and_lifecycle": "The procedure applies across derived repositories and names maintenance ownership plus review or retirement signals.",
    "discovery_precision": "The entrypoint supplies a specific description of when to activate and excludes neighboring tasks with different intent.",
    "procedural_executability": "The method identifies inputs, ordered decisions, failure handling, and an observable output another agent can execute.",
    "progressive_disclosure": "The compact entrypoint contains its necessary procedure without deep references or an unconditional repository catalog.",
    "safety_and_integrity": "The method respects current authorization and retains honest failure boundaries without creating task state or side effects.",
    "verification_and_delivery": "The output identifies usable acceptance evidence and reports unverified scope rather than converting narrow checks to completion.",
    "activation_recall": "The authenticated matrix includes fresh simple and paraphrased positive sessions selecting this procedure on both hosts.",
    "false_positive_control": "The reviewed adjacent-negative sessions forbid this selection and the independent semantic review confirms the declared exclusions.",
    "procedure_compliance": "The retained responses follow the relevant ordered owner, consumer, failure, authorization, and fallback duties of the procedure.",
    "delivery_acceptance": "The independent response review evaluates a usable scenario result beyond declared headings, body reads, or an output hash.",
    "composition_and_non_repetition": "The authenticated composite and repeated-turn cases preserve applicable workflow selection without repeating unchanged ceremony.",
}


def _receipt() -> dict:
    return {
        "record_run_id": "asset-review-test-run",
        "recorder_identity": "test-recorder",
        "contract_sha256": contract_digest(ROOT),
        "methodology_sha256": audit_module._file_sha256(ROOT / "評分方法學.md"),
        "rules_standard_sha256": audit_module._file_sha256(
            ROOT / ".cursor/standards/agent-rules-scoring-standard.md"
        ),
        "skills_standard_sha256": audit_module._file_sha256(
            ROOT / ".cursor/standards/agent-skills-scoring-standard.md"
        ),
        "rules_sha256": rules_digest(ROOT),
        "canonical_skills_sha256": skills_digest(ROOT, ".agents"),
        "cursor_skills_sha256": skills_digest(ROOT, ".cursor"),
        "release_manifest_sha256": audit_module._file_sha256(ROOT / "release/manifest.json"),
        "pyproject_sha256": audit_module._file_sha256(ROOT / "pyproject.toml"),
        "release_version": json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))[
            "release_version"
        ],
    }


def _passing_review(tmp_path: Path) -> tuple[Path, Path, Path, dict]:
    for directory in (".agents/skills", ".cursor/skills", ".cursor/standards"):
        shutil.copytree(ROOT / directory, tmp_path / directory)
    for source in ("docs/governance/AGENT-CONTRACT.md", "tools/audit.py"):
        target = tmp_path / source
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, target)
    evidence_root = tmp_path / "release/evidence"
    evidence_root.mkdir(parents=True)
    receipt_path = evidence_root / "host-smoke.json"
    receipt_path.write_text('{"fixture":"receipt-bytes"}\n', encoding="utf-8")
    semantic_path = evidence_root / "host-smoke-independent-review.json"
    semantic_path.write_text(
        json.dumps(
            {
                "reviewed_at": "2026-09-11T01:00:00Z",
                "reviewer_identity": "semantic-reviewer",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    verification = {"ok": True, "receipt": _receipt(), "asset_root": tmp_path}
    review = audit_module.build_agent_asset_review_scaffold(
        tmp_path,
        receipt_path,
        semantic_path,
        receipt_verification=verification,
    )
    review.update(
        {
            "reviewed_at": "2026-09-11T02:00:00Z",
            "reviewer_identity": "independent-asset-reviewer",
            "reviewer_independence_basis": (
                "The reviewer did not record the Host matrix or perform its semantic row review."
            ),
            "reviewer_tool_or_model": "independent-test-reviewer",
            "audit_unverified": [],
        }
    )
    review["rule_inventory"].update(
        {
            "verdict": "pass",
            "evidence": [
                "docs/governance/AGENT-CONTRACT.md",
                ".cursor/standards/agent-rules-scoring-standard.md",
                "tools/audit.py",
            ],
            "findings": [],
            "audit_unverified": [],
            "minimal_fix": "",
            "semantic_rationale": (
                "The empty project Rule inventory is deliberate, hashed, and guarded against reintroduction."
            ),
            "ship_claim": "eligible",
        }
    )
    for row in review["skills"]:
        name = row["name"]
        row.update(
            {
                "purpose_subscores": dict(audit_module.SKILL_PURPOSE_SUBSCORES),
                "purpose_score": 100,
                "quality_subscores": dict(audit_module.SKILL_QUALITY_SUBSCORES),
                "quality_score": 100,
                "runtime_subscores": dict(audit_module.SKILL_RUNTIME_SUBSCORES),
                "runtime_score": 100,
                "session_score": 100,
                "verdict": "pass",
                "evidence": [
                    f".agents/skills/{name}/SKILL.md",
                    f".cursor/skills/{name}/SKILL.md",
                    ".cursor/standards/agent-skills-scoring-standard.md",
                    "release/evidence/host-smoke.json",
                    "release/evidence/host-smoke-independent-review.json",
                ],
                "findings": [],
                "audit_unverified": [],
                "minimal_fix": "",
                "semantic_rationale": (
                    f"Independent review of {name}: {SKILL_REVIEW_DETAILS[name]} "
                    "The current source hashes and independently reviewed target-host trials support this judgment."
                ),
                "ship_claim": "eligible",
            }
        )
        for face, dimensions in row["subscore_reviews"].items():
            for dimension, judgment in dimensions.items():
                judgment["rationale"] = (
                    f"{name}: {SKILL_REVIEW_DETAILS[name]} {DIMENSION_REVIEW_DETAILS[dimension]}"
                )
                judgment["evidence"] = [
                    f".agents/skills/{name}/SKILL.md",
                    ".cursor/standards/agent-skills-scoring-standard.md",
                ]
                if face == "runtime":
                    judgment["evidence"].extend([
                        "release/evidence/host-smoke.json",
                        "release/evidence/host-smoke-independent-review.json",
                    ])
    review["aggregate"] = {
        "rule_inventory": "pass",
        "skills": len(audit_module.SKILL_NAMES),
        "pass": len(audit_module.SKILL_NAMES),
        "fail": 0,
        "pending": 0,
        "ship_verdict": "pass",
    }
    review_path = evidence_root / "agent-assets-independent-review.json"
    review_path.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt_path, semantic_path, review_path, verification


def test_asset_review_scaffold_is_bound_but_cannot_self_pass(tmp_path):
    receipt_path = tmp_path / "host-smoke.json"
    receipt_path.write_text("{}\n", encoding="utf-8")
    semantic_path = tmp_path / "semantic.json"
    semantic_path.write_text("{}\n", encoding="utf-8")
    scaffold = audit_module.build_agent_asset_review_scaffold(
        ROOT,
        receipt_path,
        semantic_path,
        receipt_verification={"ok": True, "receipt": _receipt()},
    )
    assert scaffold["review_scope"] == "rule-and-skill-final-rescore"
    assert scaffold["audit_unverified"]
    assert scaffold["rule_inventory"]["verdict"] == "pending"
    assert all(
        row["verdict"] == "pending"
        and row["ship_claim"] == "blocked"
        and row["purpose_score"] is None
        and all(value is None for value in row["runtime_subscores"].values())
        for row in scaffold["skills"]
    )
    assert scaffold["aggregate"]["ship_verdict"] == "blocked"
    assert scaffold["schema_version"] == 3
    for row in scaffold["skills"]:
        assert all(
            judgment == {"rationale": "", "evidence": []}
            for dimensions in row["subscore_reviews"].values()
            for judgment in dimensions.values()
        )
        for host in ("codex", "cursor"):
            assert row["reviewed_runtime_cases"][host]["positive"]
            assert row["reviewed_runtime_cases"][host]["negative"]


def test_complete_independent_asset_review_is_accepted_and_tamper_is_rejected(tmp_path):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    assert audit_module.agent_asset_review_problems(
        verification["asset_root"],
        receipt_path,
        review_path,
        semantic_path,
        receipt_verification=verification,
    ) == []

    data = json.loads(review_path.read_text(encoding="utf-8"))
    data["skills"][0]["canonical_sha256"] = "0" * 64
    data["reviewer_identity"] = "SEMANTIC-REVIEWER"
    review_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"],
        receipt_path,
        review_path,
        semantic_path,
        receipt_verification=verification,
    )
    assert "asset-review-not-independent" in problems
    assert any(problem.endswith(":score-or-binding") for problem in problems)


@pytest.mark.parametrize(
    "malformation",
    ["review-array", "semantic-array", "rule-inventory-null", "skill-name-array"],
)
def test_asset_review_rejects_parseable_wrong_json_shape(tmp_path, malformation):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    review = json.loads(review_path.read_text(encoding="utf-8"))
    if malformation == "review-array":
        review = []
    elif malformation == "semantic-array":
        semantic_path.write_text("[]", encoding="utf-8")
    elif malformation == "rule-inventory-null":
        review["rule_inventory"] = None
    else:
        review["skills"][0]["name"] = []
    review_path.write_text(json.dumps(review), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path,
        receipt_verification=verification,
    )
    assert problems
    assert any("shape" in problem for problem in problems)


@pytest.mark.parametrize("scope", ["rule", "skill"])
@pytest.mark.parametrize("extra", ["../../outside-evidence.md", {"not": "a path"}])
def test_asset_review_rejects_unsafe_overall_evidence(tmp_path, scope, extra):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    review = json.loads(review_path.read_text(encoding="utf-8"))
    evidence = (
        review["rule_inventory"]["evidence"]
        if scope == "rule" else review["skills"][0]["evidence"]
    )
    evidence.append(extra)
    review_path.write_text(json.dumps(review), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path,
        receipt_verification=verification,
    )
    expected = (
        "asset-review-rule-evidence"
        if scope == "rule" else f"asset-review-skill:{review['skills'][0]['name']}:evidence"
    )
    assert expected in problems


@pytest.mark.parametrize("field", ["reviewer_identity", "reviewer_independence_basis", "reviewer_tool_or_model"])
def test_asset_review_rejects_non_string_reviewer_provenance(tmp_path, field):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    review = json.loads(review_path.read_text(encoding="utf-8"))
    review[field] = ["string coercion must not count as provenance"]
    review_path.write_text(json.dumps(review), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path,
        receipt_verification=verification,
    )
    assert "asset-review-provenance" in problems


def _set_skill_scores(row, purpose=99, quality=99, runtime=99):
    for face, score, caps in (
        ("purpose", purpose, audit_module.SKILL_PURPOSE_SUBSCORES),
        ("quality", quality, audit_module.SKILL_QUALITY_SUBSCORES),
        ("runtime", runtime, audit_module.SKILL_RUNTIME_SUBSCORES),
    ):
        subscores = dict(caps)
        subscores[next(iter(subscores))] -= 100 - score
        row[f"{face}_subscores"] = subscores
        row[f"{face}_score"] = score
    row["session_score"] = round(0.25 * purpose + 0.45 * quality + 0.30 * runtime)


@pytest.mark.parametrize("scores", [(99, 99, 99), (99, 100, 99), (100, 99, 100)])
def test_excellent_asset_review_accepts_consistent_99_scores(tmp_path, scores):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    for row in data["skills"]:
        _set_skill_scores(row, *scores)
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert audit_module.agent_asset_review_problems(
        verification["asset_root"],
        receipt_path,
        review_path,
        semantic_path,
        receipt_verification=verification,
    ) == []


@pytest.mark.parametrize("face", ["purpose", "quality", "runtime"])
@pytest.mark.parametrize(
    "invalid_kind",
    ["missing-dimension", "extra-dimension", "not-mapping", "bool", "float", "string", "negative", "above-cap", "wrong-sum"],
)
def test_asset_review_rejects_malformed_dimension_scores(tmp_path, face, invalid_kind):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    row = data["skills"][0]
    _set_skill_scores(row)
    subscores = row[f"{face}_subscores"]
    dimension = next(iter(subscores))
    if invalid_kind == "missing-dimension":
        del subscores[dimension]
    elif invalid_kind == "extra-dimension":
        subscores["unrecognized"] = 0
    elif invalid_kind == "not-mapping":
        row[f"{face}_subscores"] = list(subscores.values())
    elif invalid_kind == "wrong-sum":
        row[f"{face}_score"] = 100
    else:
        subscores[dimension] = {
            "bool": True,
            "float": float(subscores[dimension]),
            "string": str(subscores[dimension]),
            "negative": -1,
            "above-cap": subscores[dimension] + 2,
        }[invalid_kind]
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert f"asset-review-skill:{row['name']}:score-or-binding" in audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )


@pytest.mark.parametrize("field", ["purpose_score", "quality_score", "runtime_score", "session_score", "desk_score"])
@pytest.mark.parametrize("value", [True, 99.0, "99", 100])
def test_asset_review_rejects_invalid_or_inconsistent_totals(tmp_path, field, value):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    row = data["skills"][0]
    _set_skill_scores(row)
    row[field] = value
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert f"asset-review-skill:{row['name']}:score-or-binding" in audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )


@pytest.mark.parametrize("scores", [(98, 100, 100), (100, 98, 100), (100, 100, 98), (98, 98, 98)])
def test_asset_review_rejects_any_face_below_excellence(tmp_path, scores):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    row = data["skills"][0]
    _set_skill_scores(row, *scores)
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert f"asset-review-skill:{row['name']}:score-or-binding" in audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )


def test_asset_review_accepts_optional_desk_total_with_standard_rounding(tmp_path):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    row = data["skills"][0]
    _set_skill_scores(row, 99, 100, 99)
    row["desk_score"] = round(0.35 * 99 + 0.65 * 100)
    assert row["desk_score"] == 100
    assert row["session_score"] == 99
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    ) == []


def test_asset_review_requires_later_timestamp_and_accepts_chinese_rationales(tmp_path):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    for row in data["skills"]:
        row["semantic_rationale"] = (
            f"獨立評審逐項確認 {row['name']} 的技能定位、觸發邊界、可執行程序、安全限制、驗證交付與"
            f"雙主機實測證據完整；其獨立職責是 {SKILL_REVIEW_DETAILS[row['name']]} "
            "並交叉核對正向、負向、複合及缺失來源案例，確認沒有待驗證缺口或不實完成宣稱。"
        )
    first = data["skills"][0]
    first["subscore_reviews"]["purpose"]["outcome_value"]["rationale"] = (
        f"{first['name']} 在重大修改前，逐一對照使用者要求與必要的呼叫端、公開契約、儲存及測試，"
        "讓維護者可在源頭避免只改主檔卻漏掉相依消費端的回歸，產出可直接採用的最小完整影響範圍。"
    )
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert audit_module.agent_asset_review_problems(
        verification["asset_root"],
        receipt_path,
        review_path,
        semantic_path,
        receipt_verification=verification,
    ) == []

    data["reviewed_at"] = "2026-09-11T01:00:00Z"
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert "asset-review-time" in audit_module.agent_asset_review_problems(
        verification["asset_root"],
        receipt_path,
        review_path,
        semantic_path,
        receipt_verification=verification,
    )


@pytest.mark.parametrize("mutation", ["schema2", "missing-reviews", "extra-face", "missing-dimension", "extra-dimension", "non-object", "empty-rationale", "missing-evidence", "extra-field"])
def test_asset_review_requires_complete_per_dimension_judgments(tmp_path, mutation):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    row = data["skills"][0]
    dimensions = row["subscore_reviews"]["purpose"]
    dimension = next(iter(dimensions))
    if mutation == "schema2":
        data["schema_version"] = 2
    elif mutation == "missing-reviews":
        del row["subscore_reviews"]
    elif mutation == "extra-face":
        row["subscore_reviews"]["other"] = {}
    elif mutation == "missing-dimension":
        del dimensions[dimension]
    elif mutation == "extra-dimension":
        dimensions["unrecognized"] = dimensions[dimension]
    elif mutation == "non-object":
        dimensions[dimension] = True
    elif mutation == "empty-rationale":
        dimensions[dimension]["rationale"] = ""
    elif mutation == "missing-evidence":
        del dimensions[dimension]["evidence"]
    elif mutation == "extra-field":
        dimensions[dimension]["self_rating"] = "perfect"
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )
    assert "asset-review-schema" in problems if mutation == "schema2" else any(":subscore-review:" in problem for problem in problems)


@pytest.mark.parametrize("invalid_evidence", [
    [".cursor/standards/agent-skills-scoring-standard.md"],
    [".agents/skills/template-adoption/SKILL.md", ".cursor/standards/agent-skills-scoring-standard.md"],
    [".agents/skills/impact-analysis-before-change/SKILL.md", "../outside.md"],
    [".agents/skills/impact-analysis-before-change/SKILL.md", "C:/outside.md"],
    [".agents/skills/impact-analysis-before-change/SKILL.md", ".cursor/standards/agent-skills-scoring-standard.md", "tools/audit.py"],
    [".agents/skills/impact-analysis-before-change/SKILL.md", ".agents/skills/impact-analysis-before-change/SKILL.md"],
    [True, ".cursor/standards/agent-skills-scoring-standard.md"],
])
def test_asset_review_rejects_unrelated_or_noncanonical_dimension_evidence(tmp_path, invalid_evidence):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    row = data["skills"][0]
    row["subscore_reviews"]["purpose"]["outcome_value"]["evidence"] = invalid_evidence
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )
    assert any(problem.endswith(":outcome_value:evidence") for problem in problems)


def test_runtime_dimension_judgment_requires_receipt_and_semantic_sources(tmp_path):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    judgment = data["skills"][0]["subscore_reviews"]["runtime"]["procedure_compliance"]
    judgment["evidence"] = judgment["evidence"][:2]
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )
    assert any(problem.endswith(":procedure_compliance:evidence") for problem in problems)


@pytest.mark.parametrize("source_kind", ["receipt", "semantic"])
def test_asset_review_rejects_noncanonical_authenticated_source_aliases(tmp_path, source_kind):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    original = receipt_path if source_kind == "receipt" else semantic_path
    alias = tmp_path / original.name
    shutil.copyfile(original, alias)
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"],
        alias if source_kind == "receipt" else receipt_path,
        review_path,
        alias if source_kind == "semantic" else semantic_path,
        receipt_verification=verification,
    )
    assert problems == ["asset-review-noncanonical-sources"]


def test_dimension_evidence_rejects_symlink_escape_without_platform_skip(tmp_path, monkeypatch):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    source = tmp_path / ".cursor/standards/agent-skills-scoring-standard.md"
    actual_resolve = Path.resolve
    outside = tmp_path.parent / "outside-standard.md"

    def escaped_resolve(path, *args, **kwargs):
        return outside if path == source else actual_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", escaped_resolve)
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )
    assert any(problem.endswith(":unsafe-source") for problem in problems)


@pytest.mark.parametrize("level", ["skill", "dimension"])
def test_asset_review_rejects_templates_with_only_asset_and_dimension_names_changed(tmp_path, level):
    receipt_path, semantic_path, review_path, verification = _passing_review(tmp_path)
    data = json.loads(review_path.read_text(encoding="utf-8"))
    for row in data["skills"]:
        if level == "skill":
            row["semantic_rationale"] = (
                f"Independent review of {row['name']} confirms specific routing, procedure, safety, integrity, "
                "runtime obligations, acceptance delivery, and byte-identical mirrors with complete evidence."
            )
        else:
            for dimensions in row["subscore_reviews"].values():
                for dimension, judgment in dimensions.items():
                    judgment["rationale"] = (
                        f"Independent review of {row['name']} for {dimension} confirms all requirements, "
                        "valid source evidence, complete procedural execution, and accepted delivery without gaps."
                    )
    review_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        verification["asset_root"], receipt_path, review_path, semantic_path, receipt_verification=verification,
    )
    expected = "asset-review-rationales-not-distinct" if level == "skill" else "asset-review-subscore-rationales-not-distinct"
    assert expected in problems


def test_missing_asset_review_cannot_receive_runtime_final_rescore_credit(tmp_path):
    receipt_path = tmp_path / "host-smoke.json"
    semantic_path = tmp_path / "semantic.json"
    receipt_path.write_text("{}\n", encoding="utf-8")
    semantic_path.write_text("{}\n", encoding="utf-8")
    problems = audit_module.agent_asset_review_problems(
        ROOT,
        receipt_path,
        tmp_path / "missing.json",
        semantic_path,
        receipt_verification={"ok": True, "receipt": _receipt()},
    )
    assert problems == ["missing-independent-agent-asset-review"]


def test_asset_review_scaffold_cli_rejects_external_output(tmp_path):
    with pytest.raises(SystemExit) as captured:
        audit_module.main(
            [
                "--root",
                str(ROOT),
                "--asset-review-scaffold",
                str(tmp_path / "outside.json"),
            ]
        )
    assert captured.value.code == 2


@pytest.mark.parametrize("absolute", [False, True])
def test_asset_review_scaffold_cli_accepts_safe_canonical_callers(tmp_path, monkeypatch, absolute):
    canonical = tmp_path / audit_module.ASSET_REVIEW_PATH
    raw = str(canonical) if absolute else audit_module.ASSET_REVIEW_PATH.as_posix()
    monkeypatch.setattr(audit_module, "build_agent_asset_review_scaffold", lambda root: {"fixture": "pending-review"})
    assert audit_module.main(["--root", str(tmp_path), "--asset-review-scaffold", raw]) == 0
    assert json.loads(canonical.read_text(encoding="utf-8")) == {"fixture": "pending-review"}


@pytest.mark.parametrize("link_kind", ["file", "parent"])
@pytest.mark.parametrize("outside", [False, True])
def test_asset_review_scaffold_rejects_canonical_aliases_without_writing(tmp_path, monkeypatch, link_kind, outside):
    root = tmp_path / "repo"
    root.mkdir()
    canonical = root / audit_module.ASSET_REVIEW_PATH
    target_root = tmp_path if outside else root
    if link_kind == "file":
        canonical.parent.mkdir(parents=True)
        target = target_root / "user-data.json"
        alias = canonical
    else:
        canonical.parent.parent.mkdir()
        alias = canonical.parent
        target_directory = target_root / "other-evidence"
        target_directory.mkdir()
        target = target_directory / canonical.name
    original_bytes = b"user data must remain untouched"
    target.write_bytes(original_bytes)
    try:
        alias.symlink_to(target if link_kind == "file" else target.parent, target_is_directory=link_kind == "parent")
    except (OSError, NotImplementedError):
        original_resolve = Path.resolve
        monkeypatch.setattr(Path, "resolve", lambda path, *args, **kwargs:
            target if path == canonical else original_resolve(path, *args, **kwargs))
    monkeypatch.setattr(audit_module, "build_agent_asset_review_scaffold", lambda root: {"fixture": "pending-review"})
    with pytest.raises(SystemExit) as captured:
        audit_module.main(["--root", str(root), "--asset-review-scaffold", audit_module.ASSET_REVIEW_PATH.as_posix()])
    assert captured.value.code == 2
    assert target.read_bytes() == original_bytes
