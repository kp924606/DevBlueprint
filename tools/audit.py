"""Read-only release audit using the repository's 100-point methodology."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import clean_suite
from tools.host_smoke import (
    BEHAVIOR_CASES_PATH,
    SEMANTIC_REVIEW_PATH,
    SKILL_NAMES,
    _atomic_write_json,
    _canonical_evidence_path,
    _has_substantive_rationale,
    _sha256_bytes,
    configure_host_paths,
    contract_digest,
    load_behavior_cases,
    skills_digest,
    rules_digest,
    verify_receipt,
)
from tools.agent_inventory import CURSOR_TEMPLATE_NAME, inventory_problems
from tools.policy import run_adversarial_cases
from tools.bootstrap import bootstrap
from tools.evidence_sidecar import CANONICAL_EVIDENCE_FILES, materialize_evidence
from tools.release import build_package, sha256_file, verify_lock
from tools.sync_contracts import sync as sync_contracts


REQUIRED_PUBLIC_SPEC = {
    "00-套件索引.md",
    "01-Config.md",
    "02-Log.md",
    "03-資料庫.md",
    "04-建置及佈署.md",
    "05-前端UI.md",
    "06-切換語系.md",
    "07-功能說明.md",
    "08-法律文件.md",
    "09-驗收.md",
    "10-ErrorCode-清單.md",
    "11-專案架構.md",
    "12-資訊安全.md",
    "需求規格.md",
    "REQ-填寫檢查清單.md",
}

REQUIRED_SECURITY_KNOWLEDGE = {"README.md", "PLANNING-CHECKLIST.md", "OFFENSIVE-BOUNDARY.md", "DOMAIN-MAP.md"}

PURPOSE_FIELDS = (
    "purpose_problem=",
    "purpose_beneficiary=",
    "purpose_outcome=",
    "purpose_non_goals=",
    "purpose_owner=",
    "purpose_review_or_retirement_signal=",
    "purpose_disposition=retain",
)

ALLOWED_CURSOR_RULES: set[str] = set()
GOVERNANCE_STATE_NAMES = {"state.json", "ledger.json", "prompt.log"}
ASSET_REVIEW_PATH = Path("release/evidence/agent-assets-independent-review.json")
ASSET_REVIEW_SCHEMA_VERSION = 3
ASSET_REVIEW_BINDINGS = (
    "record_run_id",
    "contract_sha256",
    "methodology_sha256",
    "rules_standard_sha256",
    "skills_standard_sha256",
    "rules_sha256",
    "canonical_skills_sha256",
    "cursor_skills_sha256",
    "release_manifest_sha256",
    "pyproject_sha256",
    "release_version",
)
SKILL_PURPOSE_SUBSCORES = {
    "outcome_value": 20,
    "skill_surface_fit": 20,
    "trigger_boundary": 20,
    "unique_capability": 20,
    "reuse_and_lifecycle": 20,
}
SKILL_QUALITY_SUBSCORES = {
    "discovery_precision": 25,
    "procedural_executability": 25,
    "progressive_disclosure": 20,
    "safety_and_integrity": 15,
    "verification_and_delivery": 15,
}
SKILL_RUNTIME_SUBSCORES = {
    "activation_recall": 25,
    "false_positive_control": 20,
    "procedure_compliance": 25,
    "delivery_acceptance": 20,
    "composition_and_non_repetition": 10,
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _file_sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _release_disposition(
    score: int,
    critical_failures: list[str],
    *,
    clean_core_tests: bool | None = None,
    release_gates: dict[str, bool] | None = None,
) -> tuple[bool, list[str], str]:
    """Classify release eligibility separately from the additive score.

    The additive score is informative; every mandatory release gate must also
    be true.  ``clean_core_tests`` remains as a compatibility shorthand for
    callers and older scorecard tests.
    """
    if release_gates is None:
        release_gates = {"clean-core-tests": bool(clean_core_tests)}
    blockers = sorted(name for name, passed in release_gates.items() if not passed)
    eligible = score >= 99 and not critical_failures and not blockers
    status = "master-baseline" if eligible else "release-candidate" if score >= 85 else "fail"
    return eligible, blockers, status


def _reviewed_runtime_cases(cases: list[dict[str, Any]], name: str) -> dict[str, dict[str, list[str]]]:
    positive = sorted(case["id"] for case in cases if name in case.get("expected_skills", []))
    negative = sorted(case["id"] for case in cases if name in case.get("forbidden_skills", []))
    if not positive or not negative:
        raise ValueError(f"Skill {name} lacks both positive and forbidden runtime cases")
    matrix = {"positive": positive, "negative": negative}
    return {"codex": matrix, "cursor": matrix}


def _asset_host_discovery_status(receipt: dict[str, Any], host: str) -> str:
    probes = [row for row in receipt.get("probes", []) if row.get("host") == host]
    if {
        row.get("location") for row in probes
    } == {"root", "subdir"} and all(
        row.get("status") == "pass"
        and row.get("passed") is True
        and row.get("attempted") is True
        for row in probes
    ):
        return "pass"
    return "unverified"


def _asset_review_skill_rows(root: Path, receipt: dict[str, Any]) -> list[dict[str, Any]]:
    cases = load_behavior_cases(root)
    return [
        {
            "name": name,
            "canonical_sha256": _file_sha256(root / ".agents" / "skills" / name / "SKILL.md"),
            "cursor_mirror_sha256": _file_sha256(root / ".cursor" / "skills" / name / CURSOR_TEMPLATE_NAME),
            "mirror_status": "byte-identical",
            "resource_status": "not-applicable-no-linked-resources",
            "host_discovery_status": {
                "codex": _asset_host_discovery_status(receipt, "codex"),
                "cursor": _asset_host_discovery_status(receipt, "cursor"),
            },
            "reviewed_runtime_cases": _reviewed_runtime_cases(cases, name),
            "purpose_subscores": {key: None for key in SKILL_PURPOSE_SUBSCORES},
            "purpose_score": None,
            "quality_subscores": {key: None for key in SKILL_QUALITY_SUBSCORES},
            "quality_score": None,
            "runtime_subscores": {key: None for key in SKILL_RUNTIME_SUBSCORES},
            "runtime_score": None,
            "session_score": None,
            "subscore_reviews": {
                face: {key: {"rationale": "", "evidence": []} for key in caps}
                for face, caps in (
                    ("purpose", SKILL_PURPOSE_SUBSCORES),
                    ("quality", SKILL_QUALITY_SUBSCORES),
                    ("runtime", SKILL_RUNTIME_SUBSCORES),
                )
            },
            "verdict": "pending",
            "evidence": [],
            "findings": [],
            "audit_unverified": ["independent final asset review required"],
            "minimal_fix": "complete independent review",
            "semantic_rationale": "",
            "ship_claim": "blocked",
        }
        for name in SKILL_NAMES
    ]


def _asset_skill_scores_are_excellent(row: dict[str, Any]) -> bool:
    """Recompute the standard's faces and weighted totals; never require self-rated perfection."""
    scores: dict[str, int] = {}
    for face, caps in (
        ("purpose", SKILL_PURPOSE_SUBSCORES),
        ("quality", SKILL_QUALITY_SUBSCORES),
        ("runtime", SKILL_RUNTIME_SUBSCORES),
    ):
        subscores = row.get(f"{face}_subscores")
        if not isinstance(subscores, dict) or set(subscores) != set(caps):
            return False
        if any(type(subscores[key]) is not int or not 0 <= subscores[key] <= cap for key, cap in caps.items()):
            return False
        score = sum(subscores.values())
        reported_score = row.get(f"{face}_score")
        if type(reported_score) is not int or reported_score != score or score < 99:
            return False
        scores[face] = score
    desk_score = round(0.35 * scores["purpose"] + 0.65 * scores["quality"])
    session_score = round(
        0.25 * scores["purpose"] + 0.45 * scores["quality"] + 0.30 * scores["runtime"]
    )
    if desk_score < 99 or session_score < 99:
        return False
    # The receipt worksheet has no required desk field; verify an optional one.
    if "desk_score" in row and (type(row["desk_score"]) is not int or row["desk_score"] != desk_score):
        return False
    return type(row.get("session_score")) is int and row["session_score"] == session_score


