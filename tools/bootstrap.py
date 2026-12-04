"""Create a personalized derivative repository from a verified DevBlueprint release."""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.profile import validate_profile
from tools.release import collect_release_files, load_manifest, read_locked_release_file, verify_lock


PROJECT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _replace_project_tokens(text: str, project_id: str, project_name: str, display_name: str) -> str:
    replacements = {
        "{{Project.Id}}": project_id,
        "{{Project.Name}}": project_name,
        "{{Project.DisplayName}}": display_name,
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text


def _is_linked_path(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    return bool(callable(is_junction) and is_junction())


def _reject_existing_destination(raw_destination: Path) -> None:
    """Reject a caller destination that already exists, including dangling aliases.

    Must run on the raw path before resolve(), which would drop alias identity.
    """
    if os.path.lexists(raw_destination):
        raise FileExistsError("destination must not already exist")


def _publish_directory_no_replace(source: Path, destination: Path) -> None:
    """Publish source onto destination only when destination does not already exist."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        move_file_ex = ctypes.windll.kernel32.MoveFileExW
        move_file_ex.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move_file_ex.restype = wintypes.BOOL
        # MOVEFILE_WRITE_THROUGH=0x8; deliberately omit MOVEFILE_REPLACE_EXISTING.
        if move_file_ex(str(source), str(destination), 0x8):
            return
        error = ctypes.GetLastError()
        # ERROR_ALREADY_EXISTS=183, ERROR_FILE_EXISTS=80
        if error in {80, 183} or os.path.lexists(destination):
            raise FileExistsError("destination must not already exist")
        raise OSError(error, f"MoveFileExW failed while publishing {destination}")

    # POSIX: exclusively reserve an empty destination we own, then rename onto it.
    # Plain os.rename can replace a concurrently created empty directory.
    try:
        os.mkdir(destination)
    except FileExistsError:
        raise FileExistsError("destination must not already exist") from None
    except OSError as error:
        if os.path.lexists(destination):
            raise FileExistsError("destination must not already exist") from error
        raise
    reserved = destination
    reservation = reserved.lstat()
    try:
        current = reserved.lstat()
        if (
            _is_linked_path(reserved)
            or not reserved.is_dir()
            or any(reserved.iterdir())
            or (current.st_dev, current.st_ino) != (reservation.st_dev, reservation.st_ino)
        ):
            raise FileExistsError("destination must not already exist")
        os.rename(source, reserved)
    except Exception:
        # Only remove the empty directory we still own; never rmdir a substituted path.
        try:
            current = reserved.lstat()
        except FileNotFoundError:
            current = None
        if current is not None and (
            (current.st_dev, current.st_ino) == (reservation.st_dev, reservation.st_ino)
            and reserved.is_dir()
            and not _is_linked_path(reserved)
            and not any(reserved.iterdir())
        ):
            os.rmdir(reserved)
        raise


def bootstrap(
    source: Path,
    destination: Path,
    *,
    project_id: str,
    project_name: str,
    display_name: str,
) -> Path:
    raw_destination = destination
    _reject_existing_destination(raw_destination)
    source = source.resolve()
    destination = destination.resolve()
    if not PROJECT_ID.fullmatch(project_id):
        raise ValueError("project_id must be 1-64 characters: letters, digits, dot, underscore, or hyphen")
    if not project_name.strip() or not display_name.strip():
        raise ValueError("project_name and display_name are required")
    # Resolve can create a different lexical view; re-check the resolved path too.
    _reject_existing_destination(destination)
    if destination == source or source in destination.parents or destination in source.parents:
        raise ValueError("destination must be separate from the DevBlueprint source tree")
    lock_report = verify_lock(source)
    if not lock_report["ok"]:
        raise ValueError(f"source release lock verification failed: {lock_report}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(source)
    source_lock = source / manifest["lock_path"]
    lock_bytes = source_lock.read_bytes()
    expected_files = json.loads(lock_bytes.decode("utf-8")).get("files", {})
    with tempfile.TemporaryDirectory(prefix=".devblueprint-bootstrap-", dir=destination.parent) as raw_stage:
        stage = Path(raw_stage) / destination.name
        stage.mkdir()
        for source_file in collect_release_files(source, manifest):
            relative = source_file.relative_to(source)
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(
                read_locked_release_file(source_file, relative.as_posix(), expected_files)
            )

        base_lock = stage / "release" / "base-lock.json"
        base_lock.parent.mkdir(parents=True, exist_ok=True)
        if source_lock.read_bytes() != lock_bytes:
            raise ValueError("source release lock changed during bootstrap")
        base_lock.write_bytes(lock_bytes)

        post_copy_report = verify_lock(source)
        if not post_copy_report["ok"] or source_lock.read_bytes() != lock_bytes:
            raise ValueError(f"source release changed during bootstrap: {post_copy_report}")

        profile = json.loads((stage / "templates" / "project-profile.json").read_text(encoding="utf-8"))
        if not isinstance(profile, dict):
            raise ValueError("templates/project-profile.json must be a JSON object")
        profile["mode"] = "product"
        profile["project_id"] = project_id
        profile["project_name"] = project_name
        profile["display_name"] = display_name
        profile.setdefault("delivery_targets", [])
        profile.setdefault("source_roots", [])
        profile.setdefault("test_commands", [])
        profile.setdefault("decisions", [])
        profile.setdefault("schema_version", 1)
        allowed = {
            "schema_version",
            "mode",
            "project_id",
            "project_name",
            "display_name",
            "delivery_targets",
            "source_roots",
            "test_commands",
            "decisions",
        }
        profile = {key: profile[key] for key in allowed if key in profile}
        validate_profile(profile, require_project_id=True)
        (stage / ".project-profile.json").write_text(
            json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        for template in sorted((stage / "docs" / "templates" / "l1").glob("正式契約-*.md")):
            text = _replace_project_tokens(template.read_text(encoding="utf-8"), project_id, project_name, display_name)
            (stage / "docs" / template.name).write_text(text, encoding="utf-8", newline="\n")

        trace_template = stage / "docs" / "templates" / "追溯矩陣.md"
        trace_target = stage / "docs" / "projects" / project_id / "追溯矩陣.md"
        trace_target.parent.mkdir(parents=True, exist_ok=True)
        trace_target.write_text(
            _replace_project_tokens(trace_template.read_text(encoding="utf-8"), project_id, project_name, display_name),
            encoding="utf-8",
            newline="\n",
        )

        req_path = stage / "docs" / "public-spec" / "需求規格.md"
        req_path.write_text(
            _replace_project_tokens(req_path.read_text(encoding="utf-8"), project_id, project_name, display_name),
            encoding="utf-8",
            newline="\n",
        )
        _publish_directory_no_replace(stage, destination)
        if not destination.is_dir() or _is_linked_path(destination):
            raise ValueError("bootstrap publish did not create a regular destination directory")
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--destination", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--project-name", required=True)
    parser.add_argument("--display-name", required=True)
    args = parser.parse_args(argv)
    result = bootstrap(
        Path(args.source),
        Path(args.destination),
        project_id=args.project_id,
        project_name=args.project_name,
        display_name=args.display_name,
    )
    print(f"Derived project created: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
