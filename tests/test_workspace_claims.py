from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
from threading import Barrier, Lock

import pytest

from tools import workspace


def git(root, *args):
    return subprocess.check_output([
        "git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", f"core.hooksPath={root.parent / 'empty'}", *args,
    ], cwd=root, stderr=subprocess.STDOUT, timeout=30).strip()


@pytest.fixture
def trees(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    base = tmp_path / "base"
    base.mkdir()
    git(base, "init", "-q", "-b", "main")
    (base / "shared.txt").write_bytes(b"original\n")
    git(base, "add", "shared.txt")
    git(base, "commit", "-qm", "base")
    left, right = tmp_path / "left", tmp_path / "right"
    for root in left, right:
        git(base, "worktree", "add", "-q", "-b", root.name, str(root))
    return base, left, right


def test_same_demand_concurrent_writes_merge_only_in_the_integration_tree(trees):
    base, left, right = trees
    held = set()
    lock, both = Lock(), Barrier(2, timeout=30)

    def work(root):
        with lock:
            plan = workspace.plan_claim(root, "feature", ["shared.txt"], held=held)
            assert plan.ready == ("shared.txt",) and not plan.waiting
            held.update(plan.writes)
        both.wait()
        (root / "shared.txt").write_text(root.name + "\n", encoding="utf-8")
        git(root, "commit", "-qam", root.name)
        return git(root, "rev-parse", "HEAD")

    with ThreadPoolExecutor(2) as pool:
        commits = list(pool.map(work, (left, right)))
    git(base, "merge", "--ff-only", "left")
    with pytest.raises(subprocess.CalledProcessError):
        git(base, "merge", "--no-edit", "right")
    assert git(base, "ls-files", "-u", "--", "shared.txt")
    for root, commit in zip((left, right), commits):
        assert git(root, "rev-parse", "HEAD") == commit
        assert (root / "shared.txt").read_text() == root.name + "\n"
        assert not git(root, "status", "--porcelain")


def test_partial_is_explicit_and_never_bypasses_a_shared_key(trees):
    _, left, right = trees
    held = workspace.plan_claim(left, "feature", ["shared.txt"], shared=["db/customers"]).writes
    files = ("shared.txt", "new.txt")
    assert workspace.plan_claim(left, "other", files, held=held).waiting == files
    part = workspace.plan_claim(left, "other", files, held=held, allow_partial=True)
    assert part.ready == ("new.txt",) and part.waiting == ("shared.txt",)
    assert part.writes == workspace.plan_claim(left, "other", ["new.txt"]).writes
    assert not workspace.plan_claim(left, "other", ["SHARED.TXT"], held=held, allow_partial=True).writes
    assert not workspace.plan_claim(left, "feature", ["new.txt"], held=held, allow_partial=True).writes
    blocked = workspace.plan_claim(right, "feature", files, shared=["db/customers"],
                                   held=held, allow_partial=True)
    assert not blocked.writes and blocked.waiting == files
    assert workspace.plan_claim(right, "feature", files, held=held).ready == files


def test_rejects_ambiguous_targets_and_misdirected_git(trees, tmp_path, monkeypatch):
    _, root, _ = trees
    for name in ("../escape", "/absolute", "C:/other", "bad\\path", "a//b", "a/./b",
                 ".GIT/config", "shared.txt:alias", "shared.txt.", "shared.txt/child", "NUL .txt"):
        with pytest.raises(ValueError):
            workspace.plan_claim(root, "task", [name])
    with pytest.raises(ValueError):
        workspace.plan_claim(root, "task", ["shared.txt", "SHARED.TXT"])
    (root / "src").mkdir()
    assert workspace.plan_claim(root, "task", ["src/new.py"]).ready == ("src/new.py",)
    with pytest.raises(ValueError):
        workspace.plan_claim(root / "src", "task", ["new.py"])
    external = tmp_path / "external"
    external.mkdir()
    outside = external / "outside"
    outside.write_bytes(b"private")
    (root / "alias").hardlink_to(outside)
    with pytest.raises(ValueError):
        workspace.plan_claim(root, "task", ["alias"])
    if os.name == "nt":
        subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(root / "linked"), str(external)],
                       cwd=root, check=True, capture_output=True)
    else:
        (root / "linked").symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError):
        workspace.plan_claim(root, "task", ["linked/outside"])
    monkeypatch.setenv("GIT_DIR", str(trees[0] / ".git"))
    with pytest.raises(ValueError):
        workspace.plan_claim(root, "task", ["file"])
