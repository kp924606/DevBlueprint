"""Exercise the publisher's real Git index and checkout filters."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tools import release


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def source(tmp_path: Path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "core.autocrlf", "true")
    (tmp_path / ".gitattributes").write_bytes(b"* text=auto eol=lf\n*.bin binary\n")
    (tmp_path / "pyproject.toml").write_bytes(b'[project]\nversion = "1"\n')
    (tmp_path / "release").mkdir()
    manifest = dict(schema_version=1, release_name="demo", release_version="1",
                    lock_path="release/lock.json",
                    include=[".gitattributes", "pyproject.toml", "release/manifest.json", "docs"])
    (tmp_path / "release/manifest.json").write_bytes(json.dumps(manifest).encode())
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/guide ä.md").write_bytes(b"baseline\n")
    (tmp_path / "docs/raw.bin").write_bytes(b"a\r\nb")
    release.write_lock(tmp_path)
    git(tmp_path, "add", ".")
    return tmp_path


def test_git_refuses_an_unportable_lock_before_replacing_it(source):
    previous = (source / "release/lock.json").read_bytes()
    (source / "docs/guide ä.md").write_bytes(b"new\r\n")
    with pytest.raises(ValueError, match="line ending"):
        release.write_lock(source)
    assert (source / "release/lock.json").read_bytes() == previous


def test_git_index_matches_locked_bytes_including_new_files_and_lock(source):
    assert release.verify_index(source) == []
    (source / "docs/guide ä.md").write_bytes(b"new\n")
    (source / "docs/extra.md").write_bytes(b"two\n")
    release.write_lock(source)
    assert release.verify_lock(source)["ok"]
    assert release.verify_index(source) == ["docs/extra.md", "docs/guide ä.md", "release/lock.json"]
    git(source, "add", ".")
    assert release.verify_index(source) == []
    (source / "docs/guide ä.md").write_bytes(b"unstaged\n")
    assert release.verify_index(source) == ["docs/guide ä.md"]
