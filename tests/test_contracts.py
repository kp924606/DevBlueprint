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
        "不得逐命令或逐檔再次要求確認",
        "必要影響範圍",
        "只能回報部分完成",
        "state.json",
        "implementation-quality",
    ):
        assert marker in canonical
        assert marker in agents
