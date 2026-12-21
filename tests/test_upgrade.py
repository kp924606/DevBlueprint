"""Check adoption against independent old, product and incoming file trees."""

import json
import shutil

import pytest

from tools.release import write_lock


@pytest.fixture
def trees(tmp_path):
    source, product = tmp_path / "source", tmp_path / "product"
    (source / "release").mkdir(parents=True)
    (source / "docs").mkdir()
    (source / "pyproject.toml").write_bytes(b'[project]\nversion="1"\n')
    manifest = dict(schema_version=1, release_name="orchard", release_version="1",
                    lock_path="release/lock.json", include=["docs", "release/manifest.json"])
    (source / "release/manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name in ("kept", "local", "gone", "old", "merged", "both", "missing"):
        (source / "docs" / name).write_bytes(b"old")
    write_lock(source)
    shutil.copytree(source, product)
    (product / "release/lock.json").rename(product / "release/base-lock.json")
    return source, product


def test_upgrade_classifies_local_edits_and_removals_without_writing(trees):
    from tools.upgrade import plan_upgrade

    source, product = trees
    for name in ("old", "gone"):
        (source / "docs" / name).unlink()
    for name in ("add", "both", "collision", "merged", "missing"):
        (source / "docs" / name).write_bytes(b"incoming")
    for name in ("local", "gone", "both", "collision"):
        (product / "docs" / name).write_bytes(b"edited")
    (product / "docs/missing").unlink()
    write_lock(source)

    def snapshot():
        return {p: p.read_bytes() for root in trees for p in root.rglob("*") if p.is_file()}

    before = snapshot()
    assert plan_upgrade(source, product) == {
        "add": ["docs/add"],
        "unchanged": ["docs/kept", "release/manifest.json"],
        "local_only": ["docs/local"],
        "review": ["docs/merged"],
        "conflict": ["docs/both", "docs/collision", "docs/gone", "docs/missing"],
        "remove": ["docs/old"],
    }
    assert before == snapshot()


@pytest.mark.parametrize("path", [
    "../keys", "/other", ".git/HEAD", "C:/db", "docs/../.env", "docs/kept.",
    "absent/.git/HEAD", "absent/aux.txt",
])
def test_upgrade_rejects_untrusted_paths(trees, path):
    from tools.upgrade import plan_upgrade

    lock = trees[1] / "release/base-lock.json"
    data = json.loads(lock.read_bytes())
    data["files"][path] = "a" * 64
    lock.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        plan_upgrade(*trees)


def test_upgrade_requires_verified_release(trees):
    from tools.upgrade import plan_upgrade

    (trees[0] / "docs/kept").write_bytes(b"drift")
    with pytest.raises(ValueError):
        plan_upgrade(*trees)


@pytest.mark.parametrize("old_copy", [b"old", b"divergent historical mirror"])
def test_legacy_mirror_projects_onto_existing_product_without_overwriting(trees, old_copy):
    from tools.bootstrap import installation_sources
    from tools.upgrade import plan_upgrade

    source, product = trees
    canonical = ".agents/skills/ship/SKILL.md"
    active = ".cursor/skills/ship/SKILL.md"
    template = active + ".in"
    manifest = source / "release/manifest.json"
    data = json.loads(manifest.read_bytes())
    data["include"].extend([".agents", ".cursor"])
    manifest.write_text(json.dumps(data), encoding="utf-8")
    for name in (canonical, active):
        for root in trees:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(old_copy if name == active else b"old")
    write_lock(source)
    shutil.copyfile(source / "release/lock.json", product / "release/base-lock.json")
    (source / active).rename(source / template)
    for name in (canonical, template):
        (source / name).write_bytes(b"new")
    write_lock(source)
    raw = json.loads((source / "release/lock.json").read_bytes())["files"]
    assert installation_sources(raw, "mirrored")[active] == template
    assert plan_upgrade(source, product, skill_layout="mirrored")["review"] == [canonical, active]
    assert plan_upgrade(source, product)["conflict"] == [active]
    assert (product / active).read_bytes() == old_copy
    if old_copy != b"old":
        with pytest.raises(ValueError, match="mirror"):
            installation_sources(json.loads((product / "release/base-lock.json").read_bytes())["files"], "mirrored")
    (product / active).write_bytes(b"custom")
    assert plan_upgrade(source, product, skill_layout="mirrored")["conflict"] == [active]
    assert (product / active).read_bytes() == b"custom"


@pytest.mark.parametrize("layout", ["shared", "mirrored"])
def test_reject_ambiguous_or_unmatched_mirror_paths(layout):
    from tools.bootstrap import installation_sources

    canonical = ".agents/skills/ship/SKILL.md"
    active = ".cursor/skills/ship/SKILL.md"
    template = active + ".in"
    for files in (
        {canonical: "a", active: "a", template: "a"},
        {canonical: "a", template: "b"},
        {template: "a"},
        {canonical: "a", template.upper(): "a"},
        {canonical: "a", ".cursor/skills/../SKILL.md.in": "a"},
        {".agents/skills/.git/SKILL.md": "a", ".cursor/skills/.git/SKILL.md.in": "a"},
    ):
        with pytest.raises(ValueError):
            installation_sources(files, layout)


def test_upgrade_rejects_linked_files(trees):
    from tools.upgrade import plan_upgrade

    guide = trees[1] / "docs/kept"
    guide.unlink()
    try:
        guide.symlink_to(trees[0] / "docs/kept")
    except OSError:
        # Some Windows hosts disallow symlinks. Exercise an intervening file instead.
        (trees[0] / "docs/local").unlink()
        (trees[0] / "docs/local").mkdir()
        (trees[0] / "docs/local/new").write_bytes(b"new")
        write_lock(trees[0])
    with pytest.raises(ValueError):
        plan_upgrade(*trees)
