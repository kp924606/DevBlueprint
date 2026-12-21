import ast
import re
from pathlib import Path

from tools.sync_contracts import sync


ROOT = Path(__file__).resolve().parents[1]


def test_host_contracts_are_generated_from_one_source():
    assert sync(ROOT, check=True) == []
    canonical = (ROOT / "docs" / "governance" / "AGENT-CONTRACT.md").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert not (ROOT / ".cursor" / "rules" / "00-foundation.mdc").exists()
    for marker in (
        "purpose_problem=",
        "purpose_review_or_retirement_signal=",
        "Do not re-ask confirmation per command or per file",
        "required impact",
        "partial completion",
        "state.json",
        "implementation-quality",
        "L0 = clear",
        "Status Card",
        "process-green",
        "real browser observation",
        "Before claiming AI-assist value",
        "AGENT-HANDOFF",
        "write observable Success and the denominator first",
        "Language policy",
        "部分完成",
    ):
        assert marker in canonical, marker
        assert marker in agents, marker


def test_methodology_inventory_maps_four_codex_themes():
    path = ROOT / "docs" / "governance" / "METHODOLOGY-INVENTORY-2026-12.md"
    text = path.read_text(encoding="utf-8")
    sources = {
        "盤點 AI 輔助能力並評估效益": ("D3", 20),
        "盤點異常並確認成功標準": ("D2", 29),
        "盤點 Agent 互動與交付問題根因": ("D1", 39),
        "盤點 Agent 互動與交付問題根因 (2)": ("D4", 5),
    }
    for theme, (origin, count) in sources.items():
        assert f"| {theme} |" in text
        scope = text.split(f"| {theme} |", 1)[1].split("\n", 1)[0]
        source, methods, limits, _ = (column.strip() for column in scope.split("|"))
        assert source == f"{origin}, {count}"
        references = re.findall(r"R\d+", methods)
        assert references and limits
        assert all(f"| {code} |" in text for code in references)
    contract = (ROOT / "docs" / "governance" / "AGENT-CONTRACT.md").read_text(encoding="utf-8")
    assert "METHODOLOGY-INVENTORY-2026-12.md" in contract
    assert "名稱集合不變" in text or "name set stays fixed" in text or "Skill **name** set stays fixed" in contract
    assert (ROOT / "docs" / "governance" / "AGENT-HANDOFF.md").is_file()
    assert (ROOT / "docs" / "templates" / "ai-capability-benefit-inventory.md").is_file()
    assert "ai-capability-benefit-inventory.md" in contract
    assert "AGENT-HANDOFF.md" in contract


def test_every_method_has_a_real_regression_target_and_a_live_check():
    guide = ROOT / "docs/governance/METHODOLOGY-INVENTORY-2026-12.md"
    rows = [line.split("|")[1:-1] for line in guide.read_text(encoding="utf-8").splitlines()
            if line.startswith("| R") and line[3:5].isdigit()]
    ids = [row[0].strip() for row in rows]
    assert len(ids) == len(set(ids))
    assert {f"R{i:02}" for i in range(1, 72)} <= set(ids)
    tests = set()
    for file in (ROOT / "tests").glob("test_*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8-sig"))
        tests.update(f"{file.stem}::{node.name}" for node in tree.body
                     if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))
    for code, failure, expected, regression, live in rows:
        assert regression.strip().strip("`") in tests, code
        assert all(field.strip() for field in (failure, expected, live)), code


def test_skills_and_generated_contract_route_to_portable_methods():
    for host in (".agents", ".cursor"):
        for skill, guide in (("implementation-quality", "PRODUCT-ACCEPTANCE"),
                             ("verification-before-completion", "WORKSPACE")):
            entry = ROOT / host / "skills" / skill / ("SKILL.md.in" if host == ".cursor" else "SKILL.md")
            link = f"docs/governance/{guide}.md"
            assert (ROOT / link).is_file()
            assert link in entry.read_text(encoding="utf-8")
            assert link in (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def test_audit_checks_the_published_contract_and_rejects_missing_safeguards():
    from tools.audit import missing_contract_rules

    body = (ROOT / "docs/governance/AGENT-CONTRACT.md").read_text(encoding="utf-8")
    assert missing_contract_rules(body) == []
    assert missing_contract_rules(body.replace("required impact", "optional scope")) == ["consumers"]
    assert missing_contract_rules(body.replace("Do not re-ask", "Always ask")) == ["authority"]
    assert missing_contract_rules(body.replace("partial completion", "full completion")) == ["honesty"]
    assert missing_contract_rules(body.replace("review the full diff", "review one file")) == ["diff"]
