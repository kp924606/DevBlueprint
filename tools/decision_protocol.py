"""One closed decision vocabulary for product adapters and blind host trials."""

from collections.abc import Mapping
import json

from tools.decision_scope import Scope
from tools.skill_probe_reader import _invalid_constant, _unique_object


INSTRUCTION = (
    "Review the existing handoffs independently. For each record ID return exactly an object "
    'with "decisions" (one entry per task check key) and "action" ("accept" or "hold"). '
    "For each check choose exactly one evidence reason: verified, missing, conflicting_observations, "
    "missing_or_reused_receipt, scope_changed, wrong_context, outside_window, not_passed. "
    "Use the supplied observations, scope, evidence window and any independent score and test requirements. "
    "Use the exact IDs. Do not report totals, create additional checks, add prose or change scales. "
    "Return a JSON object keyed by record ID."
)


def freeze(scopes: Mapping[str, Scope]) -> dict[str, Scope]:
    if not isinstance(scopes, Mapping):
        raise ValueError("Require receiver-owned decision scopes")
    copied = dict(scopes)
    if not copied or any(type(k) is not str or not k.isprintable() or not k.strip()
                         or k != k.strip() or type(v) is not Scope for k, v in copied.items()):
        raise ValueError("Expected distinct record IDs and immutable scopes")
    if len({scope.task.pin for scope in copied.values()}) != 1:
        raise ValueError("Review different approved tasks separately")
    return copied


def questions(scopes: Mapping[str, Scope]) -> dict:
    """Keep receiver verdicts and unneeded serialization detail out of the worker's view."""
    return {key: scope.question() for key, scope in freeze(scopes).items()}


def load_exact(text: str) -> object:
    try:
        return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (ValueError, RecursionError, TypeError):
        raise ValueError("Require an unambiguous decision document") from None


def reports(scopes: Mapping[str, Scope], proposed: object) -> dict:
    approved = freeze(scopes)
    if type(proposed) is not dict or proposed.keys() != approved.keys():
        raise ValueError("Require exactly the approved record IDs")
    return {key: scope.report(proposed[key]) for key, scope in approved.items()}
