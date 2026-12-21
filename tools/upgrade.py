"""Plan a three-way DevBlueprint adoption without writing product files."""

import argparse
import json
from pathlib import Path
import re
import stat
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.bootstrap import (
    DEFAULT_SKILL_LAYOUT, SKILL_LAYOUTS, installation_sources,
    previous_installation_sources, validate_install_path,
)
from tools.release import sha256_file, verify_lock


def _entry(root: Path, name: str) -> Path:
    """Only inspect regular files below the selected root, without following links."""
    validate_install_path(name)
    path = root
    for part in name.split("/"):
        path = path / part
        try:
            meta = path.lstat()
        except FileNotFoundError:
            return root / name
        if stat.S_ISLNK(meta.st_mode) or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Linked path in {name}")
        if path != root / name and not stat.S_ISDIR(meta.st_mode):
            raise ValueError(f"Non-directory parent in {name}")
    if not stat.S_ISREG(meta.st_mode):
        raise ValueError(f"Expected regular file for {name}")
    return path


def _lock(root: Path, name: str) -> dict:
    data = json.loads(_entry(root, name).read_bytes())
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("algorithm") != "sha256":
        raise ValueError("Unsupported base lock")
    files = data.get("files")
    if not isinstance(files, dict) or not files or any(
        not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
        for value in files.values()
    ):
        raise ValueError("Expected a nonempty file digest map")
    return data


def _decision(base: str | None, current: str | None, incoming: str | None) -> str:
    if current == incoming:
        return "unchanged"
    if incoming == base:
        return "local_only"
    if current != base:
        return "conflict"
    if base is None:
        return "add"
    if incoming is None:
        return "remove"
    return "review"


def plan_upgrade(source: Path, product: Path, *, skill_layout: str = DEFAULT_SKILL_LAYOUT) -> dict[str, list[str]]:
    """Compare the two release inventories and the corresponding product paths."""
    if source.is_symlink() or product.is_symlink():
        raise ValueError("Choose real directories")
    source, product = source.resolve(strict=True), product.resolve(strict=True)
    if source.is_relative_to(product) or product.is_relative_to(source):
        raise ValueError("Select independent source and product trees")
    base = _lock(product, "release/base-lock.json")
    release = _lock(source, "release/lock.json")
    if base.get("release_name") != release.get("release_name"):
        raise ValueError("Different release families")
    old = previous_installation_sources(base["files"], skill_layout)
    new = installation_sources(release["files"], skill_layout)
    names = sorted(old.keys() | new.keys())
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("Case collision in release paths")
    for name in release["files"]:
        _entry(source, name)
    if not verify_lock(source)["ok"] or _lock(source, "release/lock.json") != release:
        raise ValueError("Incoming release differs from lock")
    plan = {key: [] for key in ("add", "unchanged", "local_only", "review", "conflict", "remove")}
    for name in names:
        path = _entry(product, name)
        if old.get(name) is None and new.get(name) is None:
            if path.exists():
                plan["conflict"].append(name)
            continue
        current = sha256_file(path) if path.exists() else None
        prior = base["files"].get(old.get(name))
        incoming = release["files"].get(new.get(name))
        plan[_decision(prior, current, incoming)].append(name)
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--product", type=Path, required=True)
    parser.add_argument("--skill-layout", choices=SKILL_LAYOUTS, default=DEFAULT_SKILL_LAYOUT)
    args = parser.parse_args()
    try:
        plan = plan_upgrade(args.source, args.product, skill_layout=args.skill_layout)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(plan, indent=2))
    return 1 if plan["conflict"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
