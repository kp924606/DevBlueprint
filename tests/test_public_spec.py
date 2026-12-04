from pathlib import Path

from tools.audit import REQUIRED_PUBLIC_SPEC, _markdown_broken_links


ROOT = Path(__file__).resolve().parents[1]


def test_public_spec_set_is_complete():
    directory = ROOT / "docs" / "public-spec"
    present = {path.name for path in directory.glob("*.md")}
    assert REQUIRED_PUBLIC_SPEC <= present


def test_document_links_resolve():
    assert _markdown_broken_links(ROOT) == []


def test_ui_design_authority_is_conditional_and_not_dangling():
    index = (ROOT / "docs" / "public-spec" / "00-套件索引.md").read_text(encoding="utf-8")
    ui = (ROOT / "docs" / "public-spec" / "05-前端UI.md").read_text(encoding="utf-8")
    req = (ROOT / "docs" / "public-spec" / "需求規格.md").read_text(encoding="utf-8")
    combined = index + ui + req
    assert ".cursor/design/awesome-design" not in combined
    assert "基底不綁定" in index
    assert "只停止依賴該決策的 UI 實作" in ui


def test_traceability_required_timing_has_one_template():
    template = ROOT / "docs" / "templates" / "追溯矩陣.md"
    index = (ROOT / "docs" / "public-spec" / "00-套件索引.md").read_text(encoding="utf-8")
    assert template.is_file()
    assert "一旦進入實作或驗收" in index
    assert "純模板評估" in template.read_text(encoding="utf-8")