def _normalized_asset_rationale(rationale: str) -> str:
    """Catch copied judgments with only asset/dimension labels changed, not judge their semantics."""
    normalized = rationale.casefold()
    labels = set(SKILL_NAMES)
    for caps in (SKILL_PURPOSE_SUBSCORES, SKILL_QUALITY_SUBSCORES, SKILL_RUNTIME_SUBSCORES):
        labels.update(caps)
    for label in sorted(labels, key=len, reverse=True):
        pattern = r"[\s_-]+".join(re.escape(part) for part in re.split(r"[_-]+", label))
        normalized = re.sub(pattern, " ", normalized)
    return re.sub(r"\W+", " ", normalized).strip()


class _ReviewSources:
    """Bind each distinct file at first use and again before returning one verdict."""

    def __init__(self, root: Path):
        self.root = root
        self.initial: dict[str, tuple | None] = {}

    def _snapshot(self, source: str) -> tuple | None:
        candidate = self.root / source
        try:
            if candidate.relative_to(self.root).as_posix() != source:
                return None
            path = candidate.resolve(strict=True)
            if path != candidate or not path.is_relative_to(self.root) or not path.is_file():
                return None
            with path.open("rb") as stream:
                info = os.fstat(stream.fileno())
                if source in CANONICAL_EVIDENCE_FILES and info.st_nlink != 1:
                    return None
                digest = hashlib.file_digest(stream, "sha256").digest()
            return path, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, digest
        except (OSError, RuntimeError, ValueError):
            return None

    def valid(self, source: str) -> bool:
        if source not in self.initial:
            self.initial[source] = self._snapshot(source)
        return self.initial[source] is not None

    def unchanged(self) -> bool:
        return all(initial == self._snapshot(source) for source, initial in self.initial.items())


def _asset_overall_evidence_valid(sources: _ReviewSources, evidence: Any, required: set[str]) -> bool:
    if (
        not isinstance(evidence, list)
        or any(not isinstance(source, str) or not source.strip() for source in evidence)
        or len(evidence) != len(set(evidence))
        or not required.issubset(set(evidence))
    ):
        return False
    return all(sources.valid(source) for source in evidence)


def _asset_subscore_review_problems(sources: _ReviewSources, name: str, row: dict[str, Any]) -> list[str]:
    label = f"asset-review-skill:{name}:subscore-review"
    faces = {
        "purpose": SKILL_PURPOSE_SUBSCORES,
        "quality": SKILL_QUALITY_SUBSCORES,
        "runtime": SKILL_RUNTIME_SUBSCORES,
    }
    reviews = row.get("subscore_reviews")
    if not isinstance(reviews, dict) or set(reviews) != set(faces):
        return [f"{label}:shape"]
    problems: list[str] = []
    for face, caps in faces.items():
        dimensions = reviews[face]
        if not isinstance(dimensions, dict) or set(dimensions) != set(caps):
            problems.append(f"{label}:{face}:shape")
            continue
        required_evidence = {
            f".agents/skills/{name}/SKILL.md",
            ".cursor/standards/agent-skills-scoring-standard.md",
        }
        if face == "runtime":
            required_evidence.update({
                "release/evidence/host-smoke.json",
                "release/evidence/host-smoke-independent-review.json",
            })
        for dimension, judgment in dimensions.items():
            item_label = f"{label}:{face}:{dimension}"
            if not isinstance(judgment, dict) or set(judgment) != {"rationale", "evidence"}:
                problems.append(f"{item_label}:shape")
                continue
            rationale = judgment["rationale"]
            if (
                not isinstance(rationale, str)
                or name.casefold() not in rationale.casefold()
                or not _has_substantive_rationale(rationale, minimum_length=60)
            ):
                problems.append(f"{item_label}:rationale")
            evidence = judgment["evidence"]
            if (
                not isinstance(evidence, list)
                or any(not isinstance(item, str) for item in evidence)
                or len(evidence) != len(required_evidence)
                or set(evidence) != required_evidence
            ):
                problems.append(f"{item_label}:evidence")
                continue
            if not all(sources.valid(source) for source in evidence):
                problems.append(f"{item_label}:unsafe-source")
    return problems


