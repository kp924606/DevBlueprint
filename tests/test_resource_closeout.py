import subprocess
import sys
from dataclasses import replace

import pytest

from tools.resource_closeout import (
    CloseoutError,
    Inventory,
    ResourceRef,
    ResourceScope,
    reconcile_resources,
    run_with_closeout,
)


SCOPE = ResourceScope("report-team", "report-41", "local-workspace")
FIRST = ResourceRef("artifact", "first")
SECOND = ResourceRef("lease", "second")


@pytest.mark.parametrize(
    "owner, run, directory, kind, identity",
    [
        ("reviewer", "handoff-51", "handoff", "draft", "report.txt"),
        ("indexer", "materialize-7", "payload", "cache", "summary.json"),
    ],
)
def test_success_cleans_generated_files_and_retry_is_a_noop(
    tmp_path, owner, run, directory, kind, identity
):
    configured_dir = tmp_path / directory
    configured_dir.mkdir()
    shared_dir = tmp_path / "shared"
    shared_dir.mkdir()
    shared_file = shared_dir / identity
    shared_file.write_text("keep", encoding="utf-8")
    ref = ResourceRef(kind, identity)
    scope = ResourceScope(owner, run, str(configured_dir))
    released = []

    def work():
        (configured_dir / ref.identity).write_text("candidate", encoding="utf-8")
        return 0

    def observe(owned):
        directory = configured_dir if owned == scope else shared_dir
        files = tuple(ResourceRef(ref.kind, entry.name) for entry in directory.iterdir())
        return Inventory(owned, files, True)

    def release(owned, resource):
        assert owned == scope and resource == ref
        (configured_dir / resource.identity).unlink()
        released.append(resource)

    def closeout():
        return reconcile_resources(scope, (ref,), observe=observe, release=release)

    assert run_with_closeout(work, closeout) == (0, Inventory(scope, (), True))
    assert closeout().resources == ()
    assert list(configured_dir.iterdir()) == []
    assert shared_file.read_text(encoding="utf-8") == "keep"
    assert released == [ref]


