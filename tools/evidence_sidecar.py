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


def _lexical_absolute(path: Path) -> Path:
    return path if path.is_absolute() else Path.cwd() / path


def _prepare_root(path: Path, *, field: str) -> Path:
    """Keep a lexical absolute root, reject aliases, then compare with resolve()."""
    lexical = _lexical_absolute(path)
    if _is_link(lexical):
        raise ValueError(f"{field} root must not be an alias: {lexical}")
    if not lexical.exists() or not lexical.is_dir():
        raise ValueError(f"{field} root must be an existing directory: {lexical}")
    # Walk lexical parents for aliases before resolve can erase them.
    current = lexical
    while True:
        if _is_link(current):
            raise ValueError(f"{field} root ancestor must not be an alias: {current}")
        if current.parent == current:
            break
        current = current.parent
    resolved = lexical.resolve(strict=True)
    if _is_link(resolved):
        raise ValueError(f"{field} resolved root must not be an alias: {resolved}")
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical.resolve(strict=True))):
        raise ValueError(f"{field} root resolve mismatch: {lexical} -> {resolved}")
    return resolved


def _reject_alias_chain(
    root: Path,
    relative: str,
    *,
    field: str,
    allow_missing_ancestors: bool = False,
) -> Path:
    """Return root/relative only when every existing ancestor under root is real."""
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
        # Alias identity before exists(): dangling reparse points fail exists()
        # and must not be treated as creatable missing paths.
        if _is_link(current):
            raise ValueError(f"{field} path contains an alias component: {relative}")
        if not current.exists():
            if is_final or allow_missing_ancestors:
                candidate = root.joinpath(*parts)
                try:
                    candidate.resolve(strict=False).relative_to(root)
                except (OSError, ValueError) as error:
                    raise ValueError(f"{field} path escapes root: {relative}") from error
                return candidate
            raise FileNotFoundError(f"{field} ancestor missing: {current}")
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
    if _is_link(path):
        raise ValueError(f"evidence path must be a regular file, not an alias: {path}")
    if not path.exists():
        raise FileNotFoundError(f"missing evidence file: {path}")
    if not path.is_file():
        raise ValueError(f"evidence path is not a regular file: {path}")
    return path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _stage_bytes(target: Path, data: bytes) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if _is_link(target.parent):
        raise ValueError(f"destination parent must not be an alias: {target.parent}")
    # Reject the destination leaf alias even when exists() is false (dangling).
    if _is_link(target):
        raise ValueError(f"destination must not be an alias: {target}")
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
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return temporary


def materialize_evidence(source_root: Path, destination_root: Path) -> list[str]:
    """Copy verified evidence files from source_root into destination_root."""
    source_root = _prepare_root(source_root, field="source")
    destination_root = _prepare_root(destination_root, field="destination")
    payloads: list[tuple[str, Path, bytes]] = []
    # Phase 1: prove every canonical source before any destination write.
    for relative in CANONICAL_EVIDENCE_FILES:
        source = _reject_alias_chain(source_root, relative, field="source")
        require_regular_file(source)
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha256_file(source):
            raise ValueError(f"evidence changed while reading: {relative}")
        payloads.append((relative, source, data))

    # Phase 2: validate destination paths without writing.
    targets: list[tuple[str, Path, bytes]] = []
    for relative, _source, data in payloads:
        target = _reject_alias_chain(
            destination_root,
            relative,
            field="destination",
            allow_missing_ancestors=True,
        )
        if _is_link(target):
            raise ValueError(f"destination path contains an alias component: {relative}")
        if target.exists():
            require_regular_file(target)
        targets.append((relative, target, data))

    # Phase 3: stage all temps first.
    staged: list[tuple[str, Path, Path, bytes | None]] = []
    try:
        for relative, target, data in targets:
            previous = target.read_bytes() if target.exists() else None
            temporary = _stage_bytes(target, data)
            staged.append((relative, target, temporary, previous))
        # Phase 4: replace all; restore previous bytes if any replace fails.
        replaced: list[tuple[Path, bytes | None]] = []
        try:
            for _relative, target, temporary, previous in staged:
                os.replace(temporary, target)
                replaced.append((target, previous))
                require_regular_file(target)
        except Exception:
            for target, previous in reversed(replaced):
                if previous is None:
                    target.unlink(missing_ok=True)
                else:
                    restore = _stage_bytes(target, previous)
                    os.replace(restore, target)
            raise
    finally:
        for _relative, _target, temporary, _previous in staged:
            temporary.unlink(missing_ok=True)
    return [relative for relative, _target, _data in targets]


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
