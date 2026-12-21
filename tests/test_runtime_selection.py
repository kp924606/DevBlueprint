"""Select a trusted native Codex build for a single audit process."""
import os
from pathlib import Path
import shutil

import pytest

from tools import host_smoke as hosts


def _native(directory):
    directory.mkdir()
    binary = directory / ("codex.exe" if os.name == "nt" else "codex")
    binary.write_bytes(b"test identity")
    binary.chmod(0o755)
    return binary


def test_selected_codex_drives_command_version_and_identity(tmp_path, monkeypatch):
    chosen = _native(tmp_path / "supported")
    other = _native(tmp_path / "unrelated")
    monkeypatch.setenv("PATH", str(other.parent))
    monkeypatch.delenv(hosts.CURSOR_AGENT_DIR_ENV, raising=False)
    monkeypatch.setenv("DEVBLUEPRINT_CODEX_CLI_DIR", str(chosen.parent))
    hosts.configure_host_paths()
    first = os.environ["PATH"]
    hosts.configure_host_paths()
    assert os.environ["PATH"] == first
    executable, command = hosts._host_command(tmp_path, tmp_path, "codex", "inspect", "example")
    assert Path(executable) == Path(command[0]) == chosen
    assert Path(shutil.which("codex")) == chosen
    seen = []
    monkeypatch.setattr(hosts.subprocess, "run", lambda argv, **kw: (
        seen.append(argv) or hosts.subprocess.CompletedProcess(argv, 0, "example-version", "")
    ))
    assert hosts._host_versions(("codex",)) == {"codex": "example-version"}
    assert Path(seen[0][0]) == chosen
    identity = hosts._executable_attestation("codex", executable)
    assert identity["available"] and identity["command"] == "codex"
    assert str(chosen) not in str(identity)
    chosen.write_bytes(b"replaced")
    assert hosts._executable_attestation_problems("codex", {"passed": True, "executable_attestation": identity})


def test_invalid_explicit_directory_does_not_fall_back_to_path(tmp_path, monkeypatch):
    other = _native(tmp_path / "unrelated")
    monkeypatch.setenv("PATH", str(other.parent))
    monkeypatch.delenv(hosts.CURSOR_AGENT_DIR_ENV, raising=False)
    for value in (".", str(tmp_path / "missing"), str(tmp_path), str(other)):
        monkeypatch.setenv("DEVBLUEPRINT_CODEX_CLI_DIR", value)
        with pytest.raises(ValueError, match="DEVBLUEPRINT_CODEX_CLI_DIR"):
            hosts.configure_host_paths()
        assert os.environ["PATH"] == str(other.parent)


def test_opaque_codex_tool_still_rejected_even_with_matching_start_and_end():
    import json
    stream = "\n".join(json.dumps({"type": f"item.{state}", "item": {
        "type": "tool_call", "id": "opaque", "tool": "exec"
    }}) for state in ("started", "completed"))
    _, _, events = hosts._codex_stream_result(stream)
    assert events and hosts._telemetry_problems("codex", events, discovery=False)
    assert hosts._telemetry_problems("codex", events, discovery=True)


def test_combined_selection_is_repeatable(tmp_path, monkeypatch):
    chosen = _native(tmp_path / "native")
    cursor = tmp_path / "client"
    cursor.mkdir()
    for name in ("cursor-agent.cmd", "cursor-agent.ps1", "node.exe", "index.js"):
        (cursor / name).write_bytes(b"directory fixture")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv(hosts.CURSOR_AGENT_DIR_ENV, str(cursor))
    monkeypatch.setenv(hosts.CODEX_CLI_DIR_ENV, str(chosen.parent))
    hosts.configure_host_paths()
    initial = os.environ["PATH"]
    hosts.configure_host_paths()
    assert os.environ["PATH"] == initial
    assert initial.split(os.pathsep).count(str(cursor)) == 1


def test_discovery_binds_active_body_to_the_observed_workspace(tmp_path):
    entries = [{"name": name, "source": f".cursor/skills/{name}/SKILL.md"}
               for name in hosts.SKILL_NAMES]
    for entry in entries:
        path = tmp_path / entry["source"]
        path.parent.mkdir(parents=True)
        path.with_name("SKILL.md.in").write_text("inactive", encoding="utf-8")
    def check():
        return hosts.discovery_problems("cursor", ["AGENTS.md"], entries, root=tmp_path)
    assert len([s for s in check() if s.startswith("missing-skill-file:")]) == 6
    for entry in entries:
        (tmp_path / entry["source"]).write_text("legacy", encoding="utf-8")
    assert check() == []
    path = tmp_path / entries[0]["source"]
    path.unlink()
    path.mkdir()
    assert check() == ["missing-skill-file:" + entries[0]["name"]]
