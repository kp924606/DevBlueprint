"""Borrow a compatible live resource without starting or stopping its owner."""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import TypeVar


@dataclass(frozen=True)
class LiveRun:
    """A trusted probe binds endpoint, instance, and verified clean revision."""

    endpoint: str
    run_id: str
    revision: str | None
    healthy: bool


T = TypeVar("T")


def read_existing(
    endpoints: Iterable[str], *,
    lease: Callable[[str], AbstractContextManager[bool]],
    inspect: Callable[[str], LiveRun | None],
    revision: str | None = None,
    read: Callable[[LiveRun], T] | None = None,
) -> T | str:
    """Try available readers in order. Without a read, return only a healthy run ID.

    The host authorizes each reader, shares its read lock and charges its own
    cost. Yield False from the lease for a busy endpoint. Return None from
    inspection for an unavailable instance. Never replay an operation.
    """
    if (read is None) != (revision is None) or (
        read is not None and (not callable(read) or not isinstance(revision, str) or not revision.strip())
    ):
        raise ValueError("A read requires a pinned revision and a read-only operation")
    for name in endpoints:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Expected an endpoint identity")
        with lease(name) as granted:
            if granted is not True:
                continue
            run = inspect(name)
            if (not isinstance(run, LiveRun) or run.endpoint != name or run.healthy is not True
                    or not isinstance(run.run_id, str) or not run.run_id.strip()
                    or revision is not None and run.revision != revision):
                continue
            result = run.run_id if read is None else read(run)
            after = inspect(name)
            if after != run or after.healthy is not True:
                raise RuntimeError("Shared instance changed during use")
            return result
        # Only a context manager suppressing an exception can fall through.
        raise RuntimeError("Shared lease hid an operation failure")
    raise LookupError("No compatible healthy instance was available")
