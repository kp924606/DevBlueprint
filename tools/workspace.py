"""Read-only decisions for shared workspaces. Call under the host's own claim."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import file_digest
import os
from pathlib import Path
import subprocess
from types import MappingProxyType
from typing import Literal


@dataclass(frozen=True)
class Reservation:
    """Pending, unconsumed capacity in the same units as measured availability."""

    key: str
    units: Mapping[str, int]
    expires_at: datetime


@dataclass(frozen=True)
class Admission:
    action: Literal["cancel", "expired", "wait", "reserve", "reuse"]
    deficits: dict[str, int] = field(default_factory=dict)


def _validate_units(units: Mapping[str, int]) -> None:
    if not isinstance(units, Mapping) or any(
        not isinstance(k, str) or not k.strip() or type(v) is not int or v < 0
        for k, v in units.items()
    ):
        raise ValueError("Use named dimensions and nonnegative integer units")


def admission(
    free: Mapping[str, int],
    request: Reservation,
    *,
    now: datetime,
    pending: Iterable[Reservation] = (),
    headroom: Mapping[str, int] | None = None,
    cancelled: bool = False,
) -> Admission:
    """Check one snapshot. The host serializes observation and reservation."""
    if now.utcoffset() is None or type(cancelled) is not bool:
        raise ValueError("Supply a time with offset and a boolean cancellation flag")
    if cancelled:
        return Admission("cancel")
    if request.expires_at.utcoffset() is None or not isinstance(request.key, str) or not request.key.strip():
        raise ValueError("A request needs a key and an expiry with UTC offset")
    # Datetimes sharing a tzinfo otherwise compare wall times across a repeated hour.
    now = now.astimezone(UTC)
    expiry = request.expires_at.astimezone(UTC)
    _validate_units(free)
    budget = dict(free)

    def subtract(units: Mapping[str, int]) -> None:
        _validate_units(units)
        for name, value in units.items():
            if name not in budget:
                raise ValueError(f"Missing measurement for {name}")
            budget[name] -= value

    if headroom is not None:
        subtract(headroom)
    seen = set()
    for item in pending:
        if (not isinstance(item.key, str) or not item.key.strip()
                or item.key in seen or item.expires_at.utcoffset() is None):
            raise ValueError("Expected one timed reservation per key")
        seen.add(item.key)
        held_until = item.expires_at.astimezone(UTC)
        if item.key == request.key:
            if item.units != request.units or held_until != expiry:
                raise ValueError("Reconcile the existing reservation before changing it")
        elif held_until > now:
            subtract(item.units)
    if expiry <= now:
        return Admission("expired")
    subtract(request.units)
    if not any(request.units.values()):
        raise ValueError("Request at least one unit")
    deficits = {key: -value for key, value in budget.items() if value < 0}
    if deficits:
        return Admission("wait", deficits)
    return Admission("reuse" if request.key in seen else "reserve")


@dataclass(frozen=True)
class Bundle:
    """One indivisible choice, using canonical physical resource and quota names."""

    reservation: Reservation
    reads: frozenset[str] = frozenset()
    writes: frozenset[str] = frozenset()

    def __post_init__(self):
        hold = self.reservation
        if (not isinstance(hold.key, str) or not hold.key.strip()
                or hold.expires_at.utcoffset() is None):
            raise ValueError("A bundle needs a reservation key and absolute deadline")
        _validate_units(hold.units)
        for keys in (self.reads, self.writes):
            if not isinstance(keys, frozenset) or any(
                not isinstance(k, str) or not k or k.strip() != k for k in keys
            ):
                raise ValueError("Use frozen sets of canonical resource identities")
        if not (self.reads or self.writes) or self.reads & self.writes:
            raise ValueError("Declare every resource once, using write for read-modify-write")
        # Freeze the snapshot and compare repeated local hours by instant.
        object.__setattr__(self, "reservation", Reservation(
            hold.key, MappingProxyType(dict(hold.units)), hold.expires_at.astimezone(UTC)
        ))

    def conflicts(self, other: "Bundle") -> bool:
        return bool(self.writes & (other.reads | other.writes) or other.writes & self.reads)


def choose_candidate(
    free: Mapping[str, int], candidates: Iterable[Bundle], *, now: datetime,
    pending: Iterable[Bundle] = (), active: Iterable[Bundle] = (),
    earlier: Iterable[Bundle] = (), headroom: Mapping[str, int] | None = None,
    cancelled: bool = False,
) -> tuple[Admission, Bundle | None]:
    """Choose under one host transaction. Only reserve grants a new bundle."""
    if now.utcoffset() is None or type(cancelled) is not bool:
        raise ValueError("Supply a time with offset and a boolean cancellation flag")
    if cancelled:
        return Admission("cancel"), None
    now = now.astimezone(UTC)
    choices = tuple(candidates)
    if not choices:
        return Admission("wait"), None
    key = choices[0].reservation.key
    deadline = choices[0].reservation.expires_at
    if any((c.reservation.key, c.reservation.expires_at) != (key, deadline) for c in choices):
        raise ValueError("Alternatives must belong to the same attempt and deadline")
    pending, active = tuple(pending), tuple(active)
    claimed = {b.reservation.key: b for b in (*pending, *active)}
    if len(claimed) != len(pending) + len(active):
        raise ValueError("Expected one held bundle per key")
    prior = claimed.get(key)
    if prior is not None:
        if prior not in choices:
            raise ValueError("Reconcile the original bundle before changing it")
        if prior in active:
            return Admission("reuse"), prior
        choices = (prior,)
    if deadline <= now:
        return Admission("expired"), None

    # Only unstarted holds may time out. Live claims survive missed heartbeats.
    blockers = [*active, *(b for b in pending if b != prior and b.reservation.expires_at > now)]
    if prior is None:
        blockers.extend(b for b in earlier if b.reservation.expires_at > now)
    _validate_units(free)
    if headroom is not None:
        _validate_units(headroom)
    waiting = Admission("wait")
    for choice in choices:
        if any(choice.conflicts(other) for other in blockers):
            continue
        # Project onto this choice's physical quotas. An exhausted, unrelated
        # machine must not stall another one. Aliases share the same dimensions.
        units = choice.reservation.units
        if not units.keys() <= free.keys():
            continue
        holds = (Reservation(r.key, {k: v for k, v in r.units.items() if k in units}, r.expires_at)
                 for r in (b.reservation for b in pending))
        result = admission(free, choice.reservation, now=now, pending=holds,
                           headroom={k: v for k, v in (headroom or {}).items() if k in units})
        if result.action != "wait":
            return result, choice
        waiting = result
    return waiting, None


@dataclass(frozen=True)
class GitApproval:
    """The reviewed local candidate, destination, and shared tool fingerprint."""

    root: Path
    candidate: str
    target_ref: str
    target_oid: str
    tool_sha256: str


def review_workspace(pin: GitApproval, *, tool: Path) -> tuple[str, ...]:
    """Return blockers. A clean snapshot is neither a lock nor push authority."""
    if not pin.target_ref.startswith(("refs/heads/", "refs/remotes/")):
        raise ValueError("Supply a full branch or remote tracking ref")
    if not pin.root.is_absolute() or not tool.is_absolute():
        raise ValueError("Supply absolute checkout and tool paths")
    if any(key in os.environ for key in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    )):
        return ("git_override",)

    def git(*args: str) -> bytes:
        return subprocess.check_output([
            "git", "--no-optional-locks", "--no-replace-objects", "-c", "core.fsmonitor=false", *args,
        ], cwd=pin.root, stderr=subprocess.PIPE, timeout=30).rstrip(b"\n")

    reasons = []
    try:
        git("check-ref-format", pin.target_ref)
        if not pin.root.samefile(Path(git("rev-parse", "--show-toplevel").decode())):
            return ("wrong_checkout",)
        candidate = git("rev-parse", "--verify", "HEAD").decode()
        target = git("rev-parse", "--verify", pin.target_ref).decode()
        if candidate != pin.candidate:
            reasons.append("candidate_changed")
        if target != pin.target_oid:
            reasons.append("target_changed")
        if git("merge-base", target, candidate).decode() != target:
            reasons.append("base_changed")
        admin = Path(git("rev-parse", "--absolute-git-dir").decode())
        if any((admin / name).exists() for name in (
            "index.lock", "MERGE_HEAD", "REBASE_HEAD", "rebase-merge", "rebase-apply",
            "CHERRY_PICK_HEAD", "REVERT_HEAD", "sequencer", "BISECT_START",
        )):
            reasons.append("operation_pending")
        if git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none"):
            reasons.append("dirty")
        # Sparse and assume-unchanged entries can hide changes from status.
        if any(entry and entry[:1] != b"H" for entry in git("ls-files", "-v", "-z").split(b"\0")):
            reasons.append("incomplete_index")
        with tool.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != pin.tool_sha256:
                reasons.append("tool_changed")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        reasons.append("unverified")
    return tuple(reasons)
