"""Reuse immutable release input and give each fault test its own real checkout."""

from io import BytesIO
from pathlib import Path
import zipfile

import pytest

from tools.release import build_package


@pytest.fixture(scope="session")
def release_archive(tmp_path_factory):
    destination = tmp_path_factory.mktemp("release-source") / "base.zip"
    return build_package(Path(__file__).resolve().parents[1], destination).read_bytes()


@pytest.fixture
def clean_release(tmp_path, release_archive):
    source = tmp_path / "source"
    with zipfile.ZipFile(BytesIO(release_archive)) as archive:
        archive.extractall(source)
    return source
