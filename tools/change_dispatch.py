"""Start receiver-controlled work with the originally approved procedures."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tools.delivery import Task, resume
from tools.prepared_context import Prepared, prepare


_LOCAL = frozenset({"implementation-quality", "verification-before-completion"})
_CROSS = _LOCAL | {"impact-analysis-before-change"}
_REQUIRED = {
    "local": _LOCAL,
    "shared": _CROSS,
    "published": _CROSS | {"public-spec-apply"},
}


@dataclass(frozen=True)
class Approval:
    """Keep with the trusted task owner, outside the worker's handoff."""

    task_pin: str
    operation: str
    lock_sha256: str
    config_sha256: str


def dispatch(
    root: Path, *, task: Task, operation: str, approval: Approval,
    verify_claim: Callable[[Task], bool], start: Callable[[Task, Prepared], object],
) -> None:
    """Use the receiver's current task and change type on every start or resume.

    The caller keeps its claim live through writes and verifies actual effects
    separately. Starting a worker proves neither native reads nor acceptance.
    """
    if not callable(start):
        raise ValueError("Require a trusted receiver")
    prepared = authorize(root, task=task, operation=operation, approval=approval, verify_claim=verify_claim)
    start(task, prepared)


def authorize(
    root: Path, *, task: Task, operation: str, approval: Approval, verify_claim: Callable[[Task], bool],
) -> Prepared:
    """Recheck the approved scope, exact sources and current grant at a controlled boundary."""
    if (type(task) is not Task or type(approval) is not Approval
            or type(operation) is not str or type(approval.task_pin) is not str
            or type(approval.operation) is not str or operation != approval.operation
            or not callable(verify_claim)):
        raise ValueError("Require a trusted change operation, task, approval and live receiver")
    prepared = prepare(root, operation=operation, task=task.pin,
                       lock_sha256=approval.lock_sha256, config_sha256=approval.config_sha256)
    if prepared.routing is not None:
        raise ValueError("This dispatcher cannot establish independent selection")
    if type(prepared.change_kind) is not str or prepared.change_kind not in _REQUIRED:
        raise ValueError("The operation needs an approved change kind")
    if not _REQUIRED[prepared.change_kind].issubset(source.name for source in prepared.sources):
        raise ValueError("Missing mandatory change procedure")
    resume(task, approval.task_pin, verify_claim=verify_claim)
    return prepared
