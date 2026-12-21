"""Preserve the release while exposing one Skill source to dual readers."""

import pytest

from tools.bootstrap import bootstrap
from tools.host_smoke import SKILL_NAMES, discovery_problems
from tools.release import collect_release_files, write_lock
from tools.upgrade import plan_upgrade


def test_shared_skill_layout_avoids_mirror_collision_and_remains_upgradeable(tmp_path, monkeypatch, clean_release):
    source = clean_release
    destination = tmp_path / "new"
    kwargs = dict(project_id="river", project_name="River", display_name="River")
    bootstrap(source, destination, **kwargs)
    entries = [{"name": f.parent.name, "source": f.relative_to(destination).as_posix()}
               for surface in (".agents", ".cursor")
               for f in (destination / surface / "skills").glob("*/SKILL.md")]
    assert len(entries) == len(SKILL_NAMES)
    for host in ("codex", "cursor"):
        assert discovery_problems(host, ["AGENTS.md"], entries, root=destination) == []
    assert not (destination / ".cursor/skills").exists()
    assert (destination / ".cursor/standards/agent-behavior-cases.json").is_file()
    assert (destination / "release/base-lock.json").read_bytes() == (source / "release/lock.json").read_bytes()
    assert not plan_upgrade(source, destination, skill_layout="shared")["conflict"]
    legacy = tmp_path / "legacy"
    bootstrap(source, legacy, skill_layout="mirrored", **kwargs)
    mirrors = [f".cursor/skills/{name}/SKILL.md" for name in SKILL_NAMES]
    for name in mirrors:
        assert (legacy / name).read_bytes() == (source / (name + ".in")).read_bytes()
    assert not list(legacy.rglob("SKILL.md.in"))
    assert (legacy / "release/base-lock.json").read_bytes() == (source / "release/lock.json").read_bytes()
    assert not plan_upgrade(source, legacy, skill_layout="mirrored")["conflict"]
    assert plan_upgrade(source, legacy)["conflict"] == sorted(mirrors)
    with monkeypatch.context() as patch:
        patch.setattr("tools.bootstrap.collect_release_files", lambda root, manifest: [
            p for p in collect_release_files(root, manifest) if p.name != "SKILL.md.in"
        ])
        with pytest.raises(ValueError, match="Missing release files"):
            bootstrap(source, tmp_path / "incomplete", skill_layout="mirrored", **kwargs)
        assert not (tmp_path / "incomplete").exists()
    mirror = source / ".cursor/skills/implementation-quality/SKILL.md.in"
    mirror.write_bytes(b"drift")
    write_lock(source)
    for layout in ("shared", "mirrored"):
        with pytest.raises(ValueError, match="mirror"):
            bootstrap(source, tmp_path / "other", skill_layout=layout, **kwargs)
        assert not (tmp_path / "other").exists()