def build_agent_asset_review_scaffold(
    root: Path,
    receipt_path: Path | None = None,
    semantic_review_path: Path | None = None,
    *,
    receipt_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a receipt-bound worksheet which cannot pass without an independent judgment."""
    root = root.resolve()
    receipt_path = (receipt_path or root / "release/evidence/host-smoke.json").resolve()
    semantic_review_path = (semantic_review_path or root / SEMANTIC_REVIEW_PATH).resolve()
    verification = receipt_verification or verify_receipt(root, receipt_path)
    if not verification.get("ok"):
        raise ValueError(
            "asset review scaffold requires a verified Host receipt and semantic review: "
            + ", ".join(verification.get("problems", ["unknown receipt failure"]))
        )
    if not semantic_review_path.is_file():
        raise ValueError("asset review scaffold requires the verified independent semantic review")
    receipt = verification["receipt"]
    return {
        "schema_version": ASSET_REVIEW_SCHEMA_VERSION,
        "review_scope": "rule-and-skill-final-rescore",
        "receipt_file_sha256": _file_sha256(receipt_path),
        "semantic_review_file_sha256": _file_sha256(semantic_review_path),
        **{key: receipt.get(key) for key in ASSET_REVIEW_BINDINGS},
        "reviewed_at": "",
        "reviewer_identity": "",
        "reviewer_independence_basis": "",
        "reviewer_tool_or_model": "",
        "rule_inventory": {
            "inventory_sha256": rules_digest(root),
            "inventory_count": 0,
            "paths": [],
            "applicability": "not-applicable-empty-inventory",
            "verdict": "pending",
            "evidence": [],
            "findings": [],
            "audit_unverified": ["independent empty-inventory review required"],
            "minimal_fix": "confirm the deliberate empty Rule inventory",
            "semantic_rationale": "",
            "ship_claim": "blocked",
        },
        "skills": _asset_review_skill_rows(root, receipt),
        "audit_unverified": ["independent final asset review required"],
        "aggregate": {
            "rule_inventory": "pending",
            "skills": len(SKILL_NAMES),
            "pass": 0,
            "fail": 0,
            "pending": len(SKILL_NAMES),
            "ship_verdict": "blocked",
        },
    }


def agent_asset_review_problems(
    root: Path,
    receipt_path: Path | None = None,
    review_path: Path | None = None,
    semantic_review_path: Path | None = None,
    *,
    receipt_verification: dict[str, Any] | None = None,
) -> list[str]:
    """Verify the independent final Rule/Skill re-score against current bytes and E4 evidence."""
    root = root.resolve()
    # Preserve the caller's spelling until the canonical-path check has rejected aliases.
    receipt_path = (receipt_path or root / "release/evidence/host-smoke.json").absolute()
    review_path = (review_path or root / ASSET_REVIEW_PATH).absolute()
    semantic_review_path = (semantic_review_path or root / SEMANTIC_REVIEW_PATH).absolute()
    verification = receipt_verification or verify_receipt(root, receipt_path)
    if not verification.get("ok"):
        return ["asset-review-receipt-not-pass"]
    if not review_path.is_file():
        return ["missing-independent-agent-asset-review"]
    if not semantic_review_path.is_file():
        return ["missing-independent-semantic-review-for-assets"]
    if (
        receipt_path.as_posix() != (root / "release/evidence/host-smoke.json").as_posix()
        or semantic_review_path.as_posix() != (root / SEMANTIC_REVIEW_PATH).as_posix()
        or review_path.as_posix() != (root / ASSET_REVIEW_PATH).as_posix()
    ):
        return ["asset-review-noncanonical-sources"]
    sources = _ReviewSources(root)
    if not all(sources.valid(path.as_posix()) for path in (
        BEHAVIOR_CASES_PATH, SEMANTIC_REVIEW_PATH, ASSET_REVIEW_PATH, receipt_path.relative_to(root),
    )):
        return ["asset-review-unsafe-source"]
    try:
        review = json.loads(review_path.read_text(encoding="utf-8"))
        semantic_review = json.loads(semantic_review_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ["invalid-independent-agent-asset-review"]
    if not isinstance(review, dict) or not isinstance(semantic_review, dict):
        return ["invalid-independent-agent-asset-review-shape"]
    receipt = verification["receipt"]
    problems: list[str] = []
    if review.get("schema_version") != ASSET_REVIEW_SCHEMA_VERSION:
        problems.append("asset-review-schema")
    if review.get("review_scope") != "rule-and-skill-final-rescore":
        problems.append("asset-review-scope")
    if review.get("receipt_file_sha256") != _file_sha256(receipt_path):
        problems.append("asset-review-receipt-hash")
    if review.get("semantic_review_file_sha256") != _file_sha256(semantic_review_path):
        problems.append("asset-review-semantic-review-hash")
    for key in ASSET_REVIEW_BINDINGS:
        if review.get(key) != receipt.get(key):
            problems.append(f"asset-review-binding:{key}")

    reviewer_identity_value = review.get("reviewer_identity")
    independence_basis_value = review.get("reviewer_independence_basis")
    reviewer_tool_value = review.get("reviewer_tool_or_model")
    reviewer_identity = reviewer_identity_value.strip() if isinstance(reviewer_identity_value, str) else ""
    independence_basis = independence_basis_value.strip() if isinstance(independence_basis_value, str) else ""
    reviewer_tool = reviewer_tool_value.strip() if isinstance(reviewer_tool_value, str) else ""
    disallowed_identities = {
        str(receipt.get("recorder_identity", "")).strip().casefold(),
        str(semantic_review.get("reviewer_identity", "")).strip().casefold(),
    }
    if not reviewer_identity or len(independence_basis) < 40 or len(reviewer_tool) < 3:
        problems.append("asset-review-provenance")
    if reviewer_identity.casefold() in disallowed_identities:
        problems.append("asset-review-not-independent")
    try:
        reviewed_at = datetime.fromisoformat(str(review.get("reviewed_at", "")).replace("Z", "+00:00"))
        semantic_reviewed_at = datetime.fromisoformat(
            str(semantic_review.get("reviewed_at", "")).replace("Z", "+00:00")
        )
        if (
            reviewed_at.tzinfo is None
            or semantic_reviewed_at.tzinfo is None
            or reviewed_at <= semantic_reviewed_at
        ):
            problems.append("asset-review-time")
    except ValueError:
        problems.append("asset-review-time")
    if review.get("audit_unverified") != []:
        problems.append("asset-review-unverified")

    active_rules = sorted(
        path.relative_to(root).as_posix()
        for path in (root / ".cursor/rules").rglob("*.mdc")
        if path.is_file()
    ) if (root / ".cursor/rules").is_dir() else []
    if (root / ".cursorrules").is_file():
        active_rules.append(".cursorrules")
    rule_review = review.get("rule_inventory", {})
    if not isinstance(rule_review, dict):
        problems.append("asset-review-rule-inventory-shape")
        rule_review = {}
    expected_rule_fields = {
        "inventory_sha256": rules_digest(root),
        "inventory_count": len(active_rules),
        "paths": active_rules,
        "applicability": "not-applicable-empty-inventory",
        "verdict": "pass",
        "findings": [],
        "audit_unverified": [],
        "minimal_fix": "",
        "ship_claim": "eligible",
    }
    if any(rule_review.get(key) != value for key, value in expected_rule_fields.items()):
        problems.append("asset-review-rule-inventory")
    if active_rules:
        problems.append("asset-review-rule-inventory-not-empty")
    rule_evidence = rule_review.get("evidence")
    required_rule_evidence = {
        "docs/governance/AGENT-CONTRACT.md",
        ".cursor/standards/agent-rules-scoring-standard.md",
        "tools/audit.py",
    }
    if not _asset_overall_evidence_valid(sources, rule_evidence, required_rule_evidence):
        problems.append("asset-review-rule-evidence")
    if len(str(rule_review.get("semantic_rationale", "")).strip()) < 40:
        problems.append("asset-review-rule-rationale")

    rows = review.get("skills", [])
    if not isinstance(rows, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("name"), str)
        for row in rows
    ):
        problems.append("asset-review-skills-shape")
        rows = []
    row_map = {row.get("name"): row for row in rows}
    if len(rows) != len(SKILL_NAMES) or len(row_map) != len(rows) or set(row_map) != set(SKILL_NAMES):
        problems.append("asset-review-skills-coverage")
    cases = load_behavior_cases(root)
    for name in SKILL_NAMES:
        row = row_map.get(name)
        if not row:
            continue
        label = f"asset-review-skill:{name}"
        canonical = root / ".agents" / "skills" / name / "SKILL.md"
        mirror = root / ".cursor" / "skills" / name / CURSOR_TEMPLATE_NAME
        if not all(sources.valid(path.relative_to(root).as_posix()) for path in (canonical, mirror)):
            problems.append(f"{label}:unsafe-source")
            continue
        expected = {
            "canonical_sha256": _file_sha256(canonical),
            "cursor_mirror_sha256": _file_sha256(mirror),
            "mirror_status": "byte-identical",
            "resource_status": "not-applicable-no-linked-resources",
            "host_discovery_status": {
                "codex": _asset_host_discovery_status(receipt, "codex"),
                "cursor": _asset_host_discovery_status(receipt, "cursor"),
            },
            "reviewed_runtime_cases": _reviewed_runtime_cases(cases, name),
            "verdict": "pass",
            "findings": [],
            "audit_unverified": [],
            "minimal_fix": "",
            "ship_claim": "eligible",
        }
        if any(row.get(key) != value for key, value in expected.items()) or not _asset_skill_scores_are_excellent(row):
            problems.append(f"{label}:score-or-binding")
        problems.extend(_asset_subscore_review_problems(sources, name, row))
        if canonical.read_bytes() != mirror.read_bytes():
            problems.append(f"{label}:mirror-drift")
        evidence = row.get("evidence")
        required_evidence = {
            f".agents/skills/{name}/SKILL.md",
            f".cursor/skills/{name}/{CURSOR_TEMPLATE_NAME}",
            ".cursor/standards/agent-skills-scoring-standard.md",
            "release/evidence/host-smoke.json",
            "release/evidence/host-smoke-independent-review.json",
        }
        if not _asset_overall_evidence_valid(sources, evidence, required_evidence):
            problems.append(f"{label}:evidence")
        rationale = str(row.get("semantic_rationale", "")).strip()
        if (
            name.casefold() not in rationale.casefold()
            or not _has_substantive_rationale(rationale, minimum_length=60)
        ):
            problems.append(f"{label}:rationale")

    rationales = [
        _normalized_asset_rationale(str(row.get("semantic_rationale", "")))
        for row in rows
        if isinstance(row, dict)
    ]
    if len(rationales) != len(set(rationales)):
        problems.append("asset-review-rationales-not-distinct")
    subscore_rationales = []
    for row in rows:
        faces = row.get("subscore_reviews", {})
        if not isinstance(faces, dict):
            continue
        for dimensions in faces.values():
            if not isinstance(dimensions, dict):
                continue
            for judgment in dimensions.values():
                if isinstance(judgment, dict) and isinstance(judgment.get("rationale"), str):
                    subscore_rationales.append(_normalized_asset_rationale(judgment["rationale"]))
    if len(subscore_rationales) != len(set(subscore_rationales)):
        problems.append("asset-review-subscore-rationales-not-distinct")

    expected_aggregate = {
        "rule_inventory": "pass",
        "skills": len(SKILL_NAMES),
        "pass": len(SKILL_NAMES),
        "fail": 0,
        "pending": 0,
        "ship_verdict": "pass",
    }
    if review.get("aggregate") != expected_aggregate:
        problems.append("asset-review-aggregate")
    path_markers = {
        str(root).lower(),
        str(root).replace("\\", "/").lower(),
        str(root).replace("\\", "\\\\").lower(),
    }
    if any(marker in json.dumps(review, ensure_ascii=False).lower() for marker in path_markers):
        problems.append("asset-review-path-leak")
    if not sources.unchanged():
        problems.append("asset-review-evidence-drift")
    return sorted(set(problems))


def _markdown_broken_links(root: Path) -> list[str]:
    pattern = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    broken: list[str] = []
    for path in sorted((root / "docs").rglob("*.md")):
        for match in pattern.finditer(_read(path)):
            raw = match.group(1).split("#", 1)[0].strip()
            if not raw or re.match(r"^(https?:|mailto:)", raw):
                continue
            target = (path.parent / raw).resolve()
            if not target.exists():
                broken.append(f"{path.relative_to(root).as_posix()} -> {raw}")
    return broken


def _skill_problems(root: Path) -> list[str]:
    problems: list[str] = []
    expected = set(SKILL_NAMES)
    canonical_root = root / ".agents" / "skills"
    mirror_root = root / ".cursor" / "skills"
    canonical_names = {path.parent.name for path in canonical_root.glob("*/SKILL.md")} if canonical_root.is_dir() else set()
    mirror_names = {path.parent.name for path in mirror_root.glob(f"*/{CURSOR_TEMPLATE_NAME}")} if mirror_root.is_dir() else set()
    problems.extend(f"active-cursor-mirror:{path.parent.name}" for path in sorted(mirror_root.rglob("SKILL.md")))
    problems.extend(f"unexpected-codex-skill:{name}" for name in sorted(canonical_names - expected))
    problems.extend(f"unexpected-cursor-skill:{name}" for name in sorted(mirror_names - expected))
    for name in SKILL_NAMES:
        canonical = root / ".agents" / "skills" / name / "SKILL.md"
        mirror = root / ".cursor" / "skills" / name / CURSOR_TEMPLATE_NAME
        if not canonical.is_file():
            problems.append(f"missing-codex-skill:{name}")
            continue
        text = _read(canonical)
        lines = text.splitlines()
        metadata: dict[str, str] = {}
        malformed = not lines or lines[0].strip() != "---"
        closing = -1
        if not malformed:
            try:
                closing = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
            except StopIteration:
                malformed = True
        if closing > 0:
            for line in lines[1:closing]:
                if not line.strip() or ":" not in line:
                    malformed = True
                    continue
                key, value = (part.strip() for part in line.split(":", 1))
                if not key or key in metadata:
                    malformed = True
                    continue
                metadata[key] = value
        if malformed or set(metadata) != {"name", "description"} or metadata.get("name") != name or not metadata.get("description"):
            problems.append(f"invalid-skill-metadata:{name}")
        required_purpose = (
            *PURPOSE_FIELDS,
            "purpose_trigger_boundary=",
            "purpose_why_skill_not_rule_hook_command_agentsmd=",
            "purpose_reuse_case=",
        )
        if not all(field in text for field in required_purpose):
            problems.append(f"incomplete-skill-purpose:{name}")
        if "## Failure" not in text or not any(marker in text for marker in ("## Output", "## Handoff", "## Final evidence")):
            problems.append(f"incomplete-skill-procedure:{name}")
        if not mirror.is_file():
            problems.append(f"missing-cursor-skill:{name}")
        elif mirror.read_bytes() != canonical.read_bytes():
            problems.append(f"skill-drift:{name}")
    return problems


def _cursor_rule_problems(root: Path) -> list[str]:
    """Enforce the empty active Rule inventory and inspect any accidental reintroduction."""
    problems: list[str] = []
    rules_dir = root / ".cursor" / "rules"
    found = {
        path.relative_to(root).as_posix()
        for path in rules_dir.rglob("*.mdc")
        if path.is_file()
    } if rules_dir.is_dir() else set()
    legacy = root / ".cursorrules"
    if legacy.is_file():
        found.add(".cursorrules")
    if found != ALLOWED_CURSOR_RULES:
        for path in sorted(ALLOWED_CURSOR_RULES - found):
            problems.append(f"missing-cursor-rule:{path}")
        for path in sorted(found - ALLOWED_CURSOR_RULES):
            problems.append(f"unexpected-cursor-rule:{path}")
    if not found:
        return problems
    rule_path = root / sorted(found)[0]
    if rule_path.name == ".cursorrules" or not rule_path.is_file():
        return problems
    text = _read(rule_path)
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        problems.append("invalid-rule-frontmatter:missing-opening-delimiter")
        return problems
    try:
        closing = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        problems.append("invalid-rule-frontmatter:missing-closing-delimiter")
        return problems
    metadata: dict[str, str] = {}
    malformed = False
    for line in lines[1:closing]:
        if not line.strip() or ":" not in line:
            malformed = True
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        if not key or key in metadata:
            malformed = True
            continue
        metadata[key] = value
    if malformed or set(metadata) != {"description", "alwaysApply"}:
        problems.append("invalid-rule-frontmatter:shape")
    if not metadata.get("description"):
        problems.append("invalid-rule-frontmatter:description")
    if metadata.get("alwaysApply") != "false":
        problems.append("invalid-rule-frontmatter:always-apply")
    required_purpose = (*PURPOSE_FIELDS, "purpose_activation_boundary=", "purpose_why_rule_not_skill_hook_agentsmd=")
    if not all(field in text for field in required_purpose):
        problems.append("incomplete-rule-purpose")
    for heading in ("## Trigger", "## Contract", "## Stop", "## Proof"):
        if heading not in text:
            problems.append(f"incomplete-rule-procedure:{heading.removeprefix('## ').lower()}")
    return problems


def _forbidden_governance_state(root: Path) -> list[str]:
    """Find only governance bookkeeping surfaces, not legitimate product state files."""
    return sorted({
        problem.split(":", 1)[1] for problem in inventory_problems(root)
        if problem.startswith(("forbidden-governance-surface:", "forbidden-governance-state:"))
    })


def _host_passes(receipt: dict[str, Any], host: str) -> bool:
    if not receipt.get("ok"):
        return False
    probes = receipt.get("receipt", {}).get("probes", [])
    selected = [item for item in probes if item.get("host") == host]
    return {item.get("location") for item in selected} == {"root", "subdir"} and all(
        item.get("passed") for item in selected
    )


def _check_clean_suite(clean: Path, junit_path: Path, result: dict[str, Any]) -> None:
    completed, workers, seconds = clean_suite.run(clean, junit_path)
    result["clean_test_workers"] = workers
    result["clean_test_seconds"] = round(seconds, 3)
    test_count = skipped_count = failure_count = error_count = 0
    if junit_path.is_file():
        try:
            suite = ET.parse(junit_path).getroot()
            cases = list(suite.iter("testcase"))
            test_count = len(cases)
            skipped_count = sum(1 for case in cases if case.find("skipped") is not None)
            failure_count = sum(1 for case in cases if case.find("failure") is not None)
            error_count = sum(1 for case in cases if case.find("error") is not None)
        except (ET.ParseError, OSError):
            test_count = 0
    result.update(
        {
            "clean_test_count": test_count,
            "clean_test_skipped": skipped_count,
            "clean_test_failures": failure_count,
            "clean_test_errors": error_count,
        }
    )
    result["clean_core_tests"] = (
        completed.returncode == 0
        and test_count > 0
        and skipped_count == 0
        and failure_count == 0
        and error_count == 0
    )
    result["clean_test_output_sha256"] = hashlib.sha256(
        (completed.stdout + completed.stderr).encode("utf-8")
    ).hexdigest()


def _check_installation(clean: Path, derived: Path) -> dict[str, Any]:
    bootstrap(clean, derived, project_id="audit-derived", project_name="AuditDerived", display_name="Audit Derived")
    profile_path = derived / ".project-profile.json"
    trace_path = derived / "docs/projects/audit-derived/追溯矩陣.md"
    profile = json.loads(profile_path.read_text(encoding="utf-8")) if profile_path.is_file() else {}
    required_outputs = (
        profile_path,
        derived / "release/base-lock.json",
        derived / "docs/正式契約-00-索引.md",
        trace_path,
    )
    forbidden_outputs = (
        derived / ".git",
        derived / ".agent-output",
        derived / ".governance/ledger",
        derived / ".cursor/hooks.json",
        derived / ".codex/hooks.json",
        derived / "release/lock.json",
    )
    trace_text = trace_path.read_text(encoding="utf-8") if trace_path.is_file() else ""
    installed = (
        all(path.exists() for path in required_outputs)
        and not any(path.exists() for path in forbidden_outputs)
        and profile.get("project_id") == "audit-derived"
        and profile.get("project_name") == "AuditDerived"
        and profile.get("display_name") == "Audit Derived"
        and "Audit Derived" in trace_text
        and "__PROJECT_" not in trace_text
    )
    overwrite_guard = False
    dangerous_guard = False
    try:
        bootstrap(clean, derived, project_id="audit-derived", project_name="AuditDerived", display_name="Audit Derived")
    except FileExistsError:
        overwrite_guard = True
    try:
        bootstrap(
            clean,
            clean / "__unsafe_nested_destination__",
            project_id="audit-derived",
            project_name="AuditDerived",
            display_name="Audit Derived",
        )
    except ValueError:
        dangerous_guard = True
    return {
        "status": "passed" if installed and overwrite_guard and dangerous_guard else "failed",
        "installed": installed,
        "overwrite_guard": overwrite_guard,
        "nested_guard": dangerous_guard,
    }


def _release_runtime_checks(root: Path, lock_ok: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "deterministic_package": False,
        "clean_lock": False,
        "clean_core_tests": False,
        "suite_status": "blocked",
        "local_bootstrap": {"status": "blocked"},
        "bootstrap_success": False,
        "bootstrap_guards": False,
        "diagnostic": "" if lock_ok else "release lock must pass before runtime checks",
    }
    if not lock_ok:
        return result
    try:
        with tempfile.TemporaryDirectory(prefix="devblueprint-release-audit-") as raw_temp:
            temp_root = Path(raw_temp)
            first = build_package(root, temp_root / "first.zip")
            second = build_package(root, temp_root / "second.zip")
            package_sha256 = sha256_file(first)
            result["deterministic_package"] = package_sha256 == sha256_file(second)
            clean = temp_root / "clean"
            with zipfile.ZipFile(first) as archive:
                archive.extractall(clean)
            result["clean_lock"] = verify_lock(clean).get("ok") is True
            if not result["clean_lock"]:
                result["diagnostic"] = "clean release lock verification failed"
                return result

            suite_returned = False
            try:
                materialize_evidence(root, clean)
                result["suite_status"] = "failed"
                _check_clean_suite(clean, temp_root / "clean-tests.xml", result)
                suite_returned = True
                if result["clean_core_tests"]:
                    result["suite_status"] = "passed"
            except (OSError, ValueError, subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
                result["diagnostic"] = f"{type(error).__name__}: {error}"
                # An interrupted copy or test may have changed the directory.
                # Diagnose installation once, from the original package only.
                if sha256_file(first) != package_sha256:
                    raise ValueError("release package changed during runtime checks")
                clean = temp_root / "installation-source"
                with zipfile.ZipFile(first) as archive:
                    archive.extractall(clean)

            result["local_bootstrap"] = {"status": "failed"}
            local = _check_installation(clean, temp_root / "derived")
            result["local_bootstrap"] = local
            # Only the uninterrupted release sequence can supply formal flags.
            if suite_returned:
                result["bootstrap_success"] = local["installed"]
                result["bootstrap_guards"] = local["overwrite_guard"] and local["nested_guard"]
    except (OSError, ValueError, subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
        failure = f"{type(error).__name__}: {error}"
        result["diagnostic"] = "\n".join(filter(None, (result["diagnostic"], failure)))
    return result


def missing_contract_rules(text: str) -> list[str]:
    """Check the normative English body independently of Markdown wrapping."""
    body = " ".join(text.split())
    rules = {
        "purpose": "purpose_problem=",
        "retirement": "purpose_review_or_retirement_signal=",
        "scope": "Derive an observable success checklist",
        "authority": "Do not re-ask confirmation per command or per file",
        "consumers": "B/C are required impact",
        "unrelated": "Unrelated D/E stay suggestions only",
        "freshness": "After the last related edit, run the right checks and read real results",
        "honesty": "unverified item → report partial completion",
        "diff": "review the full diff and classify every changed file",
        "evidence": "A self-written PASS, an empty response, or a successful push proves no behavior",
        "state": "Do not create or update governance ledgers, task `state.json`",
        "implementation": "implementation-quality",
    }
    return [name for name, clause in rules.items() if clause not in body]


def audit(root: Path) -> dict[str, Any]:
    root = root.resolve()
    receipts = _ReviewSources(root)
    # Capture every input, even if one is missing, before any dependent checks.
    receipt_inputs = [receipts.valid(path) for path in CANONICAL_EVIDENCE_FILES]
    critical: list[str] = []
    checks: dict[str, dict[str, Any]] = {}
    source_problems = inventory_problems(root)
    if source_problems:
        critical.append("agent-inventory-unassessed")

    hook_candidates = (
        root / ".cursor/hooks.json",
        root / ".codex/hooks.json",
        root / ".cursor/hooks",
        root / ".codex/hooks",
    )
    active_hooks = [path.relative_to(root).as_posix() for path in hook_candidates if path.exists()]
    active_hooks.extend(
        problem.split(":", 1)[1] for problem in source_problems
        if problem.startswith("forbidden-project-hooks:")
    )
    active_hooks = sorted(set(active_hooks))
    if active_hooks:
        critical.append("active-project-hooks:" + ",".join(active_hooks))

    forbidden_state = _forbidden_governance_state(root)
    forbidden_state.extend(
        problem.split(":", 1)[1] for problem in source_problems
        if problem.startswith(("forbidden-governance-surface:", "forbidden-governance-state:"))
    )
    forbidden_state = sorted(set(forbidden_state))
    if forbidden_state:
        critical.append("governance-side-effect-state")

    contract_path = root / "docs" / "governance" / "AGENT-CONTRACT.md"
    contract = _read(contract_path) if contract_path.is_file() else ""
    missing_rules = missing_contract_rules(contract)
    contract_ok = not missing_rules
    if not contract_ok:
        critical.append("agent-contract-cannot-prevent-known-p0")
    contract_drift = sync_contracts(root, check=True) if contract_path.is_file() else ["missing-canonical-contract"]
    rules_standard = root / ".cursor" / "standards" / "agent-rules-scoring-standard.md"
    skills_standard = root / ".cursor" / "standards" / "agent-skills-scoring-standard.md"
    behavior_cases = root / ".cursor" / "standards" / "agent-behavior-cases.json"
    scoring_path = root / "docs" / "governance" / "SCORING.md"
    scoring_entry = _read(scoring_path) if scoring_path.is_file() else ""
    scoring_single_source = (
        (root / "評分方法學.md").is_file()
        and "整體發行評分唯一來源" in scoring_entry
        and rules_standard.is_file()
        and skills_standard.is_file()
        and behavior_cases.is_file()
        and "project Hooks" in _read(rules_standard)
        and "project Hooks" in _read(skills_standard)
    )
    if not scoring_single_source:
        critical.append("agent-scoring-authority-incomplete")
    trace_template = root / "docs" / "templates" / "追溯矩陣.md"
    trace_ok = trace_template.is_file() and "產品已進入實作或驗收" in _read(trace_template)
    rule_score = (10 if contract_ok else 0) + (4 if not contract_drift else 0) + (
        3 if scoring_single_source and (root / "docs" / "governance" / "AUTHORITY.md").is_file() else 0
    ) + (3 if trace_ok and "diff" not in missing_rules else 0)
    checks["rule_governance"] = {
        "score": rule_score,
        "max": 20,
        "details": {"contract": contract_ok, "missing_rules": missing_rules, "generated_drift": contract_drift, "single_scoring_source": scoring_single_source, "trace": trace_ok, "agent_inventory_problems": source_problems},
    }

    skill_problems = _skill_problems(root)
    skills_present = not any(problem.startswith("missing-") for problem in skill_problems)
    skill_metadata = skills_present and not any("metadata" in problem for problem in skill_problems)
    skill_parity = skills_present and not any("drift" in problem for problem in skill_problems)

    receipt_path = root / "release" / "evidence" / "host-smoke.json"
    try:
        receipt = verify_receipt(root, receipt_path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        receipt = {"ok": False, "problems": [f"invalid-receipt:{error}"]}
    cursor_live = _host_passes(receipt, "cursor")
    codex_live = _host_passes(receipt, "codex")
    asset_review_problems = agent_asset_review_problems(
        root,
        receipt_path=receipt_path,
        receipt_verification=receipt,
    )
    asset_review_ok = not asset_review_problems

    rule_problems = _cursor_rule_problems(root)
    if any(
        problem.startswith(("unexpected-cursor-rule:", "invalid-rule-frontmatter:"))
        for problem in rule_problems
    ):
        critical.append("cursor-rule-inventory-invalid")
    cursor_rule_ok = (
        not rule_problems
        and not contract_drift
        and "不預裝" in _read(root / "docs" / "governance" / "AGENT-CONTRACT.md")
    )
    cursor_score = (5 if cursor_rule_ok else 0) + (3 if skills_present and skill_parity else 0) + (
        4 if not active_hooks and not forbidden_state else 0
    ) + (3 if cursor_live else 0)
    checks["cursor_readiness"] = {
        "score": cursor_score,
        "max": 15,
        "details": {
            "shared_agents_foundation_and_skill_routing": cursor_rule_ok,
            "rule_problems": rule_problems,
            "skills": skill_problems,
            "host_smoke": cursor_live,
        },
    }

    codex_config = root / ".codex" / "config.toml"
    hooks_disabled = False
    if codex_config.is_file():
        data = tomllib.loads(_read(codex_config))
        hooks_disabled = data.get("features", {}).get("hooks") is False
    agents_ok = (root / "AGENTS.md").is_file() and not contract_drift
    host_smoke_doc = root / "docs" / "governance" / "HOST-SMOKE.md"
    official_compat = host_smoke_doc.is_file() and "learn.chatgpt.com/docs/agent-configuration/agents-md" in _read(host_smoke_doc)
    codex_score = (6 if agents_ok else 0) + (4 if skills_present and skill_metadata else 0) + (
        4 if hooks_disabled and not active_hooks and not forbidden_state else 0
    ) + (4 if codex_live else 0) + (2 if official_compat else 0)
    checks["codex_readiness"] = {
        "score": codex_score,
        "max": 20,
        "details": {"agents": agents_ok, "skills": skill_problems, "hooks_disabled": hooks_disabled, "host_smoke": codex_live, "official_compat": official_compat},
    }

    adversarial = run_adversarial_cases()
    adversarial_ok = all(item["pass"] for item in adversarial)
    trigger_boundaries = skill_metadata and all(
        "description: Use" in _read(root / ".agents" / "skills" / name / "SKILL.md")
        for name in SKILL_NAMES
    )
    skills_live = cursor_live and codex_live and asset_review_ok
    skills_score = (5 if skills_present else 0) + (4 if trigger_boundaries and adversarial_ok else 0) + (
        3 if skill_parity else 0
    ) + (3 if skills_live else 0)
    checks["skills"] = {
        "score": skills_score,
        "max": 15,
        "details": {
            "problems": skill_problems,
            "boundaries": trigger_boundaries,
            "adversarial": adversarial_ok,
            "host_discovery": cursor_live and codex_live,
            "independent_asset_review": asset_review_ok,
            "independent_asset_review_problems": asset_review_problems,
            "runtime_and_final_rescore": skills_live,
        },
    }

    public_dir = root / "docs" / "public-spec"
    present = {path.name for path in public_dir.glob("*.md")} if public_dir.is_dir() else set()
    knowledge_dir = public_dir / "12-sec-knowledge"
    knowledge = {path.name for path in knowledge_dir.glob("*.md")} if knowledge_dir.is_dir() else set()
    public_complete = REQUIRED_PUBLIC_SPEC <= present and REQUIRED_SECURITY_KNOWLEDGE <= knowledge
    broken_links = _markdown_broken_links(root) if (root / "docs").is_dir() else ["missing-docs"]
    index_text = _read(public_dir / "00-套件索引.md") if (public_dir / "00-套件索引.md").is_file() else ""
    ui_text = _read(public_dir / "05-前端UI.md") if (public_dir / "05-前端UI.md").is_file() else ""
    req_text = _read(public_dir / "需求規格.md") if (public_dir / "需求規格.md").is_file() else ""
    ssot_ok = not broken_links and "驗收案例單一來源" in index_text and "Only-1" in index_text
    adoption_docs = (
        (root / "docs" / "incoming" / "README.md").is_file()
        and (root / "docs" / "templates" / "l1").is_dir()
        and trace_ok
        and "一旦進入實作或驗收" in index_text
    )
    design_ok = (
        ".cursor/design/awesome-design" not in index_text + ui_text + req_text
        and "基底不綁定" in index_text
        and "只停止依賴該決策的 UI 實作" in ui_text
    )
    template_honesty = "模板" in req_text and "不冒充產品證據" in req_text
    public_score = (7 if public_complete else 0) + (4 if ssot_ok else 0) + (4 if adoption_docs else 0) + (
        3 if design_ok else 0
    ) + (2 if template_honesty else 0)
    checks["public_spec"] = {
        "score": public_score,
        "max": 20,
        "details": {"complete": public_complete, "broken_links": broken_links, "trace_and_l1": adoption_docs, "design_dependency": design_ok, "template_honesty": template_honesty},
    }

    try:
        lock_report = verify_lock(root)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        lock_report = {"ok": False, "error": str(error)}
    release_runtime = _release_runtime_checks(root, lock_report.get("ok") is True)
    package_ok = release_runtime["deterministic_package"] and release_runtime["clean_lock"]
    bootstrap_ok = release_runtime["bootstrap_success"] and release_runtime["bootstrap_guards"]
    adoption_path = root / "docs" / "governance" / "ADOPTION.md"
    adoption_text = _read(adoption_path) if adoption_path.is_file() else ""
    provenance_ok = "bootstrap" in adoption_text.lower() and "rollback" in adoption_text.lower()
    tests_ok = release_runtime["clean_core_tests"]
    release_gates = {
        "release-lock": lock_report.get("ok") is True,
        "deterministic-package": release_runtime["deterministic_package"],
        "clean-lock": release_runtime["clean_lock"],
        "bootstrap-success": release_runtime["bootstrap_success"],
        "bootstrap-guards": release_runtime["bootstrap_guards"],
        "provenance-rollback": provenance_ok,
        "clean-core-tests": tests_ok,
        "host-smoke-receipt": receipt.get("ok") is True,
        "independent-asset-review": asset_review_ok,
    }
    inheritance_score = (3 if lock_report.get("ok") else 0) + (2 if package_ok else 0) + (
        3 if bootstrap_ok else 0
    ) + (1 if provenance_ok else 0) + (1 if tests_ok else 0)
    checks["inheritance_package_validation"] = {
        "score": inheritance_score,
        "max": 10,
        "details": {
            "release_lock": lock_report,
            "runtime_checks": release_runtime,
            "package": package_ok,
            "bootstrap": bootstrap_ok,
            "provenance_rollback": provenance_ok,
            "tests": tests_ok,
            "release_gates": release_gates,
        },
    }

    maximum = sum(item["max"] for item in checks.values())
    raw_score = sum(item["score"] for item in checks.values())
    if maximum != 100:
        critical.append(f"rubric-weight-mismatch:{maximum}")
    stable = receipts.unchanged()
    release_gates["release-evidence-stable"] = stable and all(receipt_inputs)
    if not stable:
        critical.append("release-evidence-drift")
    score = 0 if critical else raw_score
    release_eligible, release_blockers, release_status = _release_disposition(
        score, critical, release_gates=release_gates
    )
    return {
        "score_type": "base-release-artifact",
        "score": score,
        "maximum": maximum,
        "passing": 99,
        "status": release_status,
        "release_eligible": release_eligible,
        "release_blockers": release_blockers,
        "critical_failures": sorted(set(critical)),
        "checks": checks,
        "host_smoke": receipt,
        "agent_asset_review": {
            "ok": asset_review_ok,
            "problems": asset_review_problems,
        },
        "behavioral_score": "insufficient-evidence",
        "note": "Artifact score and host discovery do not guarantee future task behavior.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--asset-review-scaffold",
        metavar="PATH",
        help="write a pending, receipt-bound independent Rule/Skill review worksheet",
    )
    args = parser.parse_args(argv)
    try:
        configure_host_paths()
    except ValueError as error:
        parser.error(str(error))
    root = Path(args.root).resolve()
    profile_path = root / ".project-profile.json"
    if profile_path.is_file():
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            parser.error("cannot read the project profile; audit scope is unverified")
        if not isinstance(profile, dict) or profile.get("mode") != "product":
            parser.error("the project profile must explicitly declare mode=product")
        # A personalized product is not the closed source release. Do not
        # run expensive source-only tests, score valid extensions as defects,
        # or publish source-bound review scaffolds for a different artifact.
        report = {
            "scope": "derived-product", "status": "not-applicable",
            "score": None, "maximum": None, "release_eligible": False,
            "note": "This command audits the unchanged DevBlueprint source release only. "
                    "Run it in the source repository; validate this product using its "
                    "approved owners, extension inventory and product acceptance checks. "
                    "release/base-lock.json is provenance, not a current product lock.",
        }
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else report["note"])
        return 2
    if args.asset_review_scaffold:
        if args.json:
            parser.error("--json cannot be combined with --asset-review-scaffold")
        try:
            output = _canonical_evidence_path(
                root, args.asset_review_scaffold, ASSET_REVIEW_PATH, "--asset-review-scaffold"
            )
        except ValueError as error:
            parser.error(str(error))
        scaffold = build_agent_asset_review_scaffold(root)
        _atomic_write_json(output, scaffold)
        print(f"Independent Rule/Skill review scaffold: PENDING REVIEW -> {output}")
        return 0
    report = audit(root)
    if args.json:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Base release artifact: {report['score']}/{report['maximum']} ({report['status']})")
        print(f"Behavioral score: {report['behavioral_score']}")
        for name, item in report["checks"].items():
            print(f"- {name}: {item['score']}/{item['max']}")
        for failure in report["critical_failures"]:
            print(f"CRITICAL: {failure}")
    return 0 if report["release_eligible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
