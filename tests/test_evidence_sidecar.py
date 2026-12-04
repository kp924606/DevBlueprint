import os
from pathlib import Path

import pytest

from tools.evidence_sidecar import CANONICAL_EVIDENCE_FILES, materialize_evidence


def _seed_sidecar(root: Path) -> None:
    for relative in CANONICAL_EVIDENCE_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'{{"path":"{relative}"}}\n', encoding="utf-8", newline="\n")


def _make_dir_alias(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if os.name != "nt":
        pytest.skip("directory alias privileges unavailable")
    completed = os.system(f'cmd /c mklink /J "{link}" "{target}"')
    if completed != 0 or not link.exists():
        pytest.skip("directory junction privileges unavailable")


def _make_dangling_dir_alias(link: Path, target: Path) -> None:
    """Create a directory alias whose target is then removed (exists() false)."""
    target.mkdir(parents=True, exist_ok=True)
    _make_dir_alias(link, target)
    # Remove only the target directory contents/path; keep the alias itself.
    for child in target.iterdir():
        if child.is_file():
            child.unlink()
        else:
            child.rmdir()
    target.rmdir()
    assert os.path.lexists(link)
    assert not link.exists()


def test_materialize_rejects_dangling_destination_alias_without_writing(tmp_path: Path):
    """Dangling destination alias must be rejected before any of the four files write."""
    from tools.evidence_sidecar import _is_link

    sidecar = tmp_path / "sidecar"
    destination = tmp_path / "dest"
    _seed_sidecar(sidecar)
    destination.mkdir()
    (destination / "release").mkdir()
    evidence_alias = destination / "release" / "evidence"
    missing_target = tmp_path / "missing-evidence-target"
    _make_dangling_dir_alias(evidence_alias, missing_target)
    assert os.path.lexists(evidence_alias)
    assert not evidence_alias.exists()
    before = {
        path.relative_to(destination).as_posix(): (
            path.read_bytes() if path.is_file() and not path.is_symlink() else None
        )
        for path in destination.rglob("*")
        if path != evidence_alias
    }
    try:
        with pytest.raises(ValueError, match="alias"):
            materialize_evidence(sidecar, destination)
        # Full original quartet must remain unwritten.
        for relative in CANONICAL_EVIDENCE_FILES:
            written = destination / relative
            assert not written.exists()
            assert not os.path.lexists(written)
        # Destination alias still present and not replaced by a regular directory.
        assert os.path.lexists(evidence_alias)
        assert not evidence_alias.exists()
        assert _is_link(evidence_alias)
        assert {
            path.relative_to(destination).as_posix(): (
                path.read_bytes() if path.is_file() and not path.is_symlink() else None
            )
            for path in destination.rglob("*")
            if path != evidence_alias
        } == before
    finally:
        if os.path.lexists(evidence_alias):
            if evidence_alias.is_symlink():
                evidence_alias.unlink()
            else:
                evidence_alias.rmdir()


def test_materialize_rejects_destination_ancestor_alias(tmp_path: Path):
    sidecar = tmp_path / "sidecar"
    destination = tmp_path / "dest"
    _seed_sidecar(sidecar)
    destination.mkdir()
    real_parent = destination / "release"
    real_parent.mkdir()
    alias_parent = destination / "alias-parent"
    alias_parent.mkdir()
    _make_dir_alias(real_parent / "evidence", alias_parent)
    before = {
        path.relative_to(destination).as_posix(): path.read_bytes() if path.is_file() and not path.is_symlink() else None
        for path in destination.rglob("*")
    }
    with pytest.raises(ValueError, match="alias"):
        materialize_evidence(sidecar, destination)
    after_files = [path for path in destination.rglob("*.json") if path.is_file()]
    assert after_files == []
    assert {
        path.relative_to(destination).as_posix(): path.read_bytes() if path.is_file() and not path.is_symlink() else None
        for path in destination.rglob("*")
    } == before


def test_missing_sidecar_source_leaves_destination_untouched(tmp_path: Path):
    sidecar = tmp_path / "sidecar"
    destination = tmp_path / "dest"
    _seed_sidecar(sidecar)
    (sidecar / CANONICAL_EVIDENCE_FILES[0]).unlink()
    marker = destination / "keep.txt"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("keep\n", encoding="utf-8", newline="\n")
    with pytest.raises(FileNotFoundError):
        materialize_evidence(sidecar, destination)
    assert list(destination.rglob("*")) == [marker]
    assert marker.read_text(encoding="utf-8") == "keep\n"


def test_materialize_writes_all_canonical_regular_files(tmp_path: Path):
    sidecar = tmp_path / "sidecar"
    destination = tmp_path / "dest"
    destination.mkdir()
    _seed_sidecar(sidecar)
    copied = materialize_evidence(sidecar, destination)
    assert copied == list(CANONICAL_EVIDENCE_FILES)
    for relative in CANONICAL_EVIDENCE_FILES:
        path = destination / relative
        assert path.is_file()
        assert not path.is_symlink()
        assert f'"{relative}"' in path.read_text(encoding="utf-8")


def test_materialize_rolls_back_if_later_replace_fails(tmp_path: Path, monkeypatch):
    from tools import evidence_sidecar as module

    sidecar = tmp_path / "sidecar"
    destination = tmp_path / "dest"
    destination.mkdir()
    _seed_sidecar(sidecar)
    materialize_evidence(sidecar, destination)
    original = {
        relative: (destination / relative).read_bytes() for relative in CANONICAL_EVIDENCE_FILES
    }
    for relative in CANONICAL_EVIDENCE_FILES:
        (sidecar / relative).write_text(f'{{"path":"{relative}","v":2}}\n', encoding="utf-8", newline="\n")
    calls = {"count": 0}
    real_replace = os.replace

    def flaky_replace(src, dst):
        calls["count"] += 1
        if calls["count"] == 3:
            raise OSError("simulated replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(module.os, "replace", flaky_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        materialize_evidence(sidecar, destination)
    for relative, payload in original.items():
        assert (destination / relative).read_bytes() == payload


def test_prepare_root_rejects_aliased_root_before_resolve(tmp_path: Path):
    from tools.evidence_sidecar import _prepare_root

    real = tmp_path / "real-root"
    real.mkdir()
    alias = tmp_path / "alias-root"
    try:
        alias.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        if os.name != "nt":
            pytest.skip("directory alias privileges unavailable")
        completed = os.system(f'cmd /c mklink /J "{alias}" "{real}"')
        if completed != 0:
            pytest.skip("directory junction privileges unavailable")
    with pytest.raises(ValueError, match="alias"):
        _prepare_root(alias, field="source")
