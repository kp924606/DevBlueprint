import json

import pytest

from tools.answer_stream import answer


def stream(*rows):
    return "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)


TEXT = '  僅說明 "command_execution"、"tool_call"\u2028\n'
BLOCK = {"type": "text", "text": TEXT}
MESSAGE = {"type": "assistant", "message": {"role": "assistant", "content": [BLOCK]}}
FINAL = {"type": "result", "subtype": "success", "is_error": False, "result": TEXT}
START = ({"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"})
ITEM = {"id": "a", "type": "agent_message", "text": TEXT}
DONE = {"type": "item.completed", "item": ITEM}
END = {"type": "turn.completed", "usage": {"input_tokens": 37, "output_tokens": 4}}


def test_cursor_keeps_original_answer_and_ordinary_metadata():
    raw = stream(
        {"type": "system", "subtype": "init", "model": "auto", "session_id": "r", "mcpServers": []},
        {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "ask"}]}},
        {"type": "thinking", "subtype": "delta", "text": "working"},
        {"type": "status", "message": "busy"},
        MESSAGE, dict(FINAL, duration_ms=90, usage={"inputTokens": 23}),
    )
    assert answer("cursor", raw) == TEXT


def test_codex_single_lifecycle_with_reasoning():
    raw = stream(
        *START, {"type": "item.completed", "item": {"type": "reasoning", "id": "r", "text": "a"}},
        {"type": "item.started", "item": dict(ITEM, text="")},
        {"type": "item.updated", "item": dict(ITEM, text=TEXT[:3])}, DONE, END,
    )
    assert answer("codex", raw) == TEXT


@pytest.mark.parametrize("extra", [
    {"type": "tool_call", "call_id": "r", "subtype": "started",
     "tool_call": {"readToolCall": {"args": {"path": "secret"}}}},
    {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result"}]}},
    {"type": "system", "subtype": "init", "extra": {"cmd": "secret"}},
    {"type": "status", "message": {"command": "secret"}},
    {"type": "status", "subtype": "command_execution"},
    {"type": "thinking", "command_execution": "secret"},
    {"type": "progress", "metadata": [{"type": "write", "path": "secret"}]},
    {"type": "assistant", "message": {"content": [dict(BLOCK, text=" ")]}},
    {"type": "assistant", "message": {"content": [dict(BLOCK, text="secret")]}},
    {"type": "unknown"},
])
def test_cursor_never_discards_an_extra_message_or_action(extra):
    with pytest.raises(ValueError) as error:
        answer("cursor", stream(extra, MESSAGE, FINAL))
    assert "secret" not in str(error.value)


@pytest.mark.parametrize("modified", [
    dict(ITEM, type="mcp_tool_call", tool="read_skill"),
    dict(ITEM, type="command_execution", command="secret"),
    dict(ITEM, type="file_change", changes=[]),
    dict(ITEM, type="reasoning", id="r", content=[{"command": "secret"}]),
    dict(ITEM, type="reasoning", id="r", tool_calls=[]),
    dict(ITEM, type="reasoning", id="r", exit_code=0),
    dict(ITEM, type="reasoning"),
])
def test_codex_never_discards_an_extra_item_or_reused_identity(modified):
    with pytest.raises(ValueError) as error:
        answer("codex", stream(*START, dict(DONE, item=modified), DONE, END))
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(("host", "raw"), [
    ("other", stream(MESSAGE, FINAL)),
    ("cursor", stream(MESSAGE, dict(FINAL, result=TEXT.strip()))),
    ("cursor", stream(MESSAGE, dict(FINAL, usage={"command": "secret"}))),
    ("cursor", stream(dict(MESSAGE, message={"content": [dict(BLOCK, tool="secret")]}), FINAL)),
    ("cursor", '{"type":"status","type":"progress"}\n' + stream(MESSAGE, FINAL)),
    ("cursor", stream(MESSAGE, FINAL) + "\nsecret"),
    ("codex", stream(*START, DONE, dict(END, changes=["secret"]))),
    ("codex", stream(*START, DONE, dict(END, usage={"output_tokens": {"command": "secret"}}))),
    ("codex", stream(*START, DONE, dict(END, thread_id="x"))),
    ("codex", stream(*START, dict(DONE, item=dict(ITEM, phase="commentary")), END)),
    ("codex", stream(*START, dict(DONE, item=dict(ITEM, status="tool_call")), END)),
    ("codex", stream(*START, DONE, dict(END, usage={"input_tokens": 10**500}))),
    ("cursor", stream(MESSAGE, {"type": "user", "message": {"role": "user"}}, FINAL)),
    ("codex", stream(*START, DONE, DONE, END)),
])
def test_malformed_stream_never_discloses_private_text(host, raw):
    with pytest.raises(ValueError) as error:
        answer(host, raw)
    assert TEXT not in str(error.value) and "secret" not in str(error.value)
