"""Materialize or validate the four canonical release evidence files.

Public Git/ZIP packages omit receipt bytes. Acceptance worktrees and audit
clean-copy checks may materialize verified regular files from an independently
named sidecar into the canonical release/evidence paths.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
from pathlib import Path

CANONICAL_EVIDENCE_FILES = (
    "release/evidence/host-smoke.json",
    "release/evidence/host-spec-snapshot.json",
    "release/evidence/host-smoke-independent-review.json",
    "release/evidence/agent-assets-independent-review.json",
)


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction) and is_junction():
        return True
    if os.name != "nt":
        return False
    try:
        return getattr(path.lstat(), "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT
    except (FileNotFoundError, NotADirectoryError):
        return False


def require_regular_file(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"missing evidence file: {path}")
    if _is_link(path):
        raise ValueError(f"evidence path must be a regular file, not an alias: {path}")
    if not path.is_file():
        raise ValueError(f"evidence path is not a regular file: {path}")
    return path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def materialize_evidence(source_root: Path, destination_root: Path) -> list[str]:
    """Copy verified evidence files from source_root into destination_root."""
    source_root = source_root.resolve()
    destination_root = destination_root.resolve()
    copied: list[str] = []
    for relative in CANONICAL_EVIDENCE_FILES:
        source = require_regular_file(source_root / relative)
        target = destination_root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and _is_link(target):
            raise ValueError(f"destination evidence path must not be an alias: {relative}")
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha256_file(source):
            raise ValueError(f"evidence changed while reading: {relative}")
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        try:
            temporary.write_bytes(data)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        require_regular_file(target)
        copied.append(relative)
    return copied


def materialize_from_sidecar(sidecar: Path, root: Path) -> list[str]:
    """Copy sidecar files that use the same relative canonical paths into root."""
    return materialize_evidence(sidecar, root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    materialize = sub.add_parser("materialize", help="copy sidecar evidence into a worktree")
    materialize.add_argument("--sidecar", required=True)
    materialize.add_argument("--root", default=".")
    sub.add_parser("list", help="print canonical evidence paths")
    args = parser.parse_args(argv)
    if args.action == "list":
        for relative in CANONICAL_EVIDENCE_FILES:
            print(relative)
        return 0
    copied = materialize_from_sidecar(Path(args.sidecar), Path(args.root))
    for relative in copied:
        print(f"materialized: {relative}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
