"""Public regression inputs for host specification validation. Never write a receipt."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tools import host_smoke as h


def test_no_host_launch_without_current_compatibility_inputs(tmp_path, monkeypatch):
    config = tmp_path / "config"
    config.mkdir()
    policy = "host-capabilities.json"
    (config / policy).write_bytes((Path(__file__).parents[1] / "config" / policy).read_bytes())
    monkeypatch.setattr(h, "_git_state_digest", lambda _: "unchanged")
    monkeypatch.setattr(h, "preflight", lambda *a, **kw: pytest.fail("started before validation"))
    with pytest.raises(FileNotFoundError, match="host-spec-snapshot"):
        h.record(tmp_path, recorder_identity="test-operator")


def example():
    return {
        "schema_version": 3, "retrieved_at": datetime.now(UTC).isoformat(),
        "refresh_policy": {
            "on_every_base_release": True,
            "on_host_version_change": True,
            "on_protocol_or_routing_behavior_regression": True,
            "on_generic_capacity_quota_or_timeout_alone": False,
        },
        "official_sources": [
            dict(host=host, url=url, source_locator="Overview", approved_summary=host,
                 approved_summary_sha256=hashlib.sha256(host.encode()).hexdigest())
            for host, url in (("codex", "https://learn.chatgpt.com/docs/build-skills"),
                              ("cursor", "https://prod.cursor.com/help/customization/skills"))
        ],
    }


def test_host_snapshot_requires_both_official_sources_and_intact_summaries(tmp_path):
    from tools.host_spec import read_snapshot

    path = tmp_path / h.HOST_SPEC_SNAPSHOT_PATH
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(example()), encoding="utf-8")
    assert read_snapshot(tmp_path)["schema_version"] == 3
    for change in (
        lambda d: d.update(retrieved_at="2026-01-01"),
        lambda d: d["refresh_policy"].update(on_every_base_release=1),
        lambda d: d["official_sources"].pop(),
        lambda d: d["official_sources"][0].update(approved_summary="altered"),
        lambda d: d["official_sources"][0].update(url="https://prod.cursor.com/docs/other"),
        lambda d: d["official_sources"][0].update(url="https://learn.chatgpt.com.example.org/docs/"),
        lambda d: d["official_sources"][0].update(source_locator=""),
    ):
        data = example()
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(ValueError):
            read_snapshot(tmp_path)
    path.write_text('{"schema_version":3,' + json.dumps(example())[1:], encoding="utf-8")
    with pytest.raises(ValueError):
        read_snapshot(tmp_path)
