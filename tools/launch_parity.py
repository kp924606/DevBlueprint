"""Compare independent representative launches in one coordinator process."""

from collections.abc import Iterable
from hashlib import sha256
import json
from pathlib import Path
from threading import Lock
from typing import NoReturn


def _present(value: object) -> bool:
    return type(value) is str and bool(value.strip())


class LaunchParity:
    """Check the local request before dispatch. Identical inputs cannot prove host behavior."""

    def __init__(self, hosts: Iterable[str], case_id: str):
        names = tuple(hosts)
        if (isinstance(hosts, str) or not names or not all(map(_present, names))
                or len(set(names)) != len(names) or not _present(case_id)):
            raise ValueError("Require distinct hosts and one representative case")
        self._hosts = frozenset(names)
        self._case = case_id
        self._reference: dict[str, bytes] = {}
        self._matched: set[str] = set()
        self._recording = False
        self._failed = False
        self._lock = Lock()

    def _reject(self, reason: str) -> NoReturn:
        self._failed = True
        raise RuntimeError(reason) from None

    def check(
        self, host: str, case_id: str, *, command: list[str], cwd: Path, version: str,
        model: str, case_digest: str, executable: dict, workspace: str, git: str, timeout: int,
    ) -> None:
        """Keep a private digest per host. Preserve argument order, boundaries and whitespace."""
        with self._lock:
            if (self._failed or not _present(host) or host not in self._hosts
                    or case_id != self._case or host in self._matched
                    or (not self._recording and host in self._reference)):
                self._reject("Unexpected or repeated representative launch")
            if (not all(map(_present, (version, model, case_digest, workspace, git)))
                    or type(command) is not list or not command or not _present(command[0])
                    or not all(type(arg) is str for arg in command)
                    or not isinstance(cwd, Path) or not cwd.is_absolute()
                    or type(timeout) is not int or timeout < 1
                    or type(executable) is not dict or executable.get("available") is not True):
                self._reject("Incomplete representative launch")
            inputs = [host, case_id, case_digest, command, str(cwd), version, model,
                      executable, workspace, git, timeout]
            try:
                encoded = json.dumps(inputs, sort_keys=True, separators=(",", ":"), allow_nan=False)
            except (TypeError, ValueError, RecursionError):
                self._reject("Invalid representative launch inputs")
            fingerprint = sha256(encoded.encode("ascii")).digest()
            if not self._recording:
                self._reference[host] = fingerprint
            elif self._reference[host] != fingerprint:
                self._reject("Representative launch differs from preflight")
            else:
                self._matched.add(host)

    def begin_record(self) -> None:
        """The caller must first require every preflight result to pass."""
        with self._lock:
            if self._failed or self._recording or self._reference.keys() != self._hosts:
                self._reject("Missing or repeated preflight launch")
            self._recording = True

    def assert_complete(self) -> None:
        with self._lock:
            if self._failed or self._matched != self._hosts:
                self._reject("Incomplete launch comparison")

    def summary(self) -> dict[str, int | bool]:
        with self._lock:
            return {
                "required": len(self._hosts),
                "preflight": len(self._reference),
                "matched": len(self._matched),
                "complete": not self._failed and self._matched == self._hosts,
                "failed": self._failed,
            }
