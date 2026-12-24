import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

import tools.bootstrap as bootstrap_module
import tools.release as release_module
from tools.bootstrap import bootstrap
from tools.release import build_package, verify_lock


ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_python_project_version_matches_release_manifest():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    manifest = json.loads((ROOT / "release/manifest.json").read_text(encoding="utf-8"))
    assert project["version"] == manifest["release_version"]


def test_release_tool_rejects_project_manifest_version_drift(tmp_path):
    manifest_dir = tmp_path / "release"
    manifest_dir.mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "fixture"\nversion = "1.0.0"\n',
        encoding="utf-8",
    )
    (manifest_dir / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "release_name": "Fixture",
                "release_version": "2.0.0",
                "lock_path": "release/lock.json",
                "include": ["pyproject.toml"],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="pyproject version"):
        release_module.load_manifest(tmp_path)


def test_release_manifest_rejects_parseable_wrong_json_shape(tmp_path):
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    (release_dir / "manifest.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        release_module.load_manifest(tmp_path)


@pytest.mark.parametrize("lock_payload", ["[]", '{"files": null}', '{"files": []}'])
def test_release_lock_rejects_parseable_wrong_json_shape(tmp_path, lock_payload):
    release_dir = tmp_path / "release"
    release_dir.mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "fixture"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    (release_dir / "manifest.json").write_text(
        json.dumps({
            "schema_version": 1, "release_name": "Fixture", "release_version": "1.0.0",
            "lock_path": "release/lock.json", "include": ["pyproject.toml"],
        }),
        encoding="utf-8",
    )
    (release_dir / "lock.json").write_text(lock_payload, encoding="utf-8")
    report = verify_lock(tmp_path)
    assert report["ok"] is False
    assert report["error"] == "invalid-lock-shape"


@pytest.mark.parametrize("unsafe_lock", ["../outside.json", r"C:\outside.json", "/outside.json"])
def test_release_manifest_rejects_lock_path_escape(tmp_path, unsafe_lock):
    manifest_dir = tmp_path / "release"
    manifest_dir.mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "fixture"\nversion = "1.0.0"\n',
        encoding="utf-8",
    )
    (manifest_dir / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "release_name": "Fixture",
                "release_version": "1.0.0",
                "lock_path": unsafe_lock,
                "include": ["pyproject.toml"],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="manifest lock_path|canonical"):
        release_module.load_manifest(tmp_path)


