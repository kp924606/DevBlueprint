"""Local protocol and filesystem controls; no model or external Host calls."""

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tools.skill_probe_reader import (
    MAX_BODY_BYTES,
    MAX_LINE_BYTES,
    MAX_TOOL_CALLS,
    SKILL_NAMES,
    SkillReadDenied,
    read_skill,
    serve,
)


ROOT = Path(__file__).resolve().parents[1]
NAME = "implementation-quality"


def _fixture(tmp_path, data=b"# Fixture Skill\n"):
    repo = tmp_path / "repo"
    target = repo / ".agents" / "skills" / NAME / "SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(data)
    return repo, target


def _request(identifier, method, params=None):
    value = {"jsonrpc": "2.0", "id": identifier, "method": method}
    if params is not None:
        value["params"] = params
    return value


def _initialize(version="2025-11-25"):
    return _request(1, "initialize", {
        "protocolVersion": version,
        "capabilities": {},
        "clientInfo": {"name": "local-test", "version": "1"},
    })


def _messages(repo, messages):
    source = io.BytesIO(b"".join(
        json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n"
        for message in messages
    ))
    destination = io.BytesIO()
    assert serve(repo, source, destination) == 0
    return [json.loads(line) for line in destination.getvalue().splitlines()]


def _operational(repo, request):
    return _messages(repo, [
        _initialize(),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        request,
    ])[-1]


def test_reader_returns_exact_bytes_hash_and_redacted_path(tmp_path):
    data = "# 技能\nline two\n".encode("utf-8")
    repo, _ = _fixture(tmp_path, data)
    payload = read_skill(repo, NAME)
    assert payload == {
        "schema_version": 1,
        "skill": NAME,
        "path": f"<repo>/.agents/skills/{NAME}/SKILL.md",
        "body_sha256": hashlib.sha256(data).hexdigest(),
        "body": data.decode("utf-8"),
    }
    assert str(repo) not in json.dumps(payload)


def test_reader_declared_names_match_release_inventory_and_read_all_bodies():
    inventory = {path.parent.name for path in (ROOT / ".agents/skills").glob("*/SKILL.md")}
    assert set(SKILL_NAMES) == inventory
    for name in SKILL_NAMES:
        payload = read_skill(ROOT, name)
        data = (ROOT / ".agents/skills" / name / "SKILL.md").read_bytes()
        assert payload["body_sha256"] == hashlib.sha256(data).hexdigest()
        assert payload["body"].encode("utf-8") == data


@pytest.mark.parametrize("name", ["../secret", "/etc/passwd", "C:\\secret", NAME.upper(),
                                       "other-skill", "implementation-quality/../x", 5, None])
def test_reader_rejects_unknown_names_and_path_injection(tmp_path, name):
    repo, _ = _fixture(tmp_path)
    with pytest.raises(SkillReadDenied):
        read_skill(repo, name)


@pytest.mark.parametrize("data", [b"\xff", b"x" * (MAX_BODY_BYTES + 1)], ids=["invalid-utf8", "oversized"])
def test_reader_rejects_invalid_utf8_and_oversized_body(tmp_path, data):
    repo, _ = _fixture(tmp_path, data)
    with pytest.raises(SkillReadDenied):
        read_skill(repo, NAME)


def test_reader_rejects_missing_or_directory_target(tmp_path):
    repo, target = _fixture(tmp_path)
    target.unlink()
    with pytest.raises(SkillReadDenied):
        read_skill(repo, NAME)
    target.mkdir()
    with pytest.raises(SkillReadDenied):
        read_skill(repo, NAME)


def test_reader_rejects_hard_link(tmp_path):
    repo, target = _fixture(tmp_path)
    os.link(target, tmp_path / "outside-copy")
    with pytest.raises(SkillReadDenied):
        read_skill(repo, NAME)


@pytest.mark.parametrize("component", ["file", "skill-dir", "skills-dir", "agents-dir", "root"])
def test_reader_rejects_symlink_escape_before_read(tmp_path, component, monkeypatch):
    repo, target = _fixture(tmp_path)
    outside = tmp_path / "outside"
    if component == "file":
        outside.write_bytes(b"DO-NOT-RETURN-SECRET")
        target.unlink()
        link, destination = target, outside
    else:
        link = {
            "skill-dir": target.parent,
            "skills-dir": target.parent.parent,
            "agents-dir": repo / ".agents",
            "root": repo,
        }[component]
        link.rename(outside)
        destination = outside
    try:
        link.symlink_to(destination, target_is_directory=component != "file")
    except OSError:
        if os.name != "nt":
            raise
        # Windows directory junctions require no symlink privilege and are
        # also forbidden reparse points. File symlinks need Developer Mode.
        if component == "file":
            # Privilege-free check of Windows' actual reparse-point flag.
            # Directory cases below still exercise real junction escapes.
            from types import SimpleNamespace
            original_lstat = Path.lstat
            monkeypatch.setattr(Path, "lstat", lambda path: SimpleNamespace(
                st_mode=0o100644, st_file_attributes=0x400,
            ) if path == target else original_lstat(path))
            with pytest.raises(SkillReadDenied, match="reparse"):
                read_skill(repo, NAME)
            return
        completed = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(destination)],
                                   capture_output=True, check=False)
        assert completed.returncode == 0, completed.stderr
    with pytest.raises(SkillReadDenied):
        read_skill(repo, NAME)


