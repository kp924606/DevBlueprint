"""Product commands must wait for trusted input, including for an instant-answer host."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess

import pytest

from tools import prepared_delivery as d


@pytest.fixture
def job(tmp_path):
    root = tmp_path / "product"
    names = ["systematic-debugging", "implementation-quality"]
    files = {}
    for name in names:
        path = root / ".agents/skills" / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(("private\r\n" + name + "\n正文").encode())
        files[path.relative_to(root).as_posix()] = sha256(path.read_bytes()).hexdigest()
    settings = json.dumps({"schema_version": 1, "operations": {"inspect": names}}).encode()
    lock = json.dumps({"schema_version": 1, "algorithm": "sha256", "files": files}).encode()
    for path, raw in [(root / "config/prepared-operations.json", settings), (root / "release/base-lock.json", lock)]:
        path.parent.mkdir(parents=True)
        path.write_bytes(raw)
    return dict(root=root, operation="inspect", host="cursor", model="auto",
                task='private "request"\n診斷', lock_sha256=sha256(lock).hexdigest(),
                config_sha256=sha256(settings).hexdigest())


def test_missing_last_source_prevents_even_starting_the_host(monkeypatch, job):
    (job["root"] / ".agents/skills/implementation-quality/SKILL.md").unlink()
    monkeypatch.setattr(d, "_invoke", lambda *_: pytest.fail("started without last source"))
    with pytest.raises(ValueError):
        d.deliver(**job, verify=lambda *_: True)


@pytest.mark.parametrize("fault", ["none", "extra", "receipt", "changed", "review", "exit", "tool", "duplicate"])
def test_first_possible_answer_is_after_every_verified_source(monkeypatch, job, fault):
    calls, checks, original = [], [], []
    root = job["root"]

    def immediate(host, command, cwd, timeout):
        calls.append(cwd)
        assert cwd != root and not cwd.is_relative_to(root)
        assert "private" not in repr(command)
        assert command[command.index("--model")+1] == "auto"
        packet = json.loads((cwd / "AGENTS.md").read_text("utf8").splitlines()[-1])
        assert packet["task"] == job["task"]
        assert list(packet["instructions"]) == ["systematic-debugging", "implementation-quality"]
        for name, body in packet["instructions"].items():
            assert body.encode() == (root / ".agents/skills" / name / "SKILL.md").read_bytes()
        if fault == "changed":
            (root / "config/prepared-operations.json").write_bytes(b"{}")
        reply = json.dumps({"receipt": "wrong" if fault == "receipt" else packet["receipt"],
                            "result": "exact reply"})
        if fault == "duplicate":
            reply = '{"result":"other",' + reply[1:]
        original.append(reply)
        visible = {"type": "assistant", "message": {"role": "assistant",
                   "content": [{"type": "text", "text": reply}]}}
        rows = [visible, {"type": "result", "subtype": "success", "is_error": False, "result": reply}]
        if fault == "extra":
            rows.insert(0, visible)
        if fault == "tool":
            rows.insert(0, {"type": "tool_call", "subtype": "started"})
        return subprocess.CompletedProcess(command, int(fault == "exit"), "\n".join(map(json.dumps, rows)), "")

    monkeypatch.setattr(d.h, "_run_host_process", immediate)
    monkeypatch.setattr(d.h, "_host_command", lambda root, cwd, host, prompt, model:
                        ("cli", ["cli", "--model", model, prompt]))
    def review(prepared, raw):
        checks.append(raw)
        assert raw == original[0] and prepared.task == job["task"]
        return fault != "review"

    if fault == "none":
        assert d.deliver(**job, verify=review) == original[0]
    else:
        with pytest.raises(ValueError):
            d.deliver(**job, verify=review)
    assert len(calls) == 1 and not calls[0].exists()
    assert len(checks) == int(fault in ("none", "review"))
    assert not (root / "release/evidence").exists()
