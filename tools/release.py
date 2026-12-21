"""Manual, deterministic release manifest and hash-lock tooling."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import subprocess
import tempfile
import tomllib
import zipfile
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any, Iterable


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _validated_manifest_path(raw: Any, field: str) -> str:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise ValueError(f"manifest {field} must be a non-empty portable relative path")
    raw = raw.strip()
    if "\\" in raw:
        raise ValueError(f"manifest {field} contains an unsafe path: {raw!r}")
    value = raw
    path = PurePosixPath(value)
    if (
        value != path.as_posix()
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
        or ":" in value
    ):
        raise ValueError(f"manifest {field} contains an unsafe path: {raw!r}")
    return path.as_posix()


def _root_bound_path(root: Path, relative: str, *, field: str) -> Path:
    root = root.resolve()
    candidate = root / relative
    try:
        resolved = candidate.resolve(strict=False)
        resolved.relative_to(root)
    except (OSError, ValueError):
        raise ValueError(f"manifest {field} escapes repository root: {relative!r}") from None
    # Existing symlink components can redirect a supposedly relative entry
    # outside the source tree.  Reject them explicitly rather than packaging
    # whatever happens to be at the target today.
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            try:
                current.resolve(strict=True).relative_to(root)
            except (OSError, ValueError):
                raise ValueError(f"manifest {field} follows an unsafe symlink: {relative!r}") from None
    return candidate


def load_manifest(root: Path) -> dict[str, Any]:
    manifest_path = root / "release" / "manifest.json"
    data = _read_json(manifest_path)
    if not isinstance(data, dict):
        raise ValueError("release manifest must be a JSON object")
    if data.get("schema_version") != 1:
        raise ValueError("unsupported release manifest schema")
    if (
        not isinstance(data.get("release_name"), str)
        or not data["release_name"].strip()
        or not isinstance(data.get("release_version"), str)
        or any(
            not isinstance(data.get(key, []), list)
            or any(not isinstance(item, str) for item in data.get(key, []))
            for key in ("exclude_names", "exclude_globs")
        )
    ):
        raise ValueError("release manifest metadata or exclusions have invalid shape")
    if not isinstance(data.get("include"), list) or not data.get("include") or not data.get("lock_path"):
        raise ValueError("release manifest must declare include and lock_path")
    include: list[str] = []
    for raw in data["include"]:
        include.append(_validated_manifest_path(raw, "include"))
    lock_path = _validated_manifest_path(data["lock_path"], "lock_path")
    if lock_path != "release/lock.json":
        raise ValueError("manifest lock_path must be the canonical release/lock.json")
    # Validate containment before touching the filesystem.  This also catches
    # a symlinked release directory or an absolute/drive-qualified path.
    for relative in [*include, lock_path]:
        _root_bound_path(root, relative, field="include/lock_path")
    data["include"] = include
    data["lock_path"] = lock_path
    project_path = root / "pyproject.toml"
    if not project_path.is_file():
        raise ValueError("release source must contain pyproject.toml")
    project_version = tomllib.loads(project_path.read_text(encoding="utf-8")).get("project", {}).get("version")
    if project_version != data.get("release_version"):
        raise ValueError("pyproject version must match release manifest version")
    return data


def manifest_path_key(value: str) -> str:
    """Use the same platform path matching in packaging and inventory."""
    return os.path.normcase(value).replace("\\", "/")


def manifest_excludes_name(relative: str, manifest: dict[str, Any]) -> bool:
    names = {manifest_path_key(name) for name in manifest.get("exclude_names", [])}
    return any(part in names for part in PurePosixPath(manifest_path_key(relative)).parts)


def _is_excluded(relative: str, manifest: dict[str, Any]) -> bool:
    if manifest_excludes_name(relative, manifest):
        return True
    return any(fnmatch.fnmatch(relative, pattern) for pattern in manifest.get("exclude_globs", []))


def collect_release_files(root: Path, manifest: dict[str, Any]) -> list[Path]:
    root = root.resolve()
    collected: dict[str, Path] = {}
    missing: list[str] = []
    for raw in manifest["include"]:
        relative_root = _validated_manifest_path(raw, "include")
        candidate = _root_bound_path(root, relative_root, field="include")
        if not candidate.exists():
            missing.append(relative_root)
            continue
        items: Iterable[Path] = candidate.rglob("*") if candidate.is_dir() else (candidate,)
        for path in items:
            if not path.is_file():
                continue
            try:
                relative = path.resolve(strict=True).relative_to(root).as_posix()
            except (OSError, ValueError):
                raise ValueError(f"release manifest entry escapes repository root: {path}") from None
            if not _is_excluded(relative, manifest):
                collected[relative] = path
    if missing:
        raise FileNotFoundError("release manifest entries missing: " + ", ".join(sorted(missing)))
    return [collected[key] for key in sorted(collected)]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_locked_release_file(path: Path, relative: str, expected_files: dict[str, str]) -> bytes:
    """Read once, then prove the exact bytes being consumed match the release lock."""
    data = path.read_bytes()
    expected = expected_files.get(relative)
    actual = hashlib.sha256(data).hexdigest()
    if expected is None or actual != expected:
        raise ValueError(f"release file changed during operation: {relative}")
    return data


def build_lock(root: Path) -> dict[str, Any]:
    root = root.resolve()
    manifest = load_manifest(root)
    manifest_path = root / "release" / "manifest.json"
    files = {
        path.relative_to(root).as_posix(): sha256_file(path)
        for path in collect_release_files(root, manifest)
    }
    return {
        "schema_version": 1,
        "algorithm": "sha256",
        "release_name": manifest["release_name"],
        "release_version": manifest["release_version"],
        "manifest_sha256": sha256_file(manifest_path),
        "files": files,
    }


def _git(root: Path, *args: str) -> bytes:
    """Do not inherit another checkout's index from a surrounding Git command."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.check_output(["git", "-C", str(root), *args], env=env)


