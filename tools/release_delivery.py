"""Stage a reviewed local release only through the receiver and official audit."""

from collections.abc import Callable
from pathlib import Path
import tempfile

from tools.artifact_delivery import Contract, Measurements, receive
from tools.audit import audit
from tools.delivery import Task
from tools.evidence_sidecar import CANONICAL_EVIDENCE_FILES, require_regular_file
from tools.prepared_context import Prepared
from tools.release import build_package, sha256_file, verify_index, verify_lock


def _snapshot(root: Path) -> tuple[str | None, ...]:
    values = []
    for name in CANONICAL_EVIDENCE_FILES:
        try:
            values.append(sha256_file(require_regular_file(root / name)))
        except FileNotFoundError:
            values.append(None)
    return tuple(values)


class _NotEligible(Exception):
    pass


def stage(
    *, contract: Contract, task: Task, verify_claim: Callable[[Contract], bool],
    measure: Callable[[Task, str, bytes], Measurements], progress: Callable[[str], None],
) -> dict:
    """Use a trusted Git checkout and a private output directory under a live lease.

    The receiver owns every callback and both directories. The official audit
    runs the checkout's tests. Never supply a producer-controlled checkout.
    The caller configures host paths as for tools/audit.py before calling.
    """
    if type(contract) is not Contract or not callable(verify_claim) or not callable(measure):
        raise ValueError("Require receiver approval and independent measurement")
    root = contract.root
    if contract.target.is_relative_to(root):
        raise ValueError("Stage outside the audited checkout")
    evidence = _snapshot(root)
    review = None

    def current(plan: Contract) -> bool:
        if verify_claim(plan) is not True or _snapshot(root) != evidence:
            return False
        if review is None:
            return True
        return verify_lock(root)["ok"] is True and not verify_index(root)

    def collect(prepared: Prepared) -> bytes:
        if prepared.change_kind != "published" or verify_index(root):
            raise ValueError("Require the approved published change and matching Git index")
        with tempfile.TemporaryDirectory() as directory:
            return build_package(root, Path(directory) / "candidate.zip").read_bytes()

    def assess(original: Task, digest: str, content: bytes) -> Measurements:
        nonlocal review
        review = audit(root)
        if (review["release_eligible"] is not True or review["critical_failures"]
                or review["release_blockers"] or None in evidence
                or review["maximum"] != 100 or not 99 <= review["passing"] <= review["score"] <= 100):
            raise _NotEligible
        return measure(original, digest, content)

    try:
        result = receive(contract=contract, task=task, collect=collect, verify_claim=current,
                         measure=assess, progress=progress)
    except _NotEligible:
        result = {"action": "hold", "effect": "withheld"}
    return {**result, "audit": review}
