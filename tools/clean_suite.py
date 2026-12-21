"""Run every release test within a single time limit, with bounded parallelism."""

from __future__ import annotations

from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from tools.host_smoke import _run_host_process


TIMEOUT_SECONDS = 180
WORKERS_ENV = "DEVBLUEPRINT_TEST_WORKERS"


def worker_count(raw: str, *, cpus: int, parallel: bool) -> int:
    """Prefer a small pool. Do not silently discard an explicit parallel request."""
    if raw and raw not in {"1", "2", "3", "4"}:
        raise ValueError(f"{WORKERS_ENV} accepts 1 to 4 workers")
    requested = int(raw) if raw else (3 if parallel else 1)
    if requested > 1 and not parallel:
        raise ValueError("Parallel release tests require pytest-xdist from the dev dependencies")
    return max(1, min(cpus, requested))


def environment() -> dict[str, str]:
    child = os.environ.copy()
    child.pop("PYTEST_ADDOPTS", None)  # Local filters must never deselect release tests.
    child["DEVBLUEPRINT_AUDIT_CLEAN_COPY"] = "1"
    child["SAMPLEV3_AUDIT_CLEAN_COPY"] = "1"
    child["PYTHONDONTWRITEBYTECODE"] = "1"
    return child


def command(junit: Path, workers: int) -> list[str]:
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}"]
    if workers > 1:
        # Keep the native process/handle tests serial within their file. They
        # use short startup deadlines that must not compete with one another.
        args.extend(["-n", str(workers), "--dist=loadfile", "--max-worker-restart=0"])
    return [*args, "tests"]


def run(clean: Path, junit: Path) -> tuple[subprocess.CompletedProcess[str], int, float]:
    """The parent owns the entire process tree, including all test workers."""
    if junit.exists():
        raise ValueError("Refusing an existing test report")
    workers = worker_count(
        os.environ.get(WORKERS_ENV, "").strip(),
        cpus=getattr(os, "process_cpu_count", os.cpu_count)() or 1,
        parallel=find_spec("xdist") is not None,
    )
    args = command(junit, workers)
    start = monotonic()
    result = _run_host_process("tests", args, clean, TIMEOUT_SECONDS, child_env=environment())
    elapsed = monotonic() - start
    if elapsed > TIMEOUT_SECONDS:
        raise subprocess.TimeoutExpired(args, TIMEOUT_SECONDS)
    return result, workers, elapsed
