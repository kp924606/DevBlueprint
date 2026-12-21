"""Synchronize canonical Codex skills to Cursor mirrors.

This is a manually invoked maintenance command. It is never called by a hook.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.agent_inventory import CURSOR_TEMPLATE_NAME


def sync(root: Path, *, check: bool = False) -> list[str]:
    source = root / ".agents" / "skills"
    target = root / ".cursor" / "skills"
    drift: list[str] = []
    for skill in sorted(path for path in source.iterdir() if path.is_dir()):
        source_file = skill / "SKILL.md"
        if not source_file.is_file():
            continue
        target_file = target / skill.name / CURSOR_TEMPLATE_NAME
        if not target_file.is_file() or target_file.read_bytes() != source_file.read_bytes():
            drift.append(skill.name)
            if not check:
                target_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_file, target_file)
    return drift


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    drift = sync(Path(args.root).resolve(), check=args.check)
    if args.check and drift:
        print("Skill drift: " + ", ".join(drift))
        return 1
    print("Skills synchronized: " + (", ".join(drift) if drift else "already in parity"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