def test_stdio_initialize_ping_tool_list_and_call(tmp_path):
    repo, _ = _fixture(tmp_path)
    responses = _messages(repo, [
        _initialize(),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        _request(2, "ping"),
        _request(3, "tools/list"),
        _request(4, "tools/call", {"name": "read_skill", "arguments": {"name": NAME}}),
    ])
    assert [row["id"] for row in responses] == [1, 2, 3, 4]
    assert responses[0]["result"]["protocolVersion"] == "2025-11-25"
    assert responses[0]["result"]["capabilities"] == {"tools": {}}
    assert responses[1]["result"] == {}
    tools = responses[2]["result"]["tools"]
    assert len(tools) == 1 and tools[0]["name"] == "read_skill"
    assert set(tools[0]["inputSchema"]["properties"]["name"]["enum"]) == set(SKILL_NAMES)
    assert tools[0]["inputSchema"]["additionalProperties"] is False
    result = responses[3]["result"]
    assert result["isError"] is False
    assert json.loads(result["content"][0]["text"])["skill"] == NAME


def test_protocol_version_negotiates_supported_version(tmp_path):
    repo, _ = _fixture(tmp_path)
    assert _messages(repo, [_initialize("2025-06-18")])[0]["result"]["protocolVersion"] == "2025-06-18"
    assert _messages(repo, [_initialize("2099-01-01")])[0]["result"]["protocolVersion"] == "2025-11-25"


def test_tool_calls_require_initialized_session(tmp_path):
    repo, _ = _fixture(tmp_path)
    call = _request(3, "tools/call", {"name": "read_skill", "arguments": {"name": NAME}})
    assert "error" in _messages(repo, [call])[0]
    assert "error" in _messages(repo, [_initialize(), call])[-1]


@pytest.mark.parametrize("method,params", [
    ("tools/call", {"name": "read_anything", "arguments": {"name": NAME}}),
    ("tools/call", {"name": "read_skill", "arguments": {"name": NAME, "path": "outside"}}),
    ("tools/call", {"name": "read_skill", "arguments": {}}),
    ("tools/call", {"name": "read_skill", "arguments": []}),
    ("tools/call", {"name": "read_skill", "arguments": {"name": NAME}, "extra": True}),
    ("tools/list", {"extra": True}),
    ("resources/read", {"uri": "file:///outside"}),
])
def test_unknown_tools_methods_and_extra_arguments_are_denied(tmp_path, method, params):
    repo, _ = _fixture(tmp_path)
    response = _operational(repo, _request(3, method, params))
    assert "error" in response
    assert "outside" not in json.dumps(response)


def test_tool_execution_denial_is_mcp_error_content(tmp_path):
    repo, _ = _fixture(tmp_path)
    response = _operational(repo, _request(3, "tools/call", {
        "name": "read_skill", "arguments": {"name": "../secret"},
    }))
    assert response["result"]["isError"] is True
    assert response["result"]["content"][0]["type"] == "text"
    assert "secret" not in json.dumps(response)


