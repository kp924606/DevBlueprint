import hashlib
import json
from pathlib import Path

import pytest

from tools.agent_inventory import EXPECTED_SKILL_NAMES, inventory_digest, inventory_problems


def _base(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "AGENTS.md").write_text("root contract", encoding="utf-8")
    for surface in (".agents", ".cursor"):
        for name in EXPECTED_SKILL_NAMES:
            path = root / surface / "skills" / name / ("SKILL.md.in" if surface == ".cursor" else "SKILL.md")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"skill {name}", encoding="utf-8")
    manifest = root / "release/manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({
        "include": ["AGENTS.md", ".agents/skills", ".cursor/skills", "docs", "tools"],
        "exclude_names": [".git", "__pycache__", ".agent-output", ".tmp"],
        "exclude_globs": ["*.zip", "reports/local/**"],
    }), encoding="utf-8")
    return root


def _file(root: Path, relative: str, content: str = "unexpected") -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_expected_inventory_is_clean_and_digest_binds_allowed_bytes(tmp_path):
    root = _base(tmp_path / "repo")
    assert inventory_problems(root) == []
    before = inventory_digest(root)
    assert len(before) == len(hashlib.sha256().hexdigest())
    assert inventory_digest(root) == before
    (root / "AGENTS.md").write_text("changed contract", encoding="utf-8")
    assert inventory_digest(root) != before


@pytest.mark.parametrize("relative", [
    "AGENTS.override.md", "docs/sub/AGENTS.md", "src/deep/AGENTS.override.md",
    "CLAUDE.md", "src/deep/CLAUDE.md",
    ".cursorrules", "src/.cursorrules", ".cursor/rules/nested/test.mdc",
    "src/.cursor/rules/nested/test.mdc",
    ".cursor/skills/implementation-quality/SKILL.md", ".cursor/skills/orphan/SKILL.md.in",
    ".agents/skills/orphan/SKILL.md", ".cursor/skills/orphan/SKILL.md",
    ".agents/skills/implementation-quality/references/SKILL.md",
    "src/deep/.agents/skills/implementation-quality/SKILL.md",
    "src/deep/.cursor/skills/implementation-quality/SKILL.md",
    ".agents/orphan/deep/SKILL.md", "src/.codex/skills/extra/SKILL.md",
])
def test_unreviewed_host_sources_are_rejected_even_outside_package(tmp_path, relative):
    root = _base(tmp_path / "repo")
    before = inventory_digest(root)
    _file(root, relative)
    assert f"unexpected-agent-source:{relative}" in inventory_problems(root)
    assert inventory_digest(root) != before


@pytest.mark.parametrize("relative", [
    ".cursor/hooks.json", ".codex/hooks.json", "src/.cursor/hooks.json",
    "src/.codex/hooks.json", "src/.cursor/hooks/handler.py",
    "src/.codex/hooks/handler.py", ".governance/ledger/entry.json",
    "src/.governance/task-state.json", "src/.agents/state.json",
    "src/.cursor/deep/prompt.log", "src/.codex/ledger.json",
    ".agent-output/receipt.json", "src/.agent-output/report.txt", "docs/governance/state.json",
])
def test_nested_governance_side_effects_are_rejected(tmp_path, relative):
    root = _base(tmp_path / "repo")
    _file(root, relative)
    assert any(relative.startswith(problem.split(":", 1)[1]) for problem in inventory_problems(root))


def test_empty_hook_and_governance_directories_are_not_hidden(tmp_path):
    root = _base(tmp_path / "repo")
    for relative in ("src/.cursor/hooks", "src/.codex/hooks", ".agent-output", "src/.governance"):
        (root / relative).mkdir(parents=True)
    problems = inventory_problems(root)
    assert all(any(problem.endswith(":" + relative) for problem in problems) for relative in (
        "src/.cursor/hooks", "src/.codex/hooks", ".agent-output", "src/.governance",
    ))


