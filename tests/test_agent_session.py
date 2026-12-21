"""Exercise the public receiver independently of either native host."""
from dataclasses import replace
from hashlib import sha256

import pytest

from tools.agent_session import Session, Trace, Read
from tools.host_capabilities import Observation, load_policy, Policy


def start(**options):
    return Session(
        "demand-1", "candidate-7", "future-client", "3.1", "small",
        instructions={"design": b"Before: test the receiver."}, **options,
    )


def capture(session, **changes):
    sample = Trace(
        scope=session.scope, discovery=True, workspace_unchanged=True, allowed_tools=True,
        reads=(Read("design", sha256(b"Before: test the receiver.").hexdigest(), True),),
        messages=("  original\n",), terminal="  original\n", problems=(),
    )
    return replace(sample, **changes)


def test_scope_is_pinned_before_dispatch_and_only_original_text_reaches_consumer():
    source = {"guide": b"original"}
    s = Session("case", "rev", "third", "v1", "model", instructions=source)
    source["guide"] = b"edited"
    assert s.instructions["guide"] == b"original"
    with pytest.raises(TypeError):
        s.instructions["guide"] = b"edited"
    assert "dispatching" in s.progress("dispatching")
    receipt = capture(s, reads=(Read("guide", sha256(b"original").hexdigest(), True),))
    assert s.finish(receipt).text == "  original\n"
    with pytest.raises(ValueError):
        s.finish(receipt)


@pytest.mark.parametrize("problem", [
    "missing", "wrong-body", "late", "extra", "malformed", "changed", "terminal",
    "tool", "discovery", "unreported", "multiple", "scope", "whitespace",
])
def test_unverified_native_output_produces_no_delivery(problem):
    s = start()
    read = capture(s).reads[0]
    wrong = {
        "missing": {"reads": ()}, "wrong-body": {"reads": (replace(read, digest="f"*64),)},
        "late": {"reads": (replace(read, before_text=False),)},
        "extra": {"reads": (read, replace(read, name="another"))},
        "malformed": {"problems": ("unknown-event",)},
        "changed": {"workspace_unchanged": False}, "terminal": {"terminal": None},
        "tool": {"allowed_tools": False}, "discovery": {"discovery": False},
        "unreported": {"messages": ()}, "multiple": {"messages": ("I will read", "  original\n")},
        "scope": {"scope": start().scope}, "whitespace": {"terminal": "original"},
    }
    s.progress("checking")
    decision = s.finish(capture(s, **wrong[problem]))
    assert not decision.report["ready"] and decision.report["problems"]
    assert decision.text is None and "original" not in str(decision.report)
    with pytest.raises(ValueError):
        s.finish(capture(s))


def test_additive_policy_needs_an_independently_bound_observation():
    policy = Policy(load_policy().required, {"future-client": ["local_only"]})
    s = start(policy=policy)
    assert s.finish(capture(s)).text is None
    s = start(policy=policy)
    proof = Observation(s.scope, "local_only", True)
    assert s.finish(capture(s, extra=(proof,))).text == "  original\n"


@pytest.mark.parametrize("instructions", [{"": b"x"}, {"valid": b""}, {"guide": "self-reported"}, None])
def test_missing_instruction_source_stops_before_dispatch(instructions):
    with pytest.raises(ValueError):
        Session("case", "rev", "third", "v1", "model", instructions=instructions)


def test_invalid_adapter_input_cannot_enter_the_receiver():
    for patch in ({"extra": []}, {"reads": (Read([], "changed", True),)}):
        session = start()
        with pytest.raises(ValueError):
            session.finish(capture(session, **patch))


def test_product_dispatch_requires_observed_context_and_semantic_verification():
    session = start()
    calls = []
    def observe(scope, instructions):
        assert scope == session.scope
        assert instructions["design"] == b"Before: test the receiver."
        calls.append("observed")
        return capture(session)

    result = session.dispatch(observe=observe, verify=lambda run, text: run == session.run and "original" in text)
    assert calls == ["observed"] and result.text == "  original\n"
    with pytest.raises(ValueError):
        session.dispatch(observe=observe, verify=lambda run, text: True)
    assert calls == ["observed"]
    session = start()
    denied = session.dispatch(observe=observe, verify=lambda run, text: False)
    assert not denied.report["ready"] and denied.text is None


def test_interrupted_dispatch_and_bad_trace_cannot_be_retried_or_sent_to_a_reviewer():
    session = start()
    def unavailable(*args):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        session.dispatch(observe=unavailable, verify=lambda *args: True)
    with pytest.raises(ValueError):
        session.finish(capture(session))

    session = start()
    decision = session.dispatch(observe=lambda *_: capture(session, messages=("unfinished", "done")),
                                verify=unavailable)
    assert decision.text is None
