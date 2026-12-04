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
import tempfile
from pathlib import Path, PurePosixPath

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


def _reject_alias_chain(
    root: Path,
    relative: str,
    *,
    field: str,
    allow_missing_ancestors: bool = False,
) -> Path:
    """Return root/relative only when every existing ancestor under root is real."""
    root = root.resolve(strict=True)
    if _is_link(root):
        raise ValueError(f"{field} root must not be an alias: {root}")
    if not root.is_dir():
        raise ValueError(f"{field} root must be a directory: {root}")
    relative = PurePosixPath(relative).as_posix()
    if (
        not relative
        or "\\" in relative
        or ":" in relative
        or "\x00" in relative
        or PurePosixPath(relative).is_absolute()
        or any(part in {"", ".", ".."} for part in PurePosixPath(relative).parts)
    ):
        raise ValueError(f"{field} path must be a portable root-relative path: {relative!r}")
    current = root
    parts = PurePosixPath(relative).parts
    for index, part in enumerate(parts):
        current = current / part
        is_final = index == len(parts) - 1
        if not current.exists():
            if is_final or allow_missing_ancestors:
                candidate = root.joinpath(*parts)
                try:
                    candidate.resolve(strict=False).relative_to(root)
                except (OSError, ValueError) as error:
                    raise ValueError(f"{field} path escapes root: {relative}") from error
                return candidate
            raise FileNotFoundError(f"{field} ancestor missing: {current}")
        if _is_link(current):
            raise ValueError(f"{field} path contains an alias component: {relative}")
        if is_final:
            break
        if not current.is_dir():
            raise ValueError(f"{field} ancestor must be a directory: {current}")
    try:
        current.resolve(strict=False).relative_to(root)
    except (OSError, ValueError) as error:
        raise ValueError(f"{field} path escapes root: {relative}") from error
    return current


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


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if _is_link(target.parent):
        raise ValueError(f"destination parent must not be an alias: {target.parent}")
    if target.exists():
        require_regular_file(target)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=target.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    require_regular_file(target)


def materialize_evidence(source_root: Path, destination_root: Path) -> list[str]:
    """Copy verified evidence files from source_root into destination_root."""
    source_root = source_root.resolve(strict=True)
    destination_root = destination_root.resolve(strict=True)
    payloads: list[tuple[str, bytes]] = []
    # Phase 1: prove every canonical source is a regular file under a safe root
    # before any destination write begins.
    for relative in CANONICAL_EVIDENCE_FILES:
        source = _reject_alias_chain(source_root, relative, field="source")
        require_regular_file(source)
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha256_file(source):
            raise ValueError(f"evidence changed while reading: {relative}")
        payloads.append((relative, data))

    # Phase 2: validate destination paths without writing.
    for relative, _data in payloads:
        target = _reject_alias_chain(
            destination_root,
            relative,
            field="destination",
            allow_missing_ancestors=True,
        )
        if target.exists():
            require_regular_file(target)

    # Phase 3: exclusive temps then atomic replace; failures before replace leave
    # canonical targets untouched.
    for relative, data in payloads:
        target = destination_root / relative
        _atomic_write_bytes(target, data)
    return [relative for relative, _ in payloads]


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