def test_product_state_and_generic_skill_documents_are_not_agent_assets(tmp_path):
    root = _base(tmp_path / "repo")
    before = inventory_digest(root)
    for relative in ("state.json", "data/state.json", "src/task-state.json", "docs/examples/SKILL.md", "src/skills/example/SKILL.md"):
        _file(root, relative)
    assert inventory_problems(root) == []
    assert inventory_digest(root) == before


@pytest.mark.parametrize("directory", [".git", "node_modules", ".venv", "__pycache__", ".pytest_cache", ".tmp"])
def test_dependency_cache_and_nonrelease_artifacts_are_pruned(tmp_path, directory):
    root = _base(tmp_path / "repo")
    _file(root, f"{directory}/deep/AGENTS.md")
    assert inventory_problems(root) == []


def test_dependency_subtree_cannot_enter_package_unassessed(tmp_path):
    root = _base(tmp_path / "repo")
    _file(root, "docs/node_modules/deep/AGENTS.md")
    assert "unassessed-release-subtree:docs/node_modules" in inventory_problems(root)
    manifest = root / "release/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["exclude_names"].append("node_modules")
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert inventory_problems(root) == []


def test_narrow_exclusion_cannot_hide_a_packaged_dependency_source(tmp_path):
    root = _base(tmp_path / "repo")
    _file(root, "docs/node_modules/deep/AGENTS.md")
    manifest = root / "release/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["exclude_globs"].append("docs/node_modules/__inventory_child__")
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert "unassessed-release-subtree:docs/node_modules" in inventory_problems(root)


def test_nonportable_glob_cannot_prove_an_entire_pruned_subtree_is_excluded():
    import fnmatch
    from tools.agent_inventory import _would_package_subtree
    scope = {"include": ["docs"], "exclude_names": [],
             "exclude_globs": [r"docs\node_modules\**"]}
    assert not fnmatch.fnmatchcase("docs/node_modules/deep/AGENTS.md", scope["exclude_globs"][0])
    assert _would_package_subtree("docs/node_modules", scope)


def test_dependency_package_scope_uses_filesystem_case_semantics(tmp_path):
    import os
    root = _base(tmp_path / "repo")
    _file(root, "docs/node_modules/deep/AGENTS.md")
    manifest = root / "release/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["include"] = ["DOCS" if os.name == "nt" else "docs"]
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert "unassessed-release-subtree:docs/node_modules" in inventory_problems(root)


@pytest.mark.parametrize("excluded_name", ["NODE_MODULES", "docs"])
def test_dependency_exclusion_agrees_with_actual_release_collection(tmp_path, excluded_name):
    import os
    from tools.agent_inventory import _would_package_subtree
    from tools.release import collect_release_files
    root = _base(tmp_path / "repo")
    _file(root, "docs/node_modules/deep/AGENTS.md")
    scope = {"include": ["DOCS" if os.name == "nt" else "docs"],
             "exclude_names": [excluded_name], "exclude_globs": []}
    actual = collect_release_files(root, scope)
    assert _would_package_subtree("docs/node_modules", scope) == bool(actual)
    manifest = root / "release/manifest.json"
    manifest.write_text(json.dumps(scope), encoding="utf-8")
    assert ("unassessed-release-subtree:docs/node_modules" in inventory_problems(root)) == bool(actual)


def test_root_product_state_is_allowed_but_explicit_task_bookkeeping_is_not(tmp_path):
    root = _base(tmp_path / "repo")
    for relative in ("state.json", "ledger.json"):
        _file(root, relative)
    assert inventory_problems(root) == []
    for relative in ("task-state.json", "prompt-log.txt"):
        _file(root, relative)
        assert f"forbidden-governance-state:{relative}" in inventory_problems(root)


def test_manifest_exclusion_does_not_hide_host_visible_source(tmp_path):
    root = _base(tmp_path / "repo")
    manifest = root / "release/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["exclude_names"].append("src")
    data["exclude_globs"].append("docs/**")
    manifest.write_text(json.dumps(data), encoding="utf-8")
    _file(root, "src/AGENTS.md")
    _file(root, "docs/deep/AGENTS.md")
    assert "unexpected-agent-source:src/AGENTS.md" in inventory_problems(root)
    assert "unexpected-agent-source:docs/deep/AGENTS.md" in inventory_problems(root)


