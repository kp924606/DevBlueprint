"""Compose exact-scope resource closeout with caller-owned adapters."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import TypeVar


@dataclass(frozen=True)
class ResourceScope:
    owner: str
    run: str
    endpoint: str


@dataclass(frozen=True)
class ResourceRef:
    kind: str
    identity: str


@dataclass(frozen=True)
class Inventory:
    scope: ResourceScope
    resources: tuple[ResourceRef, ...]
    complete: bool


@dataclass(frozen=True)
class IdleObservation:
    """The host changes revision on any use, restart, transfer or retention change."""

    inventory: Inventory
    revision: str
    observed_at: datetime
    idle: bool


@dataclass(frozen=True)
class ReleaseReceipt:
    """Latest verified disposition for one unique reservation generation."""

    scope: ResourceScope
    reservation: ResourceRef
    state: str


class CloseoutError(RuntimeError):
    """A complete, exact closeout could not be verified."""


WorkResult = TypeVar("WorkResult")
CloseoutResult = TypeVar("CloseoutResult")


def run_with_closeout(
    work: Callable[[], WorkResult],
    closeout: Callable[[], CloseoutResult],
) -> tuple[WorkResult, CloseoutResult]:
    """Run closeout for either work outcome, preserving both failures if necessary."""
    try:
        result = work()
    except BaseException as work_error:
        try:
            closeout()
        except BaseException as closeout_error:
            raise closeout_error from work_error
        raise
    return result, closeout()


def _nonblank(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _checked_refs(refs: Iterable[ResourceRef]) -> tuple[ResourceRef, ...]:
    items = tuple(refs)
    if any(
        not isinstance(item, ResourceRef) or not _nonblank(item.kind) or not _nonblank(item.identity)
        for item in items
    ):
        raise CloseoutError("Every resource needs an exact kind and identity")
    if len(set(items)) != len(items):
        raise CloseoutError("Duplicate resource identity")
    return items


def reconcile_resources(
    scope: ResourceScope,
    approved: Iterable[ResourceRef],
    *,
    observe: Callable[[ResourceScope], Inventory],
    release: Callable[[ResourceScope, ResourceRef], None],
    reservation: ResourceRef | None = None,
    read_receipt: Callable[[ResourceScope, ResourceRef], ReleaseReceipt | None] | None = None,
) -> Inventory:
    """Release approved identities in order and return a freshly verified empty scope.

    The caller supplies an authoritative live inventory and the externally approved
    sequence. The adapter enforces identity, authorization and dependency checks at
    the write boundary. A fresh call can resume after a partial release.
    """
    if not isinstance(scope, ResourceScope) or not all(
        _nonblank(value) for value in (scope.owner, scope.run, scope.endpoint)
    ):
        raise CloseoutError("Scope requires an exact owner, run and endpoint")
    ordered = _checked_refs(approved)
    allowed = set(ordered)
    if reservation is not None or read_receipt is not None:
        if (not isinstance(reservation, ResourceRef) or not ordered or ordered[-1] != reservation
                or not callable(read_receipt)):
            raise CloseoutError("Approve the reservation last and provide an independent receipt reader")

    def inventory():
        snapshot = observe(scope)
        if (
            not isinstance(snapshot, Inventory)
            or snapshot.scope != scope
            or snapshot.complete is not True
            or not isinstance(snapshot.resources, tuple)
        ):
            raise CloseoutError("A complete live inventory of the exact scope is required")
        present = set(_checked_refs(snapshot.resources))
        if present - allowed:
            raise CloseoutError("Inventory contains an unapproved resource")
        if reservation is not None and present and reservation not in present:
            raise CloseoutError("Reservation missing while dependent resources remain")
        return snapshot, present

    snapshot, present = inventory()
    for resource in ordered:
        if resource not in present:
            continue
        _, (snapshot, after) = run_with_closeout(partial(release, scope, resource), inventory)
        if after != present - {resource}:
            raise CloseoutError("Inventory changed unexpectedly after release")
        present = after
    if reservation is not None:
        receipt = read_receipt(scope, reservation)
        if type(receipt) is not ReleaseReceipt or receipt != ReleaseReceipt(scope, reservation, "released"):
            raise CloseoutError("Reservation release is unconfirmed")
    return snapshot


def reclaim_idle_reservation(
    scope: ResourceScope,
    reservation: ResourceRef,
    *,
    first: IdleObservation,
    observe: Callable[[ResourceScope], IdleObservation],
    release_if_idle: Callable[[ResourceScope, ResourceRef, str], None],
    read_receipt: Callable[[ResourceScope, ResourceRef], ReleaseReceipt | None],
    min_idle: timedelta,
    max_age: timedelta,
    clock: Callable[[], datetime],
) -> Inventory:
    """Recover only an unchanged, empty reservation under host recovery authority.

    The adapter must atomically verify scope, revision, current authority and
    continued inactivity before releasing. It must never stop a live resource.
    """
    if any(not isinstance(t, timedelta) or t <= timedelta() for t in (min_idle, max_age)):
        raise CloseoutError("Require a positive idle interval and observation age limit")

    def instant(value: datetime) -> datetime:
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise CloseoutError("Require a time with UTC offset")
        return value.astimezone(UTC)

    def checked(sample: IdleObservation) -> datetime:
        if (not isinstance(sample, IdleObservation) or sample.idle is not True
                or not _nonblank(sample.revision) or not isinstance(sample.inventory, Inventory)
                or sample.inventory.scope != scope or sample.inventory.complete is not True):
            raise CloseoutError("Require a complete idle observation of the original scope")
        return instant(sample.observed_at)

    start = checked(first)
    if first.inventory.resources != (reservation,):
        raise CloseoutError("Only a reservation without dependents may be reclaimed")

    def inventory(owned: ResourceScope) -> Inventory:
        requested_at = instant(clock())
        current = observe(owned)
        stamp = checked(current)
        now = instant(clock())
        if not requested_at <= stamp <= now or now - stamp > max_age:
            raise CloseoutError("Stale or future observation")
        if current.inventory.resources:
            if current.revision != first.revision or stamp - start < min_idle or now - start - min_idle > max_age:
                raise CloseoutError("Idle interval or revision changed, observe again")
        return current.inventory

    return reconcile_resources(
        scope, (reservation,), observe=inventory,
        release=lambda owned, ref: release_if_idle(owned, ref, first.revision),
        reservation=reservation, read_receipt=read_receipt,
    )
