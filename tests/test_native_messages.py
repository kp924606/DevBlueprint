import json

import pytest

from tools.native_messages import Messages, inspect_messages


def stream(*rows):
    return "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)


def assistant(*parts):
    blocks = [{"type": "text", "text": text} for text in parts]
    return {"type": "assistant", "message": {"role": "assistant", "content": blocks}}


ANSWER = assistant("ok")
RESULT = {"type": "result", "subtype": "success", "result": "ok"}
START = ({"type": "thread.started"}, {"type": "turn.started"})
END = {"type": "turn.completed"}
READ = {"readToolCall": {"args": {"path": "file"}, "result": {"success": {"content": "body"}}},
        "toolCallId": "read"}
CALL = {"type": "tool_call", "subtype": "completed", "call_id": "read", "tool_call": READ}


def message(phase="completed", text="ok", key="m"):
    return {"type": "item." + phase, "item": {"type": "agent_message", "id": key, "text": text}}


def test_cursor_preserves_text_blocks_and_ignores_native_status():
    text = "  α\u2028β\r\n"
    raw = stream(
        {"type": "system", "subtype": "init"}, {"type": "user", "message": {"role": "user"}},
        {"type": "status", "message": "busy"}, {"type": "thinking", "text": "thinking"},
        {"type": "progress", "message": "checking"}, CALL, assistant(text[:3], text[3:]),
        dict(RESULT, result=text),
    )
    assert inspect_messages("cursor", raw) == Messages((text,), text, ())


@pytest.mark.parametrize("trace", [
    [RESULT], [ANSWER], [RESULT, ANSWER], [ANSWER, RESULT, RESULT], [ANSWER, RESULT, ANSWER],
    [ANSWER, dict(RESULT, result="ok ")], [ANSWER, dict(RESULT, is_error=True)],
    [assistant("ok"), assistant("ok"), RESULT], [assistant(" "), dict(RESULT, result=" ")],
    [dict(ANSWER, message=dict(ANSWER["message"], role="user")), RESULT],
    [dict(ANSWER, message={"content": "intro"}), ANSWER, RESULT],
    [dict(ANSWER, message={"content": [{"type": "other", "text": "intro"}]}), ANSWER, RESULT],
    [{"type": "text", "text": "intro"}, ANSWER, RESULT],
    [{"type": "message", "role": "assistant", "text": "intro"}, ANSWER, RESULT],
    [{"type": "progress", "message": ANSWER["message"]}, ANSWER, RESULT],
    [{"type": "error"}, ANSWER, RESULT], [ANSWER, RESULT, {"type": "tool_call"}],
])
def test_cursor_rejects_ambiguous_or_unfinished_output(trace):
    assert inspect_messages("cursor", stream(*trace)).problems


def test_cursor_early_message_cannot_be_superseded():
    raw = stream(assistant("intro"), {"type": "tool_call"}, ANSWER, RESULT)
    result = inspect_messages("cursor", raw)
    assert result.texts == ("intro", "ok") and result.terminal == "ok" and result.problems


def test_codex_counts_one_native_lifecycle():
    raw = stream(*START, message("started", ""), message("updated", " o"), message(text=" ok\n"), END)
    assert inspect_messages("codex", raw) == Messages((" ok\n",), " ok\n", ())


@pytest.mark.parametrize("trace", [
    [message(), END], [*START, message()], [*START, END], [*START, END, message()],
    [*START, message("started"), END], [*START, message(), message(key="later"), END],
    [*START, message(), message("updated"), END], [*START, message(), END, END],
    [*START, message("updated", "intro"), message(), END], [*START, message(key=""), END],
    [*START, message("started", "", key="other"), message(), END],
    [*START, message(), {"type": "turn.failed"}], [*START, message(text=[]), END],
])
def test_codex_rejects_partial_reordered_or_ambiguous_lifecycle(trace):
    assert inspect_messages("codex", stream(*trace)).problems


@pytest.mark.parametrize("prefix", [
    'not-json', 'null', '{"type":[]}', '{"type":"status","x":NaN}',
    '{"type":"status","data":{"k":"private","k":2}}', '{"type":"assistant","type":"status"}',
])
def test_untrusted_json_cannot_add_or_replace_evidence(prefix):
    observed = inspect_messages("cursor", prefix + "\n" + stream(ANSWER, RESULT))
    assert observed.problems and "private" not in repr(observed.problems)


def test_unknown_format_requires_adapter():
    assert inspect_messages("other", stream(ANSWER, RESULT)).problems


def test_single_fragment_is_not_a_complete_cursor_answer():
    raw = stream(dict(ANSWER, partial=True), RESULT)
    assert inspect_messages("cursor", raw).problems


def test_native_sessions_cannot_be_spliced():
    cursor = stream(dict(ANSWER, session_id="first"), dict(RESULT, session_id="second"))
    assert inspect_messages("cursor", cursor).problems
    codex = stream(dict(START[0], thread_id="first"), START[1], message(), dict(END, thread_id="second"))
    assert inspect_messages("codex", codex).problems


@pytest.mark.parametrize("trace", [
    [CALL, {"type": "tool_result", "call_id": "foreign"}, ANSWER, RESULT],
    [{**CALL, "tool_call": None, "metadata": READ}, ANSWER, RESULT],
    [dict(CALL, metadata=READ), ANSWER, RESULT],
    [dict(CALL, tool_call=dict(READ, error="secret")), ANSWER, RESULT],
    [dict(CALL, tool_call=dict(READ, toolCallId="other")), ANSWER, RESULT],
    [dict(CALL, tool_call=dict(READ, otherToolCall={})), ANSWER, RESULT],
    [dict(ANSWER, subtype="error"), RESULT],
    [dict(ANSWER, message=dict(ANSWER["message"], partial=True)), RESULT],
    [ANSWER, dict(RESULT, partial=True)],
    [{"type": "status", "message": {"content": [{"type": "text", "text": "secret"}]}}, ANSWER, RESULT],
])
def test_cursor_error_or_ambiguous_envelope_is_sticky(trace):
    problems = inspect_messages("cursor", stream(*trace)).problems
    assert problems and "secret" not in repr(problems)


def test_codex_mcp_start_is_unique():
    call = {"type": "mcp_tool_call", "id": "r"}
    begin = {"type": "item.started", "item": call}
    end = {"type": "item.completed", "item": call}
    assert not inspect_messages("codex", stream(*START, begin, end, message(), END)).problems
    assert inspect_messages("codex", stream(*START, begin, begin, end, message(), END)).problems


def test_codex_message_error_blocks_even_with_a_successful_turn():
    failed = message()
    failed["item"]["error"] = {"message": "secret"}
    problems = inspect_messages("codex", stream(*START, failed, END)).problems
    assert problems and "secret" not in repr(problems)