def test_missing_required_asset_and_invalid_root_are_explicit(tmp_path):
    root = _base(tmp_path / "repo")
    (root / "AGENTS.md").unlink()
    assert "missing-agent-source:AGENTS.md" in inventory_problems(root)
    assert inventory_problems(tmp_path / "absent") == ["inventory-root-unavailable"]


def _link_or_simulate(link: Path, target: Path, monkeypatch, *, directory: bool):
    """Exercise real links when permitted, otherwise the same path-policy branch.

    Windows without symlink privilege must not skip a required safety test. The
    fallback is an explicit unit simulation, not a claim of OS integration proof.
    """
    try:
        link.symlink_to(target, target_is_directory=directory)
        return
    except OSError:
        if directory:
            link.mkdir()
        else:
            link.touch()
    real_is_symlink = Path.is_symlink
    real_resolve = Path.resolve
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == link or real_is_symlink(path))
    monkeypatch.setattr(Path, "resolve", lambda path, *args, **kwargs:
                        target if path == link else real_resolve(path, *args, **kwargs))


@pytest.mark.parametrize("outside", [True, False])
def test_directory_links_are_never_followed_or_silently_accepted(tmp_path, outside, monkeypatch):
    root = _base(tmp_path / "repo")
    target = tmp_path / "outside" if outside else root / "contained"
    target.mkdir()
    _file(target, "AGENTS.md")
    link = root / "linked"
    _link_or_simulate(link, target, monkeypatch, directory=True)
    expected = "inventory-path-escape:linked" if outside else "inventory-linked-directory:linked"
    assert expected in inventory_problems(root)


def test_linked_agent_file_is_not_hashed_as_an_ordinary_file(tmp_path, monkeypatch):
    root = _base(tmp_path / "repo")
    agent = root / "AGENTS.md"
    agent.unlink()
    target = _file(root, "contract.txt", "contract")
    _link_or_simulate(agent, target, monkeypatch, directory=False)
    assert "inventory-linked-agent-source:AGENTS.md" in inventory_problems(root)


def test_unreadable_directory_is_an_explicit_gap(tmp_path, monkeypatch):
    from tools import agent_inventory
    root = _base(tmp_path / "repo")
    unreadable = root / "private"
    unreadable.mkdir()
    real_scandir = agent_inventory.os.scandir
    def guarded_scandir(path):
        if Path(path) == unreadable:
            raise PermissionError("unit fixture")
        return real_scandir(path)
    monkeypatch.setattr(agent_inventory.os, "scandir", guarded_scandir)
    assert "inventory-unreadable-directory:private" in inventory_problems(root)


@pytest.mark.parametrize("manifest", ["not-json", "[]", '{"include":["../outside"]}', '{"exclude_names":true}'])
def test_invalid_manifest_scope_cannot_make_inventory_pass(tmp_path, manifest):
    root = _base(tmp_path / "repo")
    (root / "release/manifest.json").write_text(manifest, encoding="utf-8")
    assert "inventory-manifest-invalid" in inventory_problems(root)


def test_windows_junction_uses_the_same_nonfollowing_policy(tmp_path, monkeypatch):
    root = _base(tmp_path / "repo")
    junction = root / "junction"
    target = tmp_path / "outside"
    junction.mkdir()
    target.mkdir()
    real_resolve = Path.resolve
    monkeypatch.setattr(Path, "is_junction", lambda path: path == junction, raising=False)
    monkeypatch.setattr(Path, "resolve", lambda path, *args, **kwargs:
                        target if path == junction else real_resolve(path, *args, **kwargs))
    assert "inventory-path-escape:junction" in inventory_problems(root)