@pytest.mark.parametrize("raw", [b"not json\n", b"[]\n", b"\xff\n",
    b'{"jsonrpc":"2.0","id":2,"id":3,"method":"ping"}\n',
    b'{"jsonrpc":"2.0","id":true,"method":"ping"}\n',
    b'{"jsonrpc":"2.0","id":NaN,"method":"ping"}\n',
    b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}\n'])
def test_malformed_inputs_are_bounded_jsonrpc_errors(tmp_path, raw):
    repo, _ = _fixture(tmp_path)
    destination = io.BytesIO()
    assert serve(repo, io.BytesIO(raw), destination) == 0
    response = json.loads(destination.getvalue())
    assert response["jsonrpc"] == "2.0" and "error" in response


def test_oversized_line_fails_closed_without_draining_unbounded_stream(tmp_path):
    repo, _ = _fixture(tmp_path)
    source = io.BytesIO(b"x" * (MAX_LINE_BYTES + 2) + b"\n")
    destination = io.BytesIO()
    assert serve(repo, source, destination) != 0
    assert source.tell() <= MAX_LINE_BYTES + 1
    assert "error" in json.loads(destination.getvalue())


def test_unterminated_eof_message_is_denied(tmp_path):
    repo, _ = _fixture(tmp_path)
    destination = io.BytesIO()
    assert serve(repo, io.BytesIO(b'{"jsonrpc":"2.0","id":2,"method":"ping"}'), destination) == 1
    assert json.loads(destination.getvalue())["error"]["code"] == -32700


def test_tool_calls_are_bounded_per_probe_session(tmp_path):
    repo, _ = _fixture(tmp_path)
    messages = [_initialize(), {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    messages.extend(_request(index + 2, "tools/call", {"name": "read_skill", "arguments": {"name": NAME}})
                    for index in range(MAX_TOOL_CALLS + 1))
    responses = _messages(repo, messages)
    assert all(row["result"]["isError"] is False for row in responses[1:-1])
    assert responses[-1]["result"]["isError"] is True


def test_opened_other_file_is_denied_before_body_read(tmp_path, monkeypatch):
    import tools.skill_probe_reader as reader
    repo, _ = _fixture(tmp_path)
    outside = tmp_path / "outside-secret"
    outside.write_bytes(b"DO-NOT-RETURN-SECRET")
    monkeypatch.setattr(reader, "_open_skill", lambda *args: os.open(outside, os.O_RDONLY))
    with pytest.raises(SkillReadDenied, match="before read"):
        read_skill(repo, NAME)


def test_target_change_between_validation_and_open_is_denied(tmp_path, monkeypatch):
    import tools.skill_probe_reader as reader
    repo, target = _fixture(tmp_path)
    original = reader._open_skill
    def changed_open(*args):
        target.write_bytes(b"replacement-content-with-different-size")
        return original(*args)
    monkeypatch.setattr(reader, "_open_skill", changed_open)
    with pytest.raises(SkillReadDenied, match="before read"):
        read_skill(repo, NAME)


def test_body_mutation_during_read_is_denied(tmp_path, monkeypatch):
    import tools.skill_probe_reader as reader
    repo, target = _fixture(tmp_path)
    original = reader.os.fdopen
    class ChangedRead:
        def __init__(self, descriptor, mode):
            self.stream = original(descriptor, mode)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.stream.close()
        def fileno(self):
            return self.stream.fileno()
        def read(self, limit):
            data = self.stream.read(limit)
            target.write_bytes(b"changed-body-with-different-size")
            return data
    monkeypatch.setattr(reader.os, "fdopen", ChangedRead)
    with pytest.raises(SkillReadDenied, match="during read"):
        read_skill(repo, NAME)


def test_notifications_never_emit_responses_or_execute_tools(tmp_path):
    repo, _ = _fixture(tmp_path)
    responses = _messages(repo, [
        _initialize(),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 4}},
        {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "read_skill", "arguments": {"name": NAME}}},
    ])
    assert len(responses) == 1


def test_real_cli_eof_has_only_mcp_output_and_no_files(tmp_path):
    repo, _ = _fixture(tmp_path)
    before = sorted((path.relative_to(repo).as_posix(), path.read_bytes())
                    for path in repo.rglob("*") if path.is_file())
    messages = [_initialize(), {"jsonrpc": "2.0", "method": "notifications/initialized"},
                _request(3, "tools/call", {"name": "read_skill", "arguments": {"name": NAME}})]
    completed = subprocess.run(
        [sys.executable, "-B", str(ROOT / "tools/skill_probe_reader.py"), "--root", str(repo)],
        input=b"".join(json.dumps(row).encode() + b"\n" for row in messages),
        capture_output=True, timeout=10, check=False,
    )
    assert completed.returncode == 0 and completed.stderr == b""
    responses = [json.loads(row) for row in completed.stdout.splitlines()]
    assert len(responses) == 2
    assert responses[-1]["result"]["isError"] is False
    after = sorted((path.relative_to(repo).as_posix(), path.read_bytes())
                   for path in repo.rglob("*") if path.is_file())
    assert after == before


def test_cli_invalid_root_exits_without_stdout_logs_or_state(tmp_path):
    completed = subprocess.run(
        [sys.executable, "-B", str(ROOT / "tools/skill_probe_reader.py"), "--root", str(tmp_path / "missing")],
        input=b"", capture_output=True, timeout=10, check=False,
    )
    assert completed.returncode == 2
    assert completed.stdout == completed.stderr == b""
    assert list(tmp_path.iterdir()) == []
