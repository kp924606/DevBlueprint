import json
import re
from pathlib import Path

from tools.bootstrap import bootstrap
from tools.host_smoke import SKILL_NAMES
from tools.release import verify_lock, write_lock

ROOT = Path(__file__).resolve().parents[1]
NAMES = set(SKILL_NAMES)
PURPOSE_FIELDS = {
    "purpose_problem=",
    "purpose_beneficiary=",
    "purpose_outcome=",
    "purpose_trigger_boundary=",
    "purpose_non_goals=",
    "purpose_why_skill_not_rule_hook_command_agentsmd=",
    "purpose_reuse_case=",
    "purpose_owner=",
    "purpose_review_or_retirement_signal=",
    "purpose_disposition=retain",
}


def test_cursor_and_codex_skill_mirrors_match():
    for name in NAMES:
        codex = ROOT / ".agents" / "skills" / name / "SKILL.md"
        cursor = ROOT / ".cursor" / "skills" / name / "SKILL.md.in"
        assert not cursor.with_name("SKILL.md").exists()
        assert codex.is_file(), name
        assert cursor.is_file(), name
        assert codex.read_bytes() == cursor.read_bytes(), name


def test_skills_have_scoring_contract_and_executable_failure_paths():
    for name in NAMES:
        text = (ROOT / ".agents" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        assert text.startswith("---\n"), name
        assert f"name: {name}" in text, name
        assert "description: Use" in text, name
        assert all(field in text for field in PURPOSE_FIELDS), name
        assert "## Failure" in text, name
        assert any(marker in text for marker in ("## Output", "## Handoff", "## Final evidence")), name
        assert "state.json" not in text or name == "verification-before-completion"


def test_skill_inventory_is_small_and_has_no_aliases():
    discovered = {path.parent.name for path in (ROOT / ".agents" / "skills").glob("*/SKILL.md")}
    assert discovered == NAMES
    assert len(discovered) == 6
    assert not any("alias" in path.read_text(encoding="utf-8").lower() for path in (ROOT / ".agents" / "skills").glob("*/SKILL.md"))


def test_debug_and_public_spec_skills_preserve_diagnostic_and_review_boundaries():
    debugging = (ROOT / ".agents/skills/systematic-debugging/SKILL.md").read_text(encoding="utf-8")
    public_spec = (ROOT / ".agents/skills/public-spec-apply/SKILL.md").read_text(encoding="utf-8")
    assert "direct owner and likely consumers even when the request" in debugging
    assert "hypothesis and its concrete disproof check" in debugging
    assert "read-only procedure trial" in debugging
    assert "direct owner boundary, and likely consumer" in debugging
    assert "single variable it changes" in debugging
    assert "unchanged reproduction baseline" in debugging
    assert "One hypothesis is one falsifiable causal claim" in debugging
    assert "comparison of log locations without a named changed variable" in debugging
    assert "Do not join causal\nalternatives with `or`" in debugging
    assert "`Confirmed cause: none`" in debugging
    assert "authorized review-only request, proceed without another confirmation" in public_spec
    assert "pause only conclusions or work" in public_spec
    assert "source-independent owner discovery" in public_spec
    assert "never\ndefer the entire owner check" in public_spec
    assert "A future evidence plan alone is not completed discovery" in public_spec
    assert "do not substitute\na checklist of fields" in public_spec
    assert "only dependent work pauses" in public_spec
    assert "independent authorized\nreview continues now without reconfirmation" in public_spec
    assert "`Dependent pause:`" in public_spec
    assert "`Independent continuation:`" in public_spec
    assert "generic `unresolved` label is not\nenough" in public_spec


def test_adoption_release_commands_have_an_explicit_source_working_directory():
    guide = (ROOT / "docs/governance/ADOPTION.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```powershell\n(.*?)\n```", guide, re.DOTALL)
    release_blocks = [block for block in blocks if "tools/audit.py" in block]
    assert release_blocks, "The documented source-release check must be executable."
    for block in release_blocks:
        commands = [line.strip() for line in block.splitlines() if line.strip()]
        assert commands[0] == r"Set-Location <repository-root>"
        assert commands.index("python -m pytest -q") < commands.index("python tools/audit.py --root .")
        assert not any("MyProduct" in command or "--destination" in command for command in commands)


def test_bootstrap_preserves_source_provenance_not_destination_release_acceptance(tmp_path):
    source = tmp_path / "source"
    source_files = {
        "pyproject.toml": '[project]\nname = "source-base"\nversion = "1.0.0"\n',
        "templates/project-profile.json": json.dumps({
            "schema_version": 1,
            "mode": "product",
            "project_name": "{{Project.Name}}",
            "test_commands": ["python -m product_checks"],
        }),
        "docs/templates/l1/正式契約-00-索引.md": "{{Project.Name}} contract\n",
        "docs/templates/追溯矩陣.md": "{{Project.Id}} / {{Project.DisplayName}}\n",
        "docs/public-spec/需求規格.md": "{{Project.Name}} requirements\n",
        "release/manifest.json": json.dumps({
            "schema_version": 1,
            "release_name": "source-base",
            "release_version": "1.0.0",
            "lock_path": "release/lock.json",
            "include": ["pyproject.toml", "templates", "docs", "release/manifest.json"],
        }),
    }
    for relative, content in source_files.items():
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    write_lock(source)
    assert verify_lock(source)["ok"]
    source_lock = (source / "release/lock.json").read_bytes()

    destination = bootstrap(
        source,
        tmp_path / "product",
        project_id="product-a",
        project_name="ProductA",
        display_name="Product A",
    )
    assert (destination / "release/base-lock.json").read_bytes() == source_lock
    assert not (destination / "release/lock.json").exists()
    assert not verify_lock(destination)["ok"]
    assert (destination / "docs/public-spec/需求規格.md").read_bytes() != (
        source / "docs/public-spec/需求規格.md"
    ).read_bytes()
    assert (destination / "docs/正式契約-00-索引.md").is_file()
    assert (destination / "docs/projects/product-a/追溯矩陣.md").is_file()
    profile = json.loads((destination / ".project-profile.json").read_text(encoding="utf-8"))
    assert profile["project_name"] == "ProductA"
    assert profile["test_commands"] == ["python -m product_checks"]
    assert verify_lock(source)["ok"], "Destination identity must not rewrite source authority."
