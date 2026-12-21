"""Observe a one-shot delivery from the consuming project's side."""

from dataclasses import replace
import json

import pytest

from tools.agent_exchange import Receiver, Run, encode
from tools.delivery import Check, Task


TASK = Task("museum", "exhibit", 4, "Show hours", (Check("hours", "editor", "runtime", "calendar", "visitor"),))
RUN = Run.new(TASK.pin, "revision-9")
BODY = '  時間表 🌐\r\n{"passed": false}\u2028ready\n'
RESULT = encode(RUN, "result", BODY)


def observed(run, text):
    return (run, text) == (RUN, BODY)


def test_receiver_delivers_the_exact_text_once_after_eof():
    checks = []
    receiver = Receiver(RUN, verify=lambda run, text: checks.append((run, text)) or observed(run, text))
    assert receiver.feed(encode(RUN, "progress", "working")) is None
    assert receiver.feed(encode(RUN, "progress", "checking", sequence=2)) is None
    wire = encode(RUN, "result", BODY, sequence=3)
    assert len(wire.splitlines()) == 1
    assert json.loads(wire) == {
        "schema_version": 1, "pin": TASK.pin, "candidate": RUN.candidate, "run_id": RUN.run_id,
        "sequence": 3, "kind": "result", "text": BODY,
    }
    assert receiver.feed(wire) is None
    assert checks == []
    assert receiver.finish() == BODY
    assert checks == [(RUN, BODY)]
    with pytest.raises(ValueError):
        receiver.finish()
    with pytest.raises(ValueError):
        receiver.feed(RESULT)


def test_single_result_without_progress():
    receiver = Receiver(RUN, verify=observed)
    receiver.feed(RESULT)
    assert receiver.finish() == BODY


@pytest.mark.parametrize("other", [
    Run.new(TASK.pin, RUN.candidate),
    replace(RUN, candidate="revision-10"),
    replace(RUN, pin=replace(TASK, revision=5).pin),
])
def test_old_result_cannot_supply_receiver_identity(other):
    receiver = Receiver(other, verify=observed)
    with pytest.raises(ValueError):
        receiver.feed(RESULT)


@pytest.mark.parametrize("kind", ["blocked", "progress", None])
def test_unfinished_or_blocked_cannot_be_reopened(kind):
    receiver = Receiver(RUN, verify=lambda *_: pytest.fail("no result to verify"))
    if kind:
        receiver.feed(encode(RUN, kind, BODY))
    with pytest.raises(ValueError):
        receiver.finish()
    with pytest.raises(ValueError):
        receiver.feed(encode(RUN, "result", BODY, sequence=2 if kind else 1))


@pytest.mark.parametrize("before,invalid", [
    ([], encode(RUN, "result", BODY, sequence=2)),
    (["progress"], RESULT),
    (["progress"], encode(RUN, "progress", "again")),
    (["result"], RESULT),
    (["result"], encode(RUN, "progress", "after", sequence=2)),
    (["result"], encode(RUN, "result", BODY, sequence=2)),
    (["result"], "junk"),
    (["blocked"], encode(RUN, "result", BODY, sequence=2)),
], ids=[
    "gap", "repeated-sequence", "progress-replay", "duplicate-result",
    "late-progress", "second-result", "trailing-junk", "result-after-block",
])
def test_unexpected_records_poison_the_whole_stream(before, invalid):
    receiver = Receiver(RUN, verify=observed)
    for index, kind in enumerate(before, 1):
        receiver.feed(encode(RUN, kind, BODY, sequence=index))
    with pytest.raises(ValueError):
        receiver.feed(invalid)
    with pytest.raises(ValueError):
        receiver.finish()


@pytest.mark.parametrize("invalid", [
    "preface" + RESULT, RESULT + "suffix", RESULT + RESULT,
    '{"k\\u0069nd":"progress",' + RESULT[1:], "{}", "[]", "null", None, RESULT.encode(),
    *[json.dumps({**json.loads(RESULT), **change}) for change in (
        {"passed": True}, {"schema_version": 2}, {"schema_version": True}, {"schema_version": 1.0},
        {"sequence": 1.0}, {"sequence": True}, {"kind": "done"}, {"kind": []},
        {"text": "\ud800"}, {"text": False}, {"text": " \n"}, {"text": float("nan")},
    )],
], ids=[
    "preamble", "suffix", "concatenated", "duplicate-kind", "empty", "array", "null", "none", "bytes",
    "self-verdict", "version", "bool-version", "float-version", "float-sequence", "bool-sequence",
    "unknown-kind", "array-kind", "surrogate", "bool-text", "empty-text", "nan",
])
def test_wire_must_be_one_complete_strict_object(invalid):
    receiver = Receiver(RUN, verify=observed)
    with pytest.raises(ValueError):
        receiver.feed(invalid)
    with pytest.raises(ValueError):
        receiver.feed(RESULT)
    with pytest.raises(ValueError):
        receiver.finish()


@pytest.mark.parametrize("verdict", [True, 1, "yes", False, None])
def test_only_exact_positive_verification_of_matching_text_releases_data(verdict):
    receiver = Receiver(RUN, verify=lambda run, text: observed(run, text) and verdict)
    receiver.feed(encode(RUN, "result", BODY.rstrip()) if verdict is True else RESULT)
    with pytest.raises(ValueError):
        receiver.finish()


def test_verification_error_consumes_the_terminal_record():
    def disconnected(run, text):
        raise ConnectionError

    receiver = Receiver(RUN, verify=disconnected)
    receiver.feed(RESULT)
    with pytest.raises(ConnectionError):
        receiver.finish()
    with pytest.raises(ValueError):
        receiver.finish()


def test_sender_rejects_invalid_shapes_before_transport():
    for field in ("pin", "candidate", "run_id"):
        with pytest.raises(ValueError):
            replace(RUN, **{field: " "})
    for kind, text, sequence in (("done", "x", 1), ("result", "", 1), ("blocked", "x", 0), ("progress", "x", True)):
        with pytest.raises(ValueError):
            encode(RUN, kind, text, sequence=sequence)
