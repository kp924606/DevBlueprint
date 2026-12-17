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
    for theme in (
        "盤點 AI 輔助能力並評估效益",
        "盤點異常並確認成功標準",
        "盤點 Agent 互動與交付問題根因",
        "盤點 Agent 互動與交付問題根因 (2)",
    ):
        assert f"| {theme} |" in text
        assert "STRUCTURAL" in text.split(f"| {theme} |", 1)[1].split("\n", 1)[0]
    contract = (ROOT / "docs" / "governance" / "AGENT-CONTRACT.md").read_text(encoding="utf-8")
    assert "METHODOLOGY-INVENTORY-2026-12.md" in contract
    assert "名稱集合不變" in text or "name set stays fixed" in text or "Skill **name** set stays fixed" in contract
    assert (ROOT / "docs" / "governance" / "AGENT-HANDOFF.md").is_file()
    assert (ROOT / "docs" / "templates" / "ai-capability-benefit-inventory.md").is_file()
    assert "ai-capability-benefit-inventory.md" in contract
    assert "AGENT-HANDOFF.md" in contract
