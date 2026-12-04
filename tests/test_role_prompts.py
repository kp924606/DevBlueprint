from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLES = ROOT / "docs/templates/roles"


def test_role_prompt_files_exist():
    for name in ("README.md", "SA.md", "SD.md", "PG.md", "QA.md"):
        assert (ROLES / name).is_file(), name
    assert (ROLES / "examples/minimal-handoff.md").is_file()


def test_each_role_has_io_authority_and_paste_prompt():
    for name in ("SA.md", "SD.md", "PG.md", "QA.md"):
        text = (ROLES / name).read_text(encoding="utf-8")
        assert "輸入" in text and "輸出" in text and "授權" in text
        assert "```text" in text
        assert "Unresolved" in text or "unresolved" in text or "待裁決" in text
        assert "only" in text.lower() and "dependent" in text.lower()
    for name in ("PG.md", "QA.md"):
        text = (ROLES / name).read_text(encoding="utf-8")
        assert "required authority is still missing" in text
        assert "do not reconfirm" in text.lower() or "without reconfirmation" in text.lower()


def test_minimal_handoff_documents_negative_dependent_pause():
    text = (ROLES / "examples/minimal-handoff.md").read_text(encoding="utf-8")
    assert "Codex" in text and "Cursor Auto" in text
    assert "Negative evidence" in text
    assert "Paused dependents" in text
    assert "Not paused" in text
