"""Create a verified local artifact once. The only producer input is inert bytes."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import os
from pathlib import Path
import re
import stat
import tempfile

from tools.agent_exchange import encode
from tools.bootstrap import validate_install_path
from tools.change_dispatch import Approval, authorize
from tools.decision_scope import Requirements, Scope, Score, Tally
from tools.delivery import Observation, Task
from tools.prepared_context import Prepared
from tools.skill_probe_reader import _validated_root


@dataclass(frozen=True)
class Contract:
    """Held by the receiver. Bind an already reviewed candidate to one new output."""

    root: Path
    approval: Approval
    candidate: str
    target: Path
    requirements: Requirements
    since: datetime

    def __post_init__(self):
        if (type(self.approval) is not Approval or type(self.requirements) is not Requirements
                or type(self.candidate) is not str or not re.fullmatch("[a-f0-9]{64}", self.candidate)
                or type(self.since) is not datetime or self.since.utcoffset() is None
                or not isinstance(self.target, Path) or not self.target.is_absolute()
                or not isinstance(self.root, Path) or not self.root.is_absolute()):
            raise ValueError("Expected a pinned task, artifact, absolute destination and evidence policy")
        validate_install_path(self.target.name)
        _validated_root(self.target.parent)
        object.__setattr__(self, "since", self.since.astimezone(timezone.utc))


@dataclass(frozen=True)
class Measurements:
    """Collected by the receiver from independent checks of the candidate."""

    observations: tuple[Observation, ...]
    score: Score | None
    tests: Tally | None


@dataclass(frozen=True)
class PackageMember:
    """One regular file measured in its original role and layer."""

    role: str
    layer: str
    path: str
    size: int
    digest: str


def _inventory(members: tuple[PackageMember, ...]) -> dict:
    if type(members) is not tuple:
        raise ValueError("Require an ordered inventory including duplicates")
    result = {}
    for member in members:
        if (type(member) is not PackageMember
                or any(type(label) is not str or not label.strip() for label in (member.role, member.layer))
                or type(member.size) is not int or member.size < 0
                or type(member.digest) is not str or not re.fullmatch("[a-f0-9]{64}", member.digest)):
            raise ValueError("Invalid package member")
        validate_install_path(member.path)
        key = member.role, member.layer, member.path.casefold()
        if key in result:
            raise ValueError("Duplicate or colliding member in a package layer")
        result[key] = member
    return result


def package_issues(
    approved: tuple[PackageMember, ...], observed: tuple[PackageMember, ...], *,
    content: bytes, baseline_bytes: int, max_growth_bytes: int,
    approved_build: str, loaded_build: str | None,
) -> tuple[str, ...]:
    """Compare receiver measurements. The host inspects each layer and verifies the actual load."""
    if (not approved or type(content) is not bytes or not content
            or type(baseline_bytes) is not int or baseline_bytes <= 0
            or type(max_growth_bytes) is not int or max_growth_bytes < 0
            or type(approved_build) is not str or not approved_build.strip()):
        raise ValueError("Require approved files, candidate bytes, size budget and build identity")
    expected, actual = _inventory(approved), _inventory(observed)
    issues = []
    if expected.keys() - actual.keys():
        issues.append("missing_member")
    if actual.keys() - expected.keys():
        issues.append("unexpected_member")
    if any(expected[key] != actual[key] for key in expected.keys() & actual.keys()):
        issues.append("changed_member")
    if len(content) - baseline_bytes > max_growth_bytes:
        issues.append("growth_exceeded")
    if type(loaded_build) is not str or loaded_build != approved_build:
        issues.append("load_unverified")
    return tuple(issues)


def _matches(path: Path, digest: str) -> bool:
    try:
        original = path.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(original.st_mode) or original.st_nlink != 1
            or getattr(original, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("Expected an independent regular artifact")
    with path.open("rb") as stream:
        if not os.path.samestat(original, os.fstat(stream.fileno())):
            raise ValueError("Artifact changed during open")
        actual = file_digest(stream, "sha256").hexdigest()
    if not os.path.samestat(original, path.lstat()):
        raise ValueError("Artifact changed during verification")
    if actual != digest:
        raise FileExistsError("Different content already present. Reconcile with the owner.")
    return True


def _approved(contract: Contract, task: Task, verify_claim: Callable[[Contract], bool]) -> Prepared:
    return authorize(contract.root, task=task, operation=contract.approval.operation,
                     approval=contract.approval, verify_claim=lambda _: verify_claim(contract))


def receive(
    *, contract: Contract, task: Task, collect: Callable[[Prepared], bytes],
    verify_claim: Callable[[Contract], bool], measure: Callable[[Task, str, bytes], Measurements],
    progress: Callable[[str], None],
) -> dict:
    """Hold the receiver's private directory lease throughout this operation.

    All callbacks belong to the receiver. Only collect may start an isolated
    worker. Pass it the prepared inputs and accept only inert output bytes.
    These local reads provide no evidence of native host behavior.
    """
    if type(contract) is not Contract or not all(map(callable, (collect, verify_claim, measure, progress))):
        raise ValueError("Require a trusted contract and receiver callbacks")
    parent = _validated_root(contract.target.parent).stat()

    def current(plan: Contract) -> bool:
        return verify_claim(plan) is True and os.path.samestat(parent, _validated_root(plan.target.parent).stat())

    prepared = _approved(contract, task, current)
    # Keep the method lock in the preparation pin. Identify the actual output separately.
    run = replace(prepared.run, candidate=contract.candidate)
    progress(encode(run, "progress", "Procedures prepared"))
    fresh = _approved(contract, task, current)
    if fresh.run.pin != run.pin:
        raise ValueError("Preparation changed before collection")
    content = collect(replace(fresh, run=run))
    return deliver(contract=contract, task=task, content=content, verify_claim=current, measure=measure)


def deliver(
    *, contract: Contract, task: Task, content: bytes,
    verify_claim: Callable[[Contract], bool],
    measure: Callable[[Task, str, bytes], Measurements],
) -> dict:
    """Call under the receiver's exclusive directory lease. Never execute producer content."""
    if (type(contract) is not Contract or type(content) is not bytes or not content
            or sha256(content).hexdigest() != contract.candidate
            or not callable(measure) or not callable(verify_claim)):
        raise ValueError("Require exact approved content and receiver-owned checks")
    target = contract.target
    parent = _validated_root(target.parent).stat()

    def check():
        _approved(contract, task, verify_claim)
        if not os.path.samestat(parent, _validated_root(target.parent).stat()):
            raise ValueError("Destination directory changed")

    check()
    evidence = measure(task, contract.candidate, content)
    if type(evidence) is not Measurements:
        raise ValueError("Require independent observations")
    scope = Scope(task, contract.candidate, contract.since, datetime.now(timezone.utc),
                  evidence.observations, evidence.score, evidence.tests)
    report = contract.requirements.evaluate(scope)
    if report["action"] != "accept":
        return {**report, "effect": "withheld"}

    # Only expose an intact file. An exclusive link never overwrites an existing
    # destination. Unsupported filesystems fail without a non-atomic fallback.
    if _matches(target, contract.candidate):
        check()
        effect = "already-present"
    else:
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".delivery-") as temp:
            stage = Path(temp) / "candidate"
            with stage.open("xb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if not _matches(stage, contract.candidate):
                raise ValueError("Missing staged artifact")
            check()
            try:
                os.link(stage, target)
                effect = "created"
            except FileExistsError:
                effect = "already-present"
    if not _matches(target, contract.candidate):
        raise ValueError("Destination missing after delivery. Reconcile before retry.")
    return {**report, "effect": effect, "candidate": contract.candidate}