def _without_junction_api(monkeypatch):
    """Retain real filesystem operations while modeling the Python 3.11 API."""
    from tools import agent_inventory
    from types import SimpleNamespace

    class LegacyPath(type(Path())):
        def __getattribute__(self, name):
            if name == "is_junction":
                raise AttributeError("Python 3.11 has no Path.is_junction")
            return super().__getattribute__(name)

    monkeypatch.setattr(agent_inventory, "Path", LegacyPath)
    # Keep pathlib's own platform selection untouched on POSIX test hosts.
    monkeypatch.setattr(agent_inventory, "os", SimpleNamespace(name="nt", scandir=agent_inventory.os.scandir))
    monkeypatch.setattr(agent_inventory, "stat", SimpleNamespace(IO_REPARSE_TAG_MOUNT_POINT=0xA0000003), raising=False)
    return LegacyPath


@pytest.mark.parametrize("outside", [True, False])
def test_windows_junction_without_native_api_is_never_followed(tmp_path, monkeypatch, outside):
    import os
    import subprocess
    from types import SimpleNamespace
    from tools import agent_inventory

    root = _base(tmp_path / "repo")
    target = tmp_path / "outside" if outside else root / "contained"
    target.mkdir()
    _file(target, "AGENTS.md")
    junction = root / "junction"
    real_junction = os.name == "nt"
    if real_junction:
        script = tmp_path / "create-junction.ps1"
        script.write_text(
            "param([string]$Link, [string]$Target)\n"
            "$ErrorActionPreference = 'Stop'\n"
            "New-Item -ItemType Junction -Path $Link -Value $Target | Out-Null\n",
            encoding="utf-8",
        )
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                        str(script), str(junction), str(target)], check=True,
                       capture_output=True, text=True, timeout=15)
    else:
        junction.mkdir()

    try:
        LegacyPath = _without_junction_api(monkeypatch)
        if not real_junction:
            # The non-Windows case is a tag/route unit simulation, never an
            # assertion that the OS created a real Windows junction.
            real_lstat, real_resolve = LegacyPath.lstat, LegacyPath.resolve
            monkeypatch.setattr(LegacyPath, "lstat", lambda path:
                                SimpleNamespace(st_reparse_tag=0xA0000003)
                                if path == junction else real_lstat(path))
            monkeypatch.setattr(LegacyPath, "resolve", lambda path, *args, **kwargs:
                                target if path == junction else real_resolve(path, *args, **kwargs))
        snapshot = agent_inventory.inventory_snapshot(root)
        expected = "inventory-path-escape:junction" if outside else "inventory-linked-directory:junction"
        assert expected in snapshot["problems"]
        assert "junction/AGENTS.md" not in snapshot["sources"]
    finally:
        if real_junction:
            # rmdir removes the junction itself, never its target directory.
            junction.rmdir()
            assert (target / "AGENTS.md").read_text(encoding="utf-8") == "unexpected"


@pytest.mark.parametrize("relative", ["AGENTS.md", "absent", "AGENTS.md/child"])
def test_missing_junction_api_preserves_ordinary_and_missing_paths(tmp_path, monkeypatch, relative):
    from tools import agent_inventory
    root = _base(tmp_path / "repo")
    LegacyPath = _without_junction_api(monkeypatch)
    assert not agent_inventory._is_link(LegacyPath(root / relative))


@pytest.mark.parametrize("manifest", [False, True])
def test_missing_junction_api_reports_lstat_read_error(tmp_path, monkeypatch, manifest):
    from tools import agent_inventory
    root = _base(tmp_path / "repo")
    unreadable = root / "release" if manifest else root / "AGENTS.md"
    LegacyPath = _without_junction_api(monkeypatch)
    real_lstat = LegacyPath.lstat

    def guarded_lstat(path):
        if path == unreadable:
            raise PermissionError("unit fixture")
        return real_lstat(path)

    monkeypatch.setattr(LegacyPath, "lstat", guarded_lstat)
    expected = "inventory-manifest-invalid" if manifest else "inventory-unreadable-entry:AGENTS.md"
    assert expected in inventory_problems(root)