def _check_line_endings(root: Path, files: dict[str, str]) -> None:
    if not (root / ".git").exists():
        return
    listing = _git(root, "ls-files", "-z", "--eol", "--cached", "--others", "--exclude-standard")
    for record in listing.decode("utf-8").split("\0"):
        info, _, path = record.partition("\t")
        if path not in files:
            continue
        fields = info.split()
        for ending in ("lf", "crlf"):
            if f"eol={ending}" in fields and fields[1] in {"w/lf", "w/crlf", "w/mixed"}:
                if fields[1] != f"w/{ending}":
                    raise ValueError(f"Git line ending mismatch for {path}, expected {ending}")


def verify_index(root: Path) -> list[str]:
    """Compare the complete package with staged Git blobs, including the lock."""
    root = root.resolve()
    manifest = load_manifest(root)
    files = {p.relative_to(root).as_posix(): p for p in collect_release_files(root, manifest)}
    files[manifest["lock_path"]] = root / manifest["lock_path"]
    changes = set(files)
    listing = _git(root, "ls-files", "--stage", "-z").decode("utf-8")
    for record in listing.rstrip("\0").split("\0"):
        if not record:
            continue
        info, path = record.split("\t", 1)
        mode, oid, stage = info.split()
        if path not in files:
            included = any(path == item or path.startswith(item + "/") for item in manifest["include"])
            if included and not _is_excluded(path, manifest):
                changes.add(path)
            continue
        if stage != "0" or mode not in {"100644", "100755"}:
            continue
        data = files[path].read_bytes()
        header = f"blob {len(data)}\0".encode("ascii")
        algorithm = {40: "sha1", 64: "sha256"}[len(oid)]
        if hashlib.new(algorithm, header + data, usedforsecurity=False).hexdigest() == oid:
            changes.discard(path)
    return sorted(changes)