def test_release_lock_write_is_atomic_and_rejects_outside_symlink(tmp_path):
    root = tmp_path / "repo"
    (root / "release").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "fixture"\nversion = "1.0.0"\n', encoding="utf-8"
    )
    manifest = {
        "schema_version": 1,
        "release_name": "Fixture",
        "release_version": "1.0.0",
        "lock_path": "release/lock.json",
        "include": ["pyproject.toml"],
    }
    (root / "release/manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    outside = tmp_path / "outside-lock.json"
    try:
        (root / "release/lock.json").symlink_to(outside)
    except (OSError, NotImplementedError):
        # Environments without symlink privileges still exercise the same
        # containment contract through a traversal manifest value.
        manifest["lock_path"] = "release/../outside-lock.json"
        (root / "release/manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with pytest.raises(ValueError, match="unsafe path|canonical"):
            release_module.load_manifest(root)
        return
    with pytest.raises(ValueError, match="must not be a symlink"):
        release_module.write_lock(root)
    assert not outside.exists()


def test_release_lock_matches_current_artifact():
    report = verify_lock(ROOT)
    assert report["ok"], report
    assert report["file_count"] >= 70


def test_deterministic_clean_package_and_clean_copy_verification(tmp_path):
    from tools.evidence_sidecar import CANONICAL_EVIDENCE_FILES, materialize_evidence

    first = build_package(ROOT, tmp_path / "first.zip")
    second = build_package(ROOT, tmp_path / "second.zip")
    assert _sha256(first) == _sha256(second)
    with zipfile.ZipFile(first) as archive:
        names = archive.namelist()
        assert names == sorted(names)
        assert "release/lock.json" in names
        assert "LICENSE" in names
        assert "release/evidence/README.md" in names
        assert not any(name.startswith("release/evidence/") and name.endswith(".json") for name in names)
        assert not any(".git/" in name or "__pycache__" in name or ".pytest_cache" in name for name in names)
        clean = tmp_path / "clean"
        archive.extractall(clean)
    assert verify_lock(clean)["ok"]
    # The public ZIP must never serve as its own source of release evidence.
    with pytest.raises(FileNotFoundError, match="missing evidence file"):
        materialize_evidence(clean, tmp_path)
    in_audit = os.environ.get("DEVBLUEPRINT_AUDIT_CLEAN_COPY") == "1" or os.environ.get("SAMPLEV3_AUDIT_CLEAN_COPY") == "1"
    missing = [name for name in CANONICAL_EVIDENCE_FILES if not os.path.lexists(ROOT / name)]
    if missing:
        with pytest.raises(FileNotFoundError) as error:
            materialize_evidence(ROOT, clean)
        assert str(error.value) == f"missing evidence file: {ROOT / missing[0]}"
        assert not any(os.path.lexists(clean / name) for name in CANONICAL_EVIDENCE_FILES)
        assert not in_audit, f"formal audit copy lacks evidence: {missing}"
    else:
        assert materialize_evidence(ROOT, clean) == list(CANONICAL_EVIDENCE_FILES)
        for name in CANONICAL_EVIDENCE_FILES:
            assert _sha256(ROOT / name) == _sha256(clean / name)
    if in_audit:
        # The audit is already running every current test module in its
        # extracted release. Keep all package assertions above, without
        # launching the same Host regressions again from that full suite.
        return
    clean_tests = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/test_asset_review.py",
            "tests/test_agent_inventory.py",
            "tests/test_agent_standards.py",
            "tests/test_contracts.py",
            "tests/test_host_smoke.py",
            "tests/test_policy.py",
            "tests/test_public_spec.py",
            "tests/test_skills.py",
            "tests/test_skill_probe_reader.py",
            "tests/test_task_audit.py",
        ],
        cwd=clean,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert clean_tests.returncode == 0, clean_tests.stdout + clean_tests.stderr


def test_release_lock_detects_changed_missing_and_unexpected_files(clean_release):
    clean = clean_release

    readme = clean / "README.md"
    original_readme = readme.read_bytes()
    readme.write_text("tampered", encoding="utf-8")
    assert "README.md" in verify_lock(clean)["changed"]
    readme.write_bytes(original_readme)

    spec = clean / "docs" / "public-spec" / "01-Config.md"
    original_spec = spec.read_bytes()
    spec.unlink()
    assert "docs/public-spec/01-Config.md" in verify_lock(clean)["missing"]
    spec.write_bytes(original_spec)

    unexpected = clean / "docs" / "unexpected.md"
    unexpected.write_text("unexpected", encoding="utf-8")
    assert "docs/unexpected.md" in verify_lock(clean)["unexpected"]


def test_bootstrap_personalizes_without_copying_local_state(tmp_path):
    destination = tmp_path / "derived"
    result = bootstrap(
        ROOT,
        destination,
        project_id="demo-app",
        project_name="DemoApp",
        display_name="Demo App",
    )
    assert result == destination
    profile = json.loads((destination / ".project-profile.json").read_text(encoding="utf-8"))
    assert profile["project_id"] == "demo-app"
    assert profile["project_name"] == "DemoApp"
    assert profile["display_name"] == "Demo App"
    assert (destination / "release" / "base-lock.json").is_file()
    assert not (destination / "release" / "lock.json").exists()
    assert (destination / "docs" / "正式契約-00-索引.md").is_file()
    trace = destination / "docs" / "projects" / "demo-app" / "追溯矩陣.md"
    assert trace.is_file()
    assert "Demo App" in trace.read_text(encoding="utf-8")
    assert not (destination / ".git").exists()
    assert not list(destination.rglob("__pycache__"))
    with pytest.raises(FileExistsError):
        bootstrap(ROOT, destination, project_id="demo-app", project_name="DemoApp", display_name="Demo App")


def test_bootstrap_rejects_destination_inside_source_tree():
    with pytest.raises(ValueError):
        bootstrap(
            ROOT,
            ROOT / "_never_create_devblueprint_test",
            project_id="demo-app",
            project_name="DemoApp",
            display_name="Demo App",
        )


def test_package_rejects_file_drift_after_initial_lock_check(tmp_path, monkeypatch, clean_release):
    clean = clean_release
    original_verify = release_module.verify_lock
    changed = False

    def verify_then_drift(root):
        nonlocal changed
        report = original_verify(root)
        if report["ok"] and not changed:
            (root / "README.md").write_text("changed after initial verification", encoding="utf-8")
            changed = True
        return report

    monkeypatch.setattr(release_module, "verify_lock", verify_then_drift)
    output = tmp_path / "must-not-exist.zip"
    with pytest.raises(ValueError, match="changed during operation"):
        release_module.build_package(clean, output)
    assert not output.exists()


def test_bootstrap_rejects_source_drift_after_initial_lock_check(tmp_path, monkeypatch, clean_release):
    clean = clean_release
    original_collect = bootstrap_module.collect_release_files

    def collect_then_drift(root, manifest):
        files = original_collect(root, manifest)
        (root / "README.md").write_text("changed after initial verification", encoding="utf-8")
        return files

    monkeypatch.setattr(bootstrap_module, "collect_release_files", collect_then_drift)
    destination = tmp_path / "must-not-exist"
    with pytest.raises(ValueError, match="changed during operation"):
        bootstrap_module.bootstrap(
            clean,
            destination,
            project_id="drift-test",
            project_name="DriftTest",
            display_name="Drift Test",
        )
    assert not destination.exists()


def test_bootstrap_rejects_invalid_project_id():
    with pytest.raises(ValueError, match="project_id"):
        bootstrap(
            ROOT,
            ROOT.parent / "must-not-create-invalid-id",
            project_id="../evil",
            project_name="Evil",
            display_name="Evil",
        )


def test_bootstrap_rejects_dangling_destination_alias_before_resolve(tmp_path):
    destination = tmp_path / "dangling-dest"
    missing = tmp_path / "missing-target"
    created_junction = False
    try:
        destination.symlink_to(missing)
    except (OSError, NotImplementedError):
        if os.name != "nt":
            pytest.skip("symlink privileges unavailable")
        # File symlinks need privilege; Windows junctions do not and still
        # preserve dangling alias identity for the lexists() gate.
        missing.mkdir()
        completed = os.system(f'cmd /c mklink /J "{destination}" "{missing}"')
        if completed != 0 or not os.path.lexists(destination):
            pytest.skip("directory junction privileges unavailable")
        missing.rmdir()
        created_junction = True
    try:
        assert not destination.exists()
        assert os.path.lexists(destination)
        with pytest.raises(FileExistsError, match="destination must not already exist"):
            bootstrap(
                ROOT,
                destination,
                project_id="dangling-dest",
                project_name="DanglingDest",
                display_name="Dangling Dest",
            )
        assert os.path.lexists(destination)
        assert not destination.exists()
    finally:
        if created_junction and os.path.lexists(destination):
            # rmdir removes the junction itself, never a substituted target.
            destination.rmdir()


def test_bootstrap_rejects_destination_created_before_publish(tmp_path, monkeypatch):
    """Windows race: destination+sentinel appear before the second verify_lock."""
    destination = tmp_path / "concurrent-product"
    sentinel = destination / "other-owner.txt"
    original_verify = bootstrap_module.verify_lock
    calls = {"count": 0}

    def verify_and_create_destination(root):
        report = original_verify(root)
        calls["count"] += 1
        if calls["count"] == 2:
            destination.mkdir(parents=True, exist_ok=False)
            sentinel.write_text("keep-owner\n", encoding="utf-8", newline="\n")
        return report

    monkeypatch.setattr(bootstrap_module, "verify_lock", verify_and_create_destination)
    with pytest.raises(FileExistsError, match="destination must not already exist"):
        bootstrap(
            ROOT,
            destination,
            project_id="concurrent-product",
            project_name="ConcurrentProduct",
            display_name="Concurrent Product",
        )
    assert sorted(path.name for path in destination.iterdir()) == ["other-owner.txt"]
    assert sentinel.read_text(encoding="utf-8") == "keep-owner\n"
    assert not (destination / ".project-profile.json").exists()
    assert not (destination / "AGENTS.md").exists()


def test_bootstrap_two_targets_stay_isolated(tmp_path):
    first = tmp_path / "target-one"
    second = tmp_path / "target-two"
    bootstrap(ROOT, first, project_id="target-one", project_name="TargetOne", display_name="Target One")
    bootstrap(ROOT, second, project_id="target-two", project_name="TargetTwo", display_name="Target Two")
    marker = first / "OWNED.txt"
    marker.write_text("first-owned\n", encoding="utf-8")
    first_profile = (first / ".project-profile.json").read_bytes()
    second_profile = (second / ".project-profile.json").read_bytes()
    with pytest.raises(FileExistsError):
        bootstrap(ROOT, first, project_id="target-one", project_name="TargetOne", display_name="Target One")
    assert marker.read_text(encoding="utf-8") == "first-owned\n"
    assert (first / ".project-profile.json").read_bytes() == first_profile
    assert (second / ".project-profile.json").read_bytes() == second_profile
    assert json.loads(second_profile)["project_id"] == "target-two"
    assert not (second / "OWNED.txt").exists()


def test_generated_profile_matches_closed_schema(tmp_path):
    from tools.profile import validate_profile

    destination = tmp_path / "schema-check"
    bootstrap(
        ROOT,
        destination,
        project_id="schema-check",
        project_name="SchemaCheck",
        display_name="Schema Check",
    )
    profile = json.loads((destination / ".project-profile.json").read_text(encoding="utf-8"))
    validate_profile(profile, require_project_id=True)
    assert profile["project_id"] == "schema-check"


def test_default_package_never_replaces_a_competing_output(tmp_path, monkeypatch, clean_release):
    output = tmp_path / "incoming.zip"
    original = release_module.read_locked_release_file

    def produce(*args, **kwargs):
        if not output.exists():
            output.write_bytes(b"peer")
        return original(*args, **kwargs)

    monkeypatch.setattr(release_module, "read_locked_release_file", produce)
    with pytest.raises(FileExistsError):
        build_package(clean_release, output)
    assert output.read_bytes() == b"peer"
    assert not list(tmp_path.glob(".incoming.zip.*.tmp"))
