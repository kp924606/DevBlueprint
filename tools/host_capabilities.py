"""Check independently observed capabilities for one host invocation."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
import json
from pathlib import Path
from types import MappingProxyType


_BASELINE = frozenset({
    "discovery", "selected_body", "read_before_text", "single_response",
    "terminal_match", "allowed_tools", "workspace_unchanged",
})


def _name(value: object) -> bool:
    return type(value) is str and value.isprintable() and bool(value) and value == value.strip()


@dataclass(frozen=True)
class Scope:
    host: str
    version: str
    model: str
    candidate: str
    run: str

    def __post_init__(self):
        if not all(map(_name, (self.host, self.version, self.model, self.candidate, self.run))):
            raise ValueError("Identify the host, version, model, candidate and unique attempt")
        if any(v.casefold() in {"unknown", "unavailable"} for v in (self.host, self.version, self.model)):
            raise ValueError("Require an observed host, version and model")


@dataclass(frozen=True)
class Observation:
    scope: Scope
    capability: str
    passed: bool | None


def _names(values: object) -> tuple[str, ...]:
    if type(values) not in (list, tuple) or not all(map(_name, values)) or len(set(values)) != len(values):
        raise ValueError("Specify an array of distinct capability names")
    return tuple(values)


@dataclass(frozen=True)
class Policy:
    required: tuple[str, ...]
    additional_by_host: Mapping[str, tuple[str, ...]]
    recording_models: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self):
        required = _names(self.required)
        if not _BASELINE.issubset(required):
            raise ValueError("Mandatory capabilities cannot be removed")
        if not isinstance(self.additional_by_host, Mapping):
            raise ValueError("Expected a mapping of hosts to additional requirements")
        extra = {}
        for host, values in self.additional_by_host.items():
            names = _names(values)
            if not _name(host) or not names or set(names).intersection(required):
                raise ValueError("Host-specific requirements must add distinct capabilities")
            extra[host] = names
        if not isinstance(self.recording_models, Mapping) or any(
            not _name(host) or not _name(model) or model.startswith("-")
            for host, model in self.recording_models.items()
        ):
            raise ValueError("Expected explicit recording models by host")
        object.__setattr__(self, "recording_models", MappingProxyType(dict(self.recording_models)))
        object.__setattr__(self, "required", required)
        object.__setattr__(self, "additional_by_host", MappingProxyType(extra))

    def requirements(self, host: str) -> tuple[str, ...]:
        return self.required + self.additional_by_host.get(host, ())


def _unique(pairs: list[tuple[str, object]]) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate capability policy key")
    return fields


def load_policy(path: Path | None = None) -> Policy:
    """Read receiver-owned settings, defaulting to the installed project."""
    if path is None:
        path = Path(__file__).resolve().parents[1] / "config/host-capabilities.json"
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    keys = {"schema_version", "required", "additional_by_host"}
    if (type(data) is not dict or set(data) not in (keys, keys | {"recording_models"})
            or type(data["schema_version"]) is not int or data["schema_version"] != 1):
        raise ValueError("Unsupported capability policy")
    return Policy(data["required"], data["additional_by_host"], data.get("recording_models", {}))


def assess(
    scope: Scope, *, observe: Callable[[], Iterable[Observation]], policy: Policy | None = None,
) -> dict[str, object]:
    """Take one snapshot from the trusted adapter. Never use the agent's own claims."""
    if policy is None:
        policy = load_policy()
    if type(scope) is not Scope or type(policy) is not Policy:
        raise ValueError("Supply a pinned scope and validated capability policy")
    required = policy.requirements(scope.host)
    results = {key: [] for key in required}
    problems, passed = [], []
    for row in observe():
        if type(row) is not Observation or type(row.scope) is not Scope or not _name(row.capability):
            problems.append("invalid_observation")
        elif row.capability not in results:
            problems.append(f"unexpected:{row.capability}")
        else:
            results[row.capability].append(row)

    for key, rows in results.items():
        if not rows:
            problems.append(f"missing:{key}")
        elif len(rows) > 1:
            problems.append(f"duplicate:{key}")
        elif rows[0].scope != scope:
            problems.append(f"scope_mismatch:{key}")
        elif rows[0].passed is True:
            passed.append(key)
        elif rows[0].passed is False:
            problems.append(f"failed:{key}")
        else:
            problems.append(f"unknown:{key}")
    return {"ready": not problems, "required": list(required), "passed": passed, "problems": problems}