def write_lock(root: Path) -> Path:
    root = root.resolve()
    manifest = load_manifest(root)
    lock_path = _root_bound_path(root, manifest["lock_path"], field="lock_path")
    if lock_path.exists() and lock_path.is_symlink():
        raise ValueError("release lock path must not be a symlink")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    previous_bytes = lock_path.read_bytes() if lock_path.is_file() else None
    first = build_lock(root)
    _check_line_endings(root, first["files"])
    second = build_lock(root)
    if first != second:
        raise ValueError("release source changed while building lock; old lock preserved")
    payload = (json.dumps(first, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{lock_path.name}.", suffix=".tmp", dir=lock_path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        # The second build is deliberately after the temp write.  A concurrent
        # editor therefore cannot make the newly published lock describe a
        # different source tree.
        if build_lock(root) != first:
            raise ValueError("release source changed during lock write; old lock preserved")
        os.replace(temporary_path, lock_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    if verify_lock(root).get("ok") is not True:
        # A concurrent source edit can invalidate the just-published lock.  Do
        # not leave that partial result visible: restore the exact previous
        # bytes atomically (or remove a lock that did not previously exist).
        if previous_bytes is not None:
            descriptor, restore_name = tempfile.mkstemp(
                prefix=f".{lock_path.name}.restore.", suffix=".tmp", dir=lock_path.parent
            )
            restore_path = Path(restore_name)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(previous_bytes)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(restore_path, lock_path)
            finally:
                restore_path.unlink(missing_ok=True)
        else:
            lock_path.unlink(missing_ok=True)
        raise ValueError("new release lock failed immediate post-write verification")
    return lock_path


def verify_lock(root: Path) -> dict[str, Any]:
    root = root.resolve()
    manifest = load_manifest(root)
    lock_path = root / manifest["lock_path"]
    if not lock_path.is_file():
        return {"ok": False, "missing_lock": True, "missing": [], "changed": [], "unexpected": []}
    expected = _read_json(lock_path)
    current = build_lock(root)
    if (
        not isinstance(expected, dict)
        or not isinstance(expected.get("files"), dict)
        or any(
            not isinstance(path, str) or not isinstance(digest, str)
            for path, digest in expected["files"].items()
        )
    ):
        return {
            "ok": False, "missing_lock": False, "metadata_ok": False,
            "missing": [], "changed": [], "unexpected": [],
            "file_count": len(current["files"]), "error": "invalid-lock-shape",
        }
    expected_files = expected.get("files", {})
    current_files = current["files"]
    missing = sorted(set(expected_files) - set(current_files))
    unexpected = sorted(set(current_files) - set(expected_files))
    changed = sorted(
        path
        for path in set(expected_files) & set(current_files)
        if expected_files[path] != current_files[path]
    )
    metadata_ok = all(
        expected.get(key) == current.get(key)
        for key in ("schema_version", "algorithm", "release_name", "release_version", "manifest_sha256")
    )
    return {
        "ok": metadata_ok and not missing and not changed and not unexpected,
        "missing_lock": False,
        "metadata_ok": metadata_ok,
        "missing": missing,
        "changed": changed,
        "unexpected": unexpected,
        "file_count": len(current_files),
    }


def build_package(root: Path, output: Path, *, overwrite: bool = False) -> Path:
    root = root.resolve()
    report = verify_lock(root)
    if not report["ok"]:
        raise ValueError(f"release lock verification failed: {report}")
    if output.is_symlink():
        raise ValueError("Refuse a symbolic link as package output")
    output = output.parent.resolve() / output.name
    if output.exists() and not overwrite:
        raise FileExistsError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(root)
    lock_path = root / manifest["lock_path"]
    lock_bytes = lock_path.read_bytes()
    expected_files = json.loads(lock_bytes.decode("utf-8")).get("files", {})
    files = collect_release_files(root, manifest)
    files_by_relative = {path.relative_to(root).as_posix(): path for path in files}
    lock_relative = lock_path.relative_to(root).as_posix()
    descriptor, name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for relative in sorted([*files_by_relative, lock_relative]):
                if relative == lock_relative:
                    if lock_path.read_bytes() != lock_bytes:
                        raise ValueError("release lock changed during operation")
                    data = lock_bytes
                else:
                    data = read_locked_release_file(files_by_relative[relative], relative, expected_files)
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        post_report = verify_lock(root)
        if not post_report["ok"] or lock_path.read_bytes() != lock_bytes:
            raise ValueError(f"release changed during package build: {post_report}")
        if overwrite:
            temporary.replace(output)
        else:
            os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "lock", "package"), nargs="?", default="verify")
    parser.add_argument("--root", default=".")
    parser.add_argument("--output")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--git", action="store_true", help="also compare release bytes with Git's index")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.git and args.action != "verify":
        parser.error("--git is only valid with verify")
    root = Path(args.root).resolve()
    if args.action == "lock":
        path = write_lock(root)
        print(f"Release lock written: {path}")
        return 0
    if args.action == "package":
        if not args.output:
            parser.error("package requires --output")
        path = build_package(root, Path(args.output), overwrite=args.overwrite)
        print(f"Release package written: {path}")
        return 0
    report = verify_lock(root)
    if args.git:
        report["index_drift"] = verify_index(root)
        report["ok"] = report["ok"] and not report["index_drift"]
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else f"Release lock: {'PASS' if report['ok'] else 'FAIL'} ({report})")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
