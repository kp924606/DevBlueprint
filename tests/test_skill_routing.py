"""The selector never gets the evidence. A wrong selection cannot launch the reviewer."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess

import pytest

from tools import prepared_delivery as delivery
from tools import prepared_context as pc
from tools.decision_trials import generate


ROOT = Path(__file__).resolve().parents[1]
NAME = "verification-before-completion"
OTHER = "systematic-debugging"


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data).encode() if isinstance(data, dict) else data
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


@pytest.fixture
def request_data(tmp_path):
    files = {}
    for name in pc.SKILL_NAMES:
        path = f".agents/skills/{name}/SKILL.md"
        files[path] = put(tmp_path / path, (ROOT / path).read_bytes())
    lock = {"schema_version": 1, "algorithm": "sha256", "files": files}
    settings = json.loads((ROOT / "config/prepared-operations.json").read_bytes())
    scopes = generate(ROOT / "config/decision-trials.json", seed=819)
    return dict(root=tmp_path, operation="independent-review", host="cursor", model="auto",
                lock_sha256=put(tmp_path / "release/base-lock.json", lock),
                config_sha256=put(tmp_path / "config/prepared-operations.json", settings),
                scopes=scopes, verify=lambda *_: True)


def response(command, data, fault):
    text = json.dumps(data)
    event = {"type": "assistant", "message": {"role": "assistant",
             "content": [{"type": "text", "text": text}]}}
    stream = [event, {"type": "result", "subtype": "success", "is_error": False, "result": text}]
    if fault == "extra-message":
        stream.insert(0, event)
    if fault == "tool":
        stream.insert(0, {"type": "tool_call"})
    return subprocess.CompletedProcess(command, int(fault == "exit"), "\n".join(map(json.dumps, stream)), "")


@pytest.mark.parametrize("fault", [
    "missing", "missing-other", "wrong", "omitted", "not-boolean", "empty", "unknown", "receipt", "tool", "exit",
    "extra-message", "extra-record", "inventory", "wrong-path", "new-file", "changed", "drift",
    "repeat", "ok",
])
def test_selection_controls_actual_review_launch(monkeypatch, request_data, fault):
    calls = []
    params = request_data
    root = params["root"]
    scopes = params["scopes"]
    if fault in ("missing", "missing-other"):
        name = NAME if fault == "missing" else OTHER
        (root / ".agents/skills" / name / "SKILL.md").unlink()

    def observe(host, command, cwd, timeout):
        assert host == "cursor" and command[command.index("--model")+1] == "auto"
        calls.append(cwd)
        payload = json.loads((cwd / "AGENTS.md").read_text("utf8").splitlines()[-1])
        assert all(key not in repr(command) for key in scopes)
        if len(calls) == 1:
            assert set(payload) == {"receipt", "requests"}
            assert len(payload["requests"]) == 1
            key, intent = next(iter(payload["requests"].items()))
            assert next(iter(scopes.values())).task.goal in intent
            assert all(k not in str(payload) for k in (*scopes, NAME, "observations", "score"))
            inventory = []
            for name in pc.SKILL_NAMES:
                path = f".agents/skills/{name}/SKILL.md"
                header = (cwd / path).read_bytes()
                assert (root / path).read_bytes().startswith(header)
                assert header.endswith(b"---\n") and b"purpose_problem" not in header
                inventory.append({"name": name, "source": path})
            if fault == "inventory":
                inventory[-1] = inventory[0]
            if fault == "wrong-path":
                inventory[0]["source"] = "../external"
            if fault == "new-file":
                (cwd / "unexpected").touch()
            if fault == "changed":
                (cwd / inventory[0]["source"]).write_bytes(b"new")
            if fault == "drift":
                (root / ".agents/skills" / NAME / "SKILL.md").write_bytes(b"other")
            selected = {name: name == NAME for name in pc.SKILL_NAMES}
            if fault == "empty":
                selected[NAME] = False
            if fault == "wrong":
                selected[OTHER] = True
            if fault == "unknown":
                selected["other"] = False
            if fault == "omitted":
                del selected[OTHER]
            if fault == "not-boolean":
                selected[NAME] = 1
            if fault == "repeat":
                selected = [NAME, NAME]
            choices = {key: selected}
            if fault == "extra-record":
                choices["unknown"] = [NAME]
            data = {"receipt": "stale" if fault == "receipt" else payload["receipt"],
                    "inventory": inventory, "selections": choices}
            return response(command, data, fault)
        assert len(calls) == 2 and fault == "ok"
        assert not calls[0].exists() and calls[0] != cwd
        assert list(payload["instructions"]) == [NAME]
        assert payload["instructions"][NAME].encode() == (root / ".agents/skills" / NAME / "SKILL.md").read_bytes()
        assert payload["task"] == {key: scope.question() for key, scope in scopes.items()}
        return response(command, {"receipt": payload["receipt"],
                                  "result": {k: v.expected() for k, v in scopes.items()}}, fault)

    monkeypatch.setattr(delivery.h, "_host_command", lambda root, cwd, host, prompt, model:
                        ("cli", ["cli", "--model", model, prompt]))
    monkeypatch.setattr(delivery.h, "_run_host_process", observe)
    if fault == "ok":
        records = delivery.review(**params)
        assert [v["action"] for v in records.values()].count("accept") == 1
        assert len(calls) == 2
    else:
        with pytest.raises(ValueError):
            delivery.review(**params)
        assert len(calls) == (0 if fault in ("missing", "missing-other") else 1)
    assert all(not cwd.exists() for cwd in calls)


def test_unapproved_routing_changes_require_new_pins(request_data, monkeypatch):
    params = request_data
    path = params["root"] / "config/prepared-operations.json"
    cfg = json.loads(path.read_bytes())
    cfg.pop("routing")
    put(path, cfg)
    monkeypatch.setattr(delivery.h, "_run_host_process", lambda *_: pytest.fail("unapproved launch"))
    with pytest.raises(ValueError):
        delivery.review(**params)


def test_batch_routing_restores_order_without_inventing_skills():
    from tools.skill_routing import classify

    def choose(document):
        packet = json.loads(document.splitlines()[-1])
        first, second = packet["requests"]
        assert list(packet["requests"].values()) == ["read-only inspection", "resume change"]
        assert not any(name.encode() in document for name in pc.SKILL_NAMES)
        return json.dumps({"receipt": packet["receipt"],
                           "inventory": [{"name": n, "source": f".agents/skills/{n}/SKILL.md"}
                                         for n in pc.SKILL_NAMES],
                           "selections": {
                               second: {s: s in ("implementation-quality", "impact-analysis-before-change")
                                        for s in pc.SKILL_NAMES},
                               first: {s: False for s in pc.SKILL_NAMES},
                           }})

    result = classify(("read-only inspection", "resume change"), ask=choose)
    assert result == ((), ("impact-analysis-before-change", "implementation-quality"))


@pytest.mark.parametrize("change", ["renamed", "extra", "missing-end", "empty", "no-start"])
def test_invalid_header_never_exposes_body(request_data, change):
    params = request_data
    root = params["root"]
    rel = f".agents/skills/{OTHER}/SKILL.md"
    path = root / rel
    parts = path.read_bytes().splitlines(keepends=True)
    if change == "renamed":
        parts[1] = b"name: external\n"
    if change == "extra":
        parts.insert(3, b"private: hidden\n")
    if change == "missing-end":
        del parts[3]
    if change == "no-start":
        del parts[0]
    if change == "empty":
        parts[2] = b"description:   \n"
    lock = root / "release/base-lock.json"
    approved = json.loads(lock.read_bytes())
    approved["files"][rel] = put(path, b"".join(parts))
    pin = put(lock, approved)
    with pytest.raises(ValueError):
        pc.metadata(root, pin)


@pytest.mark.parametrize("value", [None, [], {"unknown": "review"}, {"completion-review": " "}])
def test_invalid_even_if_approved_routing_never_launches(request_data, value, monkeypatch):
    params = request_data
    path = params["root"] / "config/prepared-operations.json"
    params["config_sha256"] = put(path, {**json.loads(path.read_bytes()), "routing": value})
    monkeypatch.setattr(delivery.h, "_run_host_process", lambda *_: pytest.fail("unexpected launch"))
    with pytest.raises(ValueError):
        delivery.review(**params)


def test_receiver_owned_review_stays_single_call_with_the_same_fixed_scope(request_data, monkeypatch):
    params = request_data
    params["operation"] = "completion-review"
    scopes = params["scopes"]
    calls = []

    def respond(req, host, model):
        assert req.requires_scope and req.routing is None
        assert [s.name for s in req.sources] == [NAME]
        calls.append(req.operation)
        return json.dumps({"receipt": req.run.run_id,
                           "result": {k: v.expected() for k, v in scopes.items()}})

    monkeypatch.setattr(delivery, "_invoke", respond)
    monkeypatch.setattr(delivery, "select", lambda *_a, **_kw: pytest.fail("unapproved extra call"))
    records = delivery.review(**params)
    assert calls == ["completion-review"]
    assert all(row["acceptance"]["total"] == len(scopes[k].task.checks) for k, row in records.items())
    assert {key: row["action"] for key, row in records.items()} == {
        key: scope.expected()["action"] for key, scope in scopes.items()
    }
