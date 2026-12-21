"""The coordinator compares real launch inputs, never a host's self-reported verdict."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tools.launch_parity import LaunchParity


HOSTS = ("first", "second")
CASE = "compound"
PRIVATE = "private-user-instruction"


def launch(state, host=HOSTS[0], case=CASE, **overrides):
    inputs = dict(
        command=[host, "--model", "auto", PRIVATE], cwd=Path(__file__).parent,
        version="release-1", model="auto", case_digest="pinned-case",
        executable={"available": True, "delegates": {"runtime": {"size": 14}}},
        workspace="files", git="refs", timeout=180,
    )
    state.check(host, case, **(inputs | overrides))


def test_parallel_hosts_need_two_distinct_phases_and_no_stored_prompts():
    state = LaunchParity(HOSTS, CASE)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda host: launch(state, host), HOSTS))
        assert not state.summary()["complete"]
        state.begin_record()
        list(pool.map(lambda host: launch(state, host), reversed(HOSTS)))
    state.assert_complete()
    assert state.summary() == dict(required=2, preflight=2, matched=2, complete=True, failed=False)
    assert PRIVATE not in repr(vars(state))
    assert str(Path(__file__).parent) not in repr(vars(state))
    with pytest.raises(RuntimeError):
        launch(state)
    assert state.summary()["failed"] and not state.summary()["complete"]


@pytest.mark.parametrize("change", [
    dict(command=["first", "--model", "auto " + PRIVATE]),
    dict(command=["first", "--model", "auto", PRIVATE + " "]),
    dict(cwd=Path(__file__).parent.parent), dict(version="release-2"), dict(model="other"),
    dict(case_digest="new"), dict(executable={"available": True}), dict(workspace="modified"),
    dict(git="other"), dict(timeout=179), dict(case="other"), dict(host="other"),
])
def test_changed_launch_is_sticky_and_redacted(change):
    state = LaunchParity([HOSTS[0]], CASE)
    launch(state)
    state.begin_record()
    with pytest.raises(RuntimeError) as error:
        launch(state, **change)
    assert PRIVATE not in str(error.value)
    assert str(Path(__file__).parent) not in str(error.value)
    with pytest.raises(RuntimeError):
        launch(state)
    with pytest.raises(RuntimeError):
        state.assert_complete()
    assert state.summary() == dict(required=1, preflight=1, matched=0, complete=False, failed=True)


def test_snapshot_is_bound_to_values_at_launch_not_later_mutations():
    state = LaunchParity([HOSTS[0]], CASE)
    attestation = {"delegates": {"runtime": {"size": 14}}, "available": True}
    launch(state, executable=attestation)
    attestation["delegates"]["runtime"]["size"] = 15
    state.begin_record()
    launch(state)
    state.assert_complete()


def test_no_missing_or_duplicate_dispatch_can_start_or_finish_capture():
    state = LaunchParity(HOSTS, CASE)
    launch(state)
    with pytest.raises(RuntimeError):
        state.begin_record()
    with pytest.raises(RuntimeError):
        launch(state, HOSTS[1])
    state = LaunchParity(HOSTS, CASE)
    launch(state)
    launch(state, HOSTS[1])
    state.begin_record()
    launch(state)
    with pytest.raises(RuntimeError):
        state.assert_complete()
    with pytest.raises(RuntimeError):
        launch(state, HOSTS[1])


def test_a_racing_duplicate_poisons_the_attempt():
    state = LaunchParity(HOSTS, CASE)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(launch, state) for _ in range(2)]
    assert sum(isinstance(future.exception(), RuntimeError) for future in futures) == 1
    assert state.summary()["failed"]
    with pytest.raises(RuntimeError):
        state.begin_record()


@pytest.mark.parametrize("bad", [
    dict(command=[]), dict(command=[1]), dict(cwd=Path("relative")),
    dict(executable={"available": False}), dict(executable={"available": True, "x": object()}),
    dict(version=""), dict(model=" "), dict(case_digest=""), dict(workspace=""),
    dict(git=None), dict(timeout=True),
])
def test_incomplete_reference_cannot_authorize_a_second_launch(bad):
    state = LaunchParity(HOSTS, CASE)
    with pytest.raises(RuntimeError):
        launch(state, **bad)
    assert state.summary()["failed"]


@pytest.mark.parametrize("hosts", [(), ("one", "one"), ("",), "first"])
def test_invalid_host_inventory_is_never_vacuously_complete(hosts):
    with pytest.raises(ValueError):
        LaunchParity(hosts, CASE)
