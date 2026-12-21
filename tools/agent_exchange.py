"""Separate coordinator updates from a verified, single-use result.

Before dispatch the consumer creates and retains one Run and one Receiver.
Give the producer that run's identity, never reconstruct it from an incoming
message. After interruption start a fresh run. The ID correlates observations
and conveys no authority. Progress here is out of band. Never reclassify an
assistant preamble as progress to conceal a violation in the native trace.
"""

from collections.abc import Callable
from dataclasses import dataclass
import json
import secrets
from typing import Literal


Kind = Literal["progress", "blocked", "result"]


def _text(value: object) -> bool:
    return type(value) is str and bool(value.strip()) and bool(value.encode("utf-8"))


@dataclass(frozen=True)
class Run:
    pin: str
    candidate: str
    run_id: str

    def __post_init__(self):
        if not all(map(_text, (self.pin, self.candidate, self.run_id))):
            raise ValueError("Expected nonempty scope, candidate and run ID")

    @classmethod
    def new(cls, pin: str, candidate: str) -> "Run":
        return cls(pin, candidate, secrets.token_hex(32))


def _frame(run: Run, kind: Kind, text: str, sequence: int) -> dict[str, object]:
    if type(run) is not Run or type(sequence) is not int or sequence < 1:
        raise ValueError("Expected a run and positive integer sequence")
    if type(kind) is not str or kind not in ("progress", "blocked", "result") or not _text(text):
        raise ValueError("Invalid message kind or text")
    return {
        "schema_version": 1, "pin": run.pin, "candidate": run.candidate, "run_id": run.run_id,
        "sequence": sequence, "kind": kind, "text": text,
    }


def encode(run: Run, kind: Kind, text: str, *, sequence: int = 1) -> str:
    """Encode a single JSON line without its line terminator."""
    return json.dumps(_frame(run, kind, text, sequence), separators=(",", ":"))


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


class Receiver:
    """Consume records in wire order. Any malformed or late record ends the run."""

    def __init__(self, run: Run, *, verify: Callable[[Run, str], bool]):
        if type(run) is not Run or not callable(verify):
            raise ValueError("Supply the expected run and an independent verifier")
        self._run = run
        self._verify = verify
        self._next = 1
        self._open = True
        self._result: str | None = None

    def feed(self, raw: str) -> None:
        """Accept exactly one record without forwarding any unverified text."""
        if not self._open:
            self._result = None
            raise ValueError("Record after terminal or rejected input")
        self._open = False
        if type(raw) is not str:
            raise ValueError("Expected a JSON string")
        try:
            row = json.loads(raw, object_pairs_hook=_unique_fields)
        except (ValueError, RecursionError):
            raise ValueError("Invalid JSON record") from None
        if (type(row) is not dict or type(row.get("schema_version")) is not int
                or type(row.get("sequence")) is not int):
            raise ValueError("Invalid message schema")
        kind, text = row.get("kind"), row.get("text")
        if row != _frame(self._run, kind, text, self._next):
            raise ValueError("Unexpected fields, run identity or sequence")
        if kind == "progress":
            self._next += 1
            self._open = True
        elif kind == "result":
            self._result = text

    def finish(self) -> str:
        """Call only at EOF. Verify the exact run and text against independent evidence."""
        self._open = False
        result, self._result = self._result, None
        if result is None or self._verify(self._run, result) is not True:
            raise ValueError("No independently verified result")
        return result
