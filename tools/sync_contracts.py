"""Render the cross-host AGENTS.md file from one canonical agent contract.

This maintenance command is manually invoked and never runs from a hook.
"""

from __future__ import annotations

import argparse
from pathlib import Path


GENERATED_NOTICE = (
    "<!-- Generated from docs/governance/AGENT-CONTRACT.md; "
    "run `python tools/sync_contracts.py` and do not edit this copy. -->"
)


def _canonical(root: Path) -> str:
    source = root / "docs" / "governance" / "AGENT-CONTRACT.md"
    text = source.read_text(encoding="utf-8").strip()
    marker = "```text\npurpose_problem="
    if marker not in text:
        raise ValueError(f"canonical contract is missing {marker!r}")
    return text[text.index(marker) :]


def render(root: Path) -> dict[Path, str]:
    body = _canonical(root)
    agents = (
        "# DevBlueprint agent contract\n\n"
        f"{GENERATED_NOTICE}\n\n"
        "This file is loaded by Codex. The English contract below is normative for agents. "
        "User-facing replies follow the operator language; Status Card keys stay the exact Chinese labels in §4.\n\n"
        f"{body}\n"
    )
    return {root / "AGENTS.md": agents}


def sync(root: Path, *, check: bool = False) -> list[str]:
    drift: list[str] = []
    for path, expected in render(root).items():
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        if current != expected:
            drift.append(path.relative_to(root).as_posix())
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(expected, encoding="utf-8", newline="\n")
    obsolete = root / ".cursor" / "rules" / "00-foundation.mdc"
    if obsolete.exists():
        drift.append(obsolete.relative_to(root).as_posix())
        if not check:
            obsolete.unlink()
    return drift


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    drift = sync(Path(args.root).resolve(), check=args.check)
    if args.check and drift:
        print("Agent contract drift: " + ", ".join(drift))
        return 1
    print("Agent contracts synchronized: " + (", ".join(drift) if drift else "already in parity"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
