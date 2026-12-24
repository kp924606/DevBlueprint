"""Validate the operator's official-source snapshot before native host work."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from tools.evidence_sidecar import _prepare_root, _reject_alias_chain, require_regular_file
from tools.skill_probe_reader import _invalid_constant, _unique_object


SNAPSHOT = Path("release/evidence/host-spec-snapshot.json")
REFRESH = {
    "on_every_base_release": True,
    "on_host_version_change": True,
    "on_protocol_or_routing_behavior_regression": True,
    "on_generic_capacity_quota_or_timeout_alone": False,
}
OFFICIAL = {
    "codex": ("https://learn.chatgpt.com/docs/",),
    "cursor": ("https://prod.cursor.com/docs/", "https://prod.cursor.com/help/"),
}


def validate_snapshot(data: dict) -> None:
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 3:
        raise ValueError("expected a schema 3 host specification snapshot")
    timestamp = data.get("retrieved_at")
    if not isinstance(timestamp, str):
        raise ValueError("missing retrieval timestamp")
    retrieved = datetime.fromisoformat(timestamp)
    if retrieved.tzinfo is None or retrieved > datetime.now(timezone.utc):
        raise ValueError("expected a dated source check with a timezone")
    policy = data.get("refresh_policy")
    if not isinstance(policy, dict) or any(policy.get(k) is not v for k, v in REFRESH.items()):
        raise ValueError("invalid specification refresh policy")
    sources = data.get("official_sources")
    if not isinstance(sources, list):
        raise ValueError("missing official sources")
    seen = set()
    for item in sources:
        fields = ("host", "url", "source_locator", "approved_summary")
        if not isinstance(item, dict) or not all(
            isinstance(item.get(key), str) and item[key].strip() for key in fields
        ):
            raise ValueError("incomplete official source")
        host = item["host"]
        if host not in OFFICIAL or not item["url"].startswith(OFFICIAL[host]):
            raise ValueError("source does not match the official host")
        if sha256(item["approved_summary"].encode()).hexdigest() != item.get("approved_summary_sha256"):
            raise ValueError("host specification summary digest mismatch")
        seen.add(host)
    if seen != OFFICIAL.keys():
        raise ValueError("both host specifications are required")


def read_snapshot(root: Path) -> dict:
    path = _reject_alias_chain(_prepare_root(root, field="snapshot"), SNAPSHOT.as_posix(),
                               field="snapshot", allow_missing_ancestors=True)
    raw = require_regular_file(path).read_text(encoding="utf-8")
    data = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    validate_snapshot(data)
    return data
