"""Explicit, read-only inventory of repository-owned agent instruction surfaces.

The workspace pass scans first-party directories even when the release manifest
does not package them: a nested working directory can still expose instructions
to a Host. Manifest exclusions cannot hide first-party agent sources. Dependency,
cache, and local-report trees are pruned without traversal; if the manifest would
package a pruned tree, the scan fails instead of assuming it has no agent assets.
Links/junctions are never followed. An out-of-root link fails; a contained linked
directory fails as unassessed rather than silently concealing nested instructions.

Only manual audit/preflight callers invoke this module. It does not launch Hosts,
install hooks, edit files, or maintain governance state. Generic product SKILL.md
and state.json files outside agent/governance surfaces are deliberately not banned.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
from typing import Any

from tools.release import manifest_excludes_name, manifest_path_key


# The mirror is packaged and audited but only activated for a legacy host.
CURSOR_TEMPLATE_NAME = "SKILL.md.in"
EXPECTED_SKILL_NAMES = (
    "implementation-quality",
    "impact-analysis-before-change",
    "public-spec-apply",
    "systematic-debugging",
    "template-adoption",
    "verification-before-completion",
)
EXPECTED_AGENT_SOURCES = frozenset({
    "AGENTS.md",
    *(f".agents/skills/{name}/SKILL.md" for name in EXPECTED_SKILL_NAMES),
    *(f".cursor/skills/{name}/{CURSOR_TEMPLATE_NAME}" for name in EXPECTED_SKILL_NAMES),
})
PRUNED_DIRECTORY_NAMES = frozenset({
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".tmp",
})
AGENT_SURFACES = frozenset({".agents", ".cursor", ".codex"})
STATE_NAMES = frozenset({"state.json", "ledger.json", "prompt.log"})
INVENTORY_SCHEMA_VERSION = 1


def _manifest_scope(root: Path, problems: set[str]) -> dict[str, list[str]]:
    scope: dict[str, list[str]] = {"include": [], "exclude_names": [], "exclude_globs": []}
    path = root / "release/manifest.json"
    if not path.exists():
        return scope
    try:
        # Never read a manifest through a linked component, including a junction.
        for component in (root / "release", path):
            if _is_link(component):
                problems.add("inventory-linked-manifest:release/manifest.json")
                return scope
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("manifest must be an object")
        for field in scope:
            values = data.get(field, [])
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                raise ValueError("manifest scope must contain string lists")
            scope[field] = values
        for raw in scope["include"]:
            value = PurePosixPath(raw)
            if (not raw or "\\" in raw or ":" in raw or "\x00" in raw
                    or value.is_absolute() or raw != value.as_posix()
                    or any(part in {".", ".."} for part in value.parts)):
                raise ValueError("manifest include must be portable and root-relative")
    except (OSError, UnicodeError, ValueError):
        problems.add("inventory-manifest-invalid")
        return {"include": [], "exclude_names": [], "exclude_globs": []}
    return scope


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction):
        return bool(is_junction())
    if os.name != "nt":
        return False
    # Path.is_junction was added in 3.12; the supported 3.11 runtime exposes
    # the same Windows mount-point tag through non-following lstat instead.
    try:
        return getattr(path.lstat(), "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT
    except (FileNotFoundError, NotADirectoryError):
        return False


def _would_package_subtree(relative: str, scope: dict[str, list[str]]) -> bool:
    # Match the filesystem's case semantics; Windows includes such as DOCS
    # address the same physical docs tree.
    if manifest_excludes_name(relative, scope):
        return False
    relative = manifest_path_key(relative)
    # One matching synthetic child cannot prove that an entire subtree is
    # excluded. Accept only a literal prefix/** covering every descendant.
    for raw_pattern in scope["exclude_globs"]:
        # A non-portable backslash glob cannot prove whole-tree exclusion:
        # POSIX fnmatch treats its separators differently from Windows.
        if "\\" in raw_pattern:
            continue
        pattern = manifest_path_key(raw_pattern)
        if pattern.endswith("/**"):
            prefix = pattern[:-3]
            if not any(character in prefix for character in "*?[") and (
                relative == prefix or relative.startswith(prefix + "/")
            ):
                return False
    return any(relative == include or relative.startswith(include + "/")
               or include.startswith(relative + "/") for include in map(manifest_path_key, scope["include"]))


def _classification(relative: str, *, directory: bool) -> str | None:
    parts = PurePosixPath(relative).parts
    lowered = tuple(part.casefold() for part in parts)
    for index, part in enumerate(lowered):
        if part in {".agent-output", ".governance"}:
            return "forbidden-governance-surface"
        if part in {".cursor", ".codex"} and index + 1 < len(lowered):
            if lowered[index + 1] in {"hooks", "hooks.json"}:
                return "forbidden-project-hooks"
    if directory:
        return None
    name = lowered[-1]
    if len(parts) == 1 and name.startswith(("task-state", "prompt-log")):
        return "forbidden-governance-state"
    if name in {"agents.md", "agents.override.md", "claude.md", ".cursorrules"}:
        return "agent-source"
    if name.endswith(".mdc") and any(
        lowered[index:index + 2] == (".cursor", "rules")
        for index in range(len(lowered) - 1)
    ):
        return "agent-source"
    if name in {"skill.md", CURSOR_TEMPLATE_NAME.casefold()} and any(part in AGENT_SURFACES for part in lowered[:-1]):
        return "agent-source"
    governance_surface = any(part in AGENT_SURFACES for part in lowered[:-1]) or any(
        lowered[index:index + 2] == ("docs", "governance")
        for index in range(len(lowered) - 1)
    )
    if governance_surface and (name in STATE_NAMES or name.startswith(("task-state", "prompt-log"))):
        return "forbidden-governance-state"
    return None


def inventory_snapshot(root: Path) -> dict[str, Any]:
    """Return one stable scan, usable for both policy checks and receipt hashing.

    ``sources`` binds only agent/safety-surface file bytes, not unrelated product
    contents. ``problems`` binds disallowed and unassessed directories, including
    empty hook/state surfaces. File read and traversal errors are explicit failures.
    """
    problems: set[str] = set()
    sources: dict[str, str] = {}
    found_expected: set[str] = set()
    root = Path(root)
    if not root.is_dir():
        return {"schema_version": INVENTORY_SCHEMA_VERSION, "scope": {},
                "sources": {}, "problems": ["inventory-root-unavailable"]}
    root = root.resolve()
    scope = _manifest_scope(root, problems)

    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError:
            relative = directory.relative_to(root).as_posix()
            problems.add("inventory-unreadable-directory:" + relative)
            continue
        for entry in entries:
            path = Path(entry.path)
            relative = path.relative_to(root).as_posix()
            try:
                linked = _is_link(path)
                is_directory = entry.is_dir(follow_symlinks=False)
                kind = _classification(relative, directory=is_directory)
                if kind and kind != "agent-source":
                    problems.add(kind + ":" + relative)
                    # State directories are forbidden even when empty and are
                    # not traversed merely to produce a longer error list.
                    if is_directory:
                        continue
                pruned = (entry.name.casefold() in PRUNED_DIRECTORY_NAMES
                          or relative.casefold() == "reports/local")
                if pruned and (is_directory or linked):
                    if _would_package_subtree(relative, scope):
                        problems.add("unassessed-release-subtree:" + relative)
                    continue
                if linked:
                    try:
                        resolved = path.resolve(strict=True)
                        resolved.relative_to(root)
                    except (OSError, ValueError):
                        problems.add("inventory-path-escape:" + relative)
                        continue
                    if resolved.is_dir():
                        problems.add("inventory-linked-directory:" + relative)
                        continue
                    if kind:
                        problems.add("inventory-linked-agent-source:" + relative)
                        continue
                if is_directory:
                    pending.append(path)
                    continue
                if kind:
                    if kind == "agent-source":
                        if relative in EXPECTED_AGENT_SOURCES:
                            found_expected.add(relative)
                        else:
                            problems.add("unexpected-agent-source:" + relative)
                    sources[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                problems.add("inventory-unreadable-entry:" + relative)

    for relative in EXPECTED_AGENT_SOURCES - found_expected:
        problems.add("missing-agent-source:" + relative)
    return {
        "schema_version": INVENTORY_SCHEMA_VERSION,
        "scope": {**scope, "pruned_directory_names": sorted(PRUNED_DIRECTORY_NAMES),
                  "first_party_manifest_exclusions_hide_sources": False,
                  "follow_directory_links": False},
        "sources": dict(sorted(sources.items())),
        "problems": sorted(problems),
    }


def inventory_problems(root: Path) -> list[str]:
    """Reject every unreviewed Host source or agent-governance side effect."""
    return inventory_snapshot(root)["problems"]


def inventory_digest(root: Path) -> str:
    """Hash one canonical snapshot; no absolute paths or files are written."""
    data = json.dumps(inventory_snapshot(root), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()