def test_nonzero_work_result_releases_the_original_process():
    helper = subprocess.Popen(
        [sys.executable, "-B", "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE
    )
    ref = ResourceRef("process", str(helper.pid))
    scope = ResourceScope("integration", "validation-16", "local-process-table")
    assert helper.stdin is not None

    def observe(owned):
        return Inventory(owned, (ref,) if helper.poll() is None else (), True)

    def release(owned, resource):
        assert owned == scope and resource == ref
        helper.stdin.close()
        helper.wait(timeout=5)

    def work():
        assert helper.poll() is None
        return subprocess.run([sys.executable, "-B", "-c", "raise SystemExit(17)"]).returncode

    def closeout():
        return reconcile_resources(scope, [ref], observe=observe, release=release)

    try:
        assert run_with_closeout(work, closeout) == (17, Inventory(scope, (), True))
        assert helper.returncode == 0
    finally:
        if helper.poll() is None:
            helper.kill()
            helper.wait(timeout=5)
        helper.stdin.close()


@pytest.mark.parametrize(
    "observation",
    [
        None,
        Inventory(replace(SCOPE, owner="another-owner"), (FIRST,), True),
        Inventory(replace(SCOPE, run="another-run"), (FIRST,), True),
        Inventory(replace(SCOPE, endpoint="another-endpoint"), (FIRST,), True),
        Inventory(SCOPE, (), False),
        Inventory(SCOPE, (FIRST, FIRST), True),
        Inventory(SCOPE, (FIRST, SECOND), True),
    ],
)
def test_unproven_inventory_cannot_authorize_mutation(observation):
    releases = []
    with pytest.raises(CloseoutError):
        reconcile_resources(
            SCOPE, [FIRST], observe=lambda _: observation, release=lambda *args: releases.append(args)
        )
    assert releases == []


@pytest.mark.parametrize("after", [(FIRST, SECOND), (), (SECOND, ResourceRef("artifact", "new"))])
def test_a_release_must_remove_exactly_the_requested_identity(after):
    snapshots = iter((Inventory(SCOPE, (FIRST, SECOND), True), Inventory(SCOPE, after, True)))
    released = []

    with pytest.raises(CloseoutError):
        reconcile_resources(
            SCOPE, [FIRST, SECOND], observe=lambda _: next(snapshots),
            release=lambda _, resource: released.append(resource),
        )
    assert released == [FIRST]


def test_partial_cleanup_retries_only_the_remaining_identity():
    remaining = {FIRST, SECOND}
    released = []

    def observe(scope):
        return Inventory(scope, tuple(remaining), True)

    def release(_, resource):
        if resource == SECOND and len(released) == 1:
            released.append("interrupted")
            raise RuntimeError("release interrupted")
        remaining.remove(resource)
        released.append(resource)

    with pytest.raises(RuntimeError, match="release interrupted"):
        reconcile_resources(SCOPE, [FIRST, SECOND], observe=observe, release=release)
    assert reconcile_resources(SCOPE, [FIRST, SECOND], observe=observe, release=release).resources == ()
    assert released == [FIRST, "interrupted", SECOND]


def test_interrupted_closeout_preserves_neighbor(tmp_path):
    directory = tmp_path / "owned"
    directory.mkdir()
    neighbor = tmp_path / "same-name"
    neighbor.write_bytes(b"preserve")
    first, second = ResourceRef("file", "same-name"), ResourceRef("file", "other")
    for ref in (first, second):
        (directory / ref.identity).touch()
    scope = ResourceScope("maintainer", "resume-1", str(directory))

    def observe(owned):
        assert owned == scope
        return Inventory(owned, tuple(ResourceRef("file", item.name) for item in directory.iterdir()), True)

    def release(owned, ref):
        assert owned == scope
        (directory / ref.identity).unlink()
        if ref == first:
            raise KeyboardInterrupt()

    def close():
        return reconcile_resources(scope, [first, second], observe=observe, release=release)

    with pytest.raises(KeyboardInterrupt):
        close()
    assert observe(scope).resources == (second,)
    assert close() == Inventory(scope, (), True)
    assert neighbor.read_bytes() == b"preserve"


@pytest.mark.parametrize("failure", [ValueError("work failed"), KeyboardInterrupt()])
def test_raised_work_reuses_the_same_closeout_path(failure):
    closed = []

    def work():
        raise failure

    with pytest.raises(type(failure)) as error:
        run_with_closeout(work, lambda: closed.append(True))
    assert closed == [True]
    assert error.value is failure


def test_closeout_failure_keeps_the_original_work_exception_as_cause():
    failure = ValueError("work failed")
    closeout_failure = CloseoutError("cleanup failed")

    def work():
        raise failure

    def closeout():
        raise closeout_failure

    with pytest.raises(CloseoutError) as error:
        run_with_closeout(work, closeout)
    assert error.value is closeout_failure
    assert error.value.__cause__ is failure


def test_reservation_is_last_and_lost_reply_needs_the_original_receipt():
    from tools.resource_closeout import ReleaseReceipt

    slot = ResourceRef("capacity", "allocation-9")
    live = [slot, FIRST]
    calls = []
    receipt = None

    def release(scope, resource):
        nonlocal receipt
        calls.append(resource)
        live.remove(resource)
        if resource == slot:
            receipt = ReleaseReceipt(scope, slot, "released")
            raise TimeoutError("lost reply")

    def finish(order):
        return reconcile_resources(
            SCOPE, order, observe=lambda scope: Inventory(scope, tuple(live), True),
            release=release, reservation=slot, read_receipt=lambda scope, ref: receipt,
        )

    with pytest.raises(CloseoutError):
        finish([slot, FIRST])
    assert not calls
    with pytest.raises(TimeoutError):
        finish([FIRST, slot])
    assert finish([FIRST, slot]).resources == ()
    assert calls == [FIRST, slot]

    for receipt in (None, ReleaseReceipt(SCOPE, slot, "pending"),
                    ReleaseReceipt(SCOPE, slot, "resumed"), ReleaseReceipt(SCOPE, FIRST, "released"),
                    ReleaseReceipt(replace(SCOPE, run="another"), slot, "released")):
        with pytest.raises(CloseoutError):
            finish([FIRST, slot])
    assert calls == [FIRST, slot]


def test_unbound_reservation_requires_authoritative_discovery():
    from tools.resource_closeout import ReleaseReceipt

    live = [SECOND]
    released = []

    def free(scope, ref):
        released.append(ref)
        live.remove(ref)

    def close(complete, read):
        return reconcile_resources(
            SCOPE, [SECOND], observe=lambda s: Inventory(s, tuple(live), complete),
            release=free, reservation=SECOND, read_receipt=read,
        )

    def receipt(scope, ref):
        assert not live
        return ReleaseReceipt(scope, ref, "released")

    for known, read in ((True, None), (False, receipt)):
        with pytest.raises(CloseoutError):
            close(known, read)
        assert not released
    assert close(True, receipt).resources == ()
    assert released == [SECOND]


def test_missing_slot_cannot_authorize_cleanup_of_a_restarted_service():
    with pytest.raises(CloseoutError, match="Reservation missing"):
        reconcile_resources(
            SCOPE, (FIRST, SECOND), observe=lambda s: Inventory(s, (FIRST,), True),
            release=lambda *args: pytest.fail("unexpected write"),
            reservation=SECOND, read_receipt=lambda *args: None,
        )
