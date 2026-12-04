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
