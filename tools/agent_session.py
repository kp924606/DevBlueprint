"""Receiver-side instruction binding and one-shot verification for a host adapter."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from types import MappingProxyType

from tools.agent_exchange import Receiver, Run, encode
from tools.host_capabilities import Observation, Policy, Scope, assess, load_policy


@dataclass(frozen=True)
class Read:
    name: str
    digest: str
    before_text: bool


@dataclass(frozen=True)
class Trace:
    """Construct only from trusted observations, never from the producer's claims."""

    scope: Scope
    discovery: bool
    workspace_unchanged: bool
    allowed_tools: bool
    reads: tuple[Read, ...]
    messages: tuple[str, ...] = field(repr=False)
    terminal: str | None = field(repr=False)
    problems: tuple[str, ...]
    extra: tuple[Observation, ...] = ()


@dataclass(frozen=True)
class Decision:
    report: dict[str, object]
    text: str | None = field(repr=False)


class Session:
    """One attempt. Pin independently selected instruction bytes before dispatch."""

    def __init__(
        self, pin: str, candidate: str, host: str, version: str, model: str, *,
        instructions: Mapping[str, bytes], policy: Policy | None = None, allow_empty: bool = False,
    ):
        if not isinstance(instructions, Mapping):
            raise ValueError("Expected a verified instruction inventory")
        frozen = dict(instructions)
        if (not frozen and allow_empty is not True) or any(
            type(key) is not str or not key.strip() or type(body) is not bytes or not body.strip()
            for key, body in frozen.items()
        ):
            raise ValueError("Supply each selected source and its complete bytes")
        self.instructions = MappingProxyType(frozen)
        self.policy = load_policy() if policy is None else policy
        if type(self.policy) is not Policy:
            raise ValueError("Expected a validated policy")
        self.run = Run.new(pin, candidate)
        self.scope = Scope(host, version, model, candidate, self.run.run_id)
        self._used = False
        self._sequence = 1
        self._verified = None
        self._receiver = Receiver(self.run, verify=lambda run, text: (
            run == self.run and text == self._verified
        ))

    def progress(self, text: str) -> str:
        """Only the coordinator can report progress on this separate channel."""
        if self._used:
            raise ValueError("Closed session")
        frame = encode(self.run, "progress", text, sequence=self._sequence)
        self._receiver.feed(frame)
        self._sequence += 1
        return frame

    def _begin(self):
        if self._used:
            raise ValueError("Start a fresh session after any outcome")
        self._used = True

    def dispatch(
        self, *, observe: Callable[[Scope, Mapping[str, bytes]], Trace],
        verify: Callable[[Run, str], bool],
    ) -> Decision:
        """Run one trusted adapter. Release a product result only with independent approval."""
        self._begin()
        if not callable(observe) or not callable(verify):
            raise ValueError("Provide a trusted adapter and independent reviewer")
        return self._decide(observe(self.scope, self.instructions), verify)

    def finish(self, trace: Trace) -> Decision:
        """Check the transport only. This cannot certify the content of a product answer."""
        self._begin()
        return self._decide(trace, None)

    def _decide(self, trace: Trace, verify: Callable[[Run, str], bool] | None) -> Decision:
        if (type(trace) is not Trace or type(trace.reads) is not tuple or type(trace.extra) is not tuple
                or not all(type(r) is Read and type(r.name) is str for r in trace.reads)
                or type(trace.messages) is not tuple or type(trace.problems) is not tuple):
            raise ValueError("Missing native event evidence")
        expected = {key: sha256(body).hexdigest() for key, body in self.instructions.items()}
        matched = {r.name for r in trace.reads} == set(expected) and all(
            type(r.digest) is str and r.digest == expected.get(r.name) for r in trace.reads
        )
        single = (len(trace.messages) == 1 and type(trace.messages[0]) is str
                  and bool(trace.messages[0].strip()))
        facts = {
            "discovery": trace.discovery,
            "selected_body": matched,
            "read_before_text": matched and all(r.before_text is True for r in trace.reads),
            "single_response": single,
            "terminal_match": single and type(trace.terminal) is str and trace.terminal == trace.messages[0],
            "allowed_tools": trace.allowed_tools,
            "workspace_unchanged": trace.workspace_unchanged,
        }
        rows = [Observation(trace.scope, key, value) for key, value in facts.items()]
        report = assess(self.scope, observe=lambda: (*rows, *trace.extra), policy=self.policy)
        if trace.problems:
            report["ready"] = False
            report["problems"].append("native-protocol-or-task-failure")
        if report["ready"] and verify is not None and verify(self.run, trace.terminal) is not True:
            report["ready"] = False
            report["problems"].append("independent-review-failed")
        if not report["ready"]:
            self._receiver.feed(encode(self.run, "blocked", "unverified", sequence=self._sequence))
            return Decision(report, None)

        # Compare the terminal from the host with the observed message at EOF.
        self._verified = trace.messages[0]
        try:
            self._receiver.feed(encode(self.run, "result", trace.terminal, sequence=self._sequence))
            return Decision(report, self._receiver.finish())
        finally:
            self._verified = None
