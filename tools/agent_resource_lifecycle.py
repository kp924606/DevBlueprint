"""Report closeout readiness for observations supplied by resource adapters."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

ResourceState = Literal["released", "active", "retained", "unknown"]


@dataclass(frozen=True)
class ResourceObservation:
    kind: str
    resource_id: str
    state: ResourceState
    successor: str | None = None
    retain_until: datetime | None = None
    retain_reason: str | None = None


def _nonblank(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _aware(value: datetime | None) -> bool:
    return isinstance(value, datetime) and value.utcoffset() is not None


def validate_policy(policy: Mapping[str, object]) -> None:
    if not isinstance(policy, Mapping) or set(policy) != {"schema_version", "phases"}:
        raise ValueError("resource lifecycle policy requires schema_version and phases")
    version = policy["schema_version"]
    if type(version) not in (int, float) or version != 1:
        raise ValueError("unsupported resource lifecycle policy schema version")
    phases = policy["phases"]
    if not isinstance(phases, Mapping) or not phases:
        raise ValueError("resource lifecycle policy requires at least one phase")
    for phase, rule in phases.items():
        if not _nonblank(phase) or not isinstance(rule, Mapping):
            raise ValueError("resource lifecycle phase requires a name and rule")
        if set(rule) - {"allow_retained", "retained_kinds"} or type(rule.get("allow_retained")) is not bool:
            raise ValueError(f"invalid resource lifecycle rule for phase {phase!r}")
        if "retained_kinds" in rule:
            kinds = rule["retained_kinds"]
            if not isinstance(kinds, list) or not all(_nonblank(kind) for kind in kinds):
                raise ValueError(f"retained_kinds for phase {phase!r} must be a list of names")
            if len(set(kinds)) != len(kinds):
                raise ValueError(f"retained_kinds for phase {phase!r} must be unique")


def _disposition(resource: ResourceObservation, rule: Mapping[str, object], now: datetime) -> tuple[bool, str, str]:
    if resource.state == "released":
        return True, "released", "none"
    if resource.state == "active":
        return False, "active", "verify_and_release"
    if resource.state == "unknown":
        return False, "ownership_unknown", "verify_ownership"
    if resource.state != "retained":
        raise ValueError("unrecognized resource observation state")

    until = resource.retain_until
    if until is None or not _aware(until) or not _nonblank(resource.successor) or not _nonblank(resource.retain_reason):
        return False, "retention_incomplete", "verify_and_release"
    if until.astimezone(UTC) <= now.astimezone(UTC):
        return False, "retention_expired", "verify_and_release"
    kinds = rule.get("retained_kinds")
    if not rule["allow_retained"] or (isinstance(kinds, list) and resource.kind not in kinds):
        return False, "retention_disallowed", "verify_and_release"
    return True, "retained", "continue_with_retention"


def closeout_report(
    policy: Mapping[str, object],
    phase: str,
    resources: Iterable[ResourceObservation],
    now: datetime,
    *,
    expected: Iterable[tuple[str, str]] | None = None,
) -> dict[str, object]:
    """Compare observations with an independently established inventory for one scope.

    Omitting expected leaves closeout unverified. An empty inventory means the
    caller has confirmed there were no resources to account for.
    """
    validate_policy(policy)
    phases = policy["phases"]
    if not isinstance(phases, Mapping) or phase not in phases:
        raise ValueError(f"unconfigured resource lifecycle phase {phase!r}")
    if not _aware(now):
        raise ValueError("resource lifecycle evaluation requires a time with a UTC offset")
    rule = phases[phase]
    inventory: set[tuple[str, str]] = set()
    if expected is not None:
        if isinstance(expected, (str, bytes, Mapping)):
            raise ValueError("expected must be a collection of resource pairs")
        for key in expected:
            if not isinstance(key, tuple) or len(key) != 2 or not all(map(_nonblank, key)) or key in inventory:
                raise ValueError("expected resources require unique kind and identity pairs")
            inventory.add(key)
    listed = set()
    rows = []
    for resource in resources:
        if not _nonblank(resource.kind) or not _nonblank(resource.resource_id):
            raise ValueError("resource observation requires a kind and identity")
        key = (resource.kind, resource.resource_id)
        if key in listed:
            raise ValueError("duplicate resource observation")
        listed.add(key)
        ready, reason, action = _disposition(resource, rule, now)
        if expected is not None and key not in inventory:
            ready, reason, action = False, "unexpected_resource", "verify_inventory"
        rows.append({
            "kind": resource.kind,
            "resource_id": resource.resource_id,
            "state": resource.state,
            "ready": ready,
            "reason": reason,
            "next_action": action,
            "successor": resource.successor,
            "retain_until": resource.retain_until.isoformat() if _aware(resource.retain_until) else None,
            "retain_reason": resource.retain_reason,
        })
    if expected is None:
        return {"phase": phase, "ready": False, "resources": rows,
                "reason": "inventory_unverified", "next_action": "verify_inventory"}
    for kind, resource_id in sorted(inventory - listed):
        rows.append({
            "kind": kind, "resource_id": resource_id, "state": "unknown", "ready": False,
            "reason": "missing_observation", "next_action": "verify_inventory",
            "successor": None, "retain_until": None, "retain_reason": None,
        })
    return {"phase": phase, "ready": all(row["ready"] for row in rows), "resources": rows}
