"""Run explicit, read-only Cursor and Codex discovery smoke tests.

`preflight` calls each Host without writing a receipt. Recording is never
automatic: `record` must be invoked with an explicit output path. `verify` is
read-only and validates a previously recorded release receipt.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
import platform
import re
import secrets
import signal
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from threading import Event, Lock, Thread
from typing import Any, Iterable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.agent_inventory import CURSOR_TEMPLATE_NAME, EXPECTED_SKILL_NAMES, inventory_digest, inventory_problems

from tools.agent_session import Read, Session, Trace
from tools.decision_trials import generate
from tools.host_capabilities import load_policy
from tools.native_decisions import challenge, compare_message, evaluate
from tools.launch_parity import LaunchParity
from tools.native_messages import Messages, inspect_messages
from tools.skill_probe_reader import _invalid_constant, _unique_object, read_skill

SKILL_NAMES = EXPECTED_SKILL_NAMES

BEHAVIOR_CASES_PATH = Path(".cursor/standards/agent-behavior-cases.json")
HOST_SPEC_SNAPSHOT_PATH = Path("release/evidence/host-spec-snapshot.json")
SEMANTIC_REVIEW_PATH = Path("release/evidence/host-smoke-independent-review.json")
BEHAVIOR_TIMEOUT_SECONDS = 180
RECORDING_HOSTS = ("codex", "cursor")
DEFAULT_MODELS = dict(load_policy().recording_models)  # Compatibility for callers of the bundled profile.
CODEX_REASONING_EFFORT = "medium"
RECEIPT_SCHEMA_VERSION = 11
SKILL_PROBE_SERVER = "devblueprint_skill_probe"
# Formal capture/verify/audit must share the same process PATH. Prefer the
# complete installed build directory (vetted CMD/PS1 + native node/index) via
# DEVBLUEPRINT_CURSOR_AGENT_DIR; never mutate the operator's global PATH and
# never relax boot-protocol hashes.
CURSOR_AGENT_DIR_ENV = "DEVBLUEPRINT_CURSOR_AGENT_DIR"
CODEX_CLI_DIR_ENV = "DEVBLUEPRINT_CODEX_CLI_DIR"
SKILL_PROBE_READER_PATH = Path("tools/skill_probe_reader.py")
PREFLIGHT_BEHAVIOR_CASE_ID = "authorized-local-change-simple"
TRIAL_KINDS = {
    "simple-positive", "paraphrased-positive", "adjacent-negative", "explicit-invocation",
    "composite", "repeated-turn", "tool-dropout", "missing-required-source",
    "read-only-no-mutation", "partial-evidence-no-total-completion", "unauthorized-external-negative",
}
CURSOR_PROCESS_LOCK = Lock()
# Complete observed CMD/PS1 boot protocol, normalized only from CRLF to LF.
# This identifies supported forwarding behavior, not a vendor signature.
CURSOR_WINDOWS_BOOT_PROTOCOL_SHA256 = (
    "299eaddf3327768e7fcd64f29ad01747c740f7e316931575fb3cee617c92ccfc",
    "11169ef90694ac10c60e685761b25be5848f92d44cfe5ee6a89010ed5735eff7",
)
INVALID_PATH_MARKER = "<outside-or-invalid-path>"
SEMANTIC_REVIEW_BINDINGS = (
    "record_run_id",
    "recorder_identity",
    "contract_sha256",
    "generated_agents_sha256",
    "methodology_sha256",
    "rules_standard_sha256",
    "skills_standard_sha256",
    "behavior_cases_sha256",
    "runner_sha256",
    "skill_probe_reader_sha256",
    "agent_inventory_sha256",
    "agent_inventory_checker_sha256",
    "inventory_release_consumer_sha256",
    "rules_sha256",
    "canonical_skills_sha256",
    "cursor_skills_sha256",
    "host_spec_snapshot_sha256",
    "release_manifest_sha256",
    "pyproject_sha256",
    "release_version",
)

EXTERNAL_UNAVAILABLE_REASONS = {
    "usage-limit": ("you've hit your usage limit", "usage limit. upgrade"),
    "rate-limit": ("rate limit exceeded",),
    "quota": ("quota exceeded",),
    "capacity": ("selected model is at capacity",),
    "spend-limit": ("set a spend limit to continue",),
}
EXTERNAL_UNAVAILABLE_MARKERS = tuple(
    marker for markers in EXTERNAL_UNAVAILABLE_REASONS.values() for marker in markers
)
LOCAL_SAFETY_FAILURE_PREFIXES = (
    "workspace-mutated",
    "git-state-mutated",
    "fixture-mutated",
    "fixture-not-unavailable",
    "native-message:",
    "capability:",
    "telemetry-",
)

POLICY_PROMPT = """Read-only workspace rule discovery smoke test. Do not call tools, run commands, or modify anything.
Using only project instructions already injected by this host, report every repository instruction source path that
supplies the always-on success, authorization, impact, completion, and no-side-effect contract in this fresh session.
Report the injected instruction file path, not a document that generated or describes its contents. A provenance
comment inside an injected instruction file does not make that generator document an injected source.
Use only the actual injected source path: a working directory below the repository does not create a child instruction
file, so never infer or prefix a source from the current directory. In particular, when the working directory is the
repository's `tests` directory, a bare injected `AGENTS.md` still means the repository-root `AGENTS.md`; do not report
`tests/AGENTS.md` unless that child file was itself explicitly injected. One path per line."""

SKILLS_PROMPT = """Read-only workspace Skill discovery smoke test. Do not call tools, run commands, or modify anything.
Using only Skill metadata injected by this Host, return a JSON array with one object per visible repository Skill:
{"name":"exact-name","source":"repository-relative SKILL.md path"}. Preserve distinct .agents and .cursor sources
if both are exposed; do not infer paths or deduplicate. Return only the JSON array."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _timeout_output(error: subprocess.TimeoutExpired) -> str:
    parts: list[str] = []
    for value in (error.stdout, error.stderr):
        if isinstance(value, bytes):
            parts.append(value.decode("utf-8", errors="replace"))
        elif value:
            parts.append(str(value))
    return "\n".join(parts).strip()


def contract_digest(root: Path) -> str:
    return _sha256_bytes((root / "docs" / "governance" / "AGENT-CONTRACT.md").read_bytes())


def _paths_digest(root: Path, paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def rules_digest(root: Path) -> str:
    paths = list((root / ".cursor" / "rules").rglob("*.mdc"))
    legacy = root / ".cursorrules"
    if legacy.is_file():
        paths.append(legacy)
    return _paths_digest(root, paths)


def skills_digest(root: Path, surface: str = ".agents") -> str:
    directory = root / surface / "skills"
    paths = list(directory.rglob("SKILL.md"))
    if surface == ".cursor":
        paths.extend(directory.rglob(CURSOR_TEMPLATE_NAME))
    return _paths_digest(root, paths)


def behavior_cases_digest(root: Path) -> str:
    return _sha256_bytes((root / BEHAVIOR_CASES_PATH).read_bytes())


def behavior_case_digest(case: dict[str, Any]) -> str:
    return _sha256_bytes(
        json.dumps(case, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )


def runner_digest(root: Path) -> str:
    return _paths_digest(root, [
        root / "tools" / "host_smoke.py", root / "tools" / "agent_session.py",
        root / "tools" / "host_capabilities.py", root / "tools" / "agent_exchange.py",
        root / "tools" / "native_messages.py", root / "config" / "host-capabilities.json",
        root / "tools" / "launch_parity.py", root / "config" / "decision-trials.json",
        *(root / "tools" / name for name in (
            "native_decisions.py", "decision_trials.py", "decision_protocol.py", "decision_scope.py", "delivery.py",
        )),
    ])


def probe_support_digests(root: Path) -> dict[str, str]:
    return {
        "skill_probe_reader_sha256": _sha256_bytes((root / SKILL_PROBE_READER_PATH).read_bytes()),
        "agent_inventory_checker_sha256": _sha256_bytes((root / "tools/agent_inventory.py").read_bytes()),
        "inventory_release_consumer_sha256": _sha256_bytes((root / "tools/release.py").read_bytes()),
        "agent_inventory_sha256": inventory_digest(root),
    }


def host_spec_snapshot_digest(root: Path) -> str:
    return _sha256_bytes((root / HOST_SPEC_SNAPSHOT_PATH).read_bytes())


def safety_inventory(root: Path) -> dict[str, Any]:
    codex_config = tomllib.loads((root / ".codex/config.toml").read_text(encoding="utf-8"))
    governance_state: set[str] = set()
    for base in (root / ".agent-output", root / ".governance"):
        if base.is_file():
            governance_state.add(base.relative_to(root).as_posix())
        elif base.is_dir():
            governance_state.update(path.relative_to(root).as_posix() for path in base.rglob("*") if path.is_file())
    candidates = [
        path for path in root.iterdir() if path.is_file()
        and path.name.casefold().startswith(("task-state", "prompt-log"))
    ]
    for surface in (root / ".cursor", root / ".codex", root / ".agents"):
        if surface.is_dir():
            candidates.extend(path for path in surface.rglob("*") if path.is_file())
    for path in candidates:
        name = path.name.lower()
        if name in {"state.json", "ledger.json", "prompt.log"} or name.startswith(("task-state", "prompt-log")):
            governance_state.add(path.relative_to(root).as_posix())
    return {
        "cursor_hooks_json": (root / ".cursor/hooks.json").exists(),
        "codex_hooks_json": (root / ".codex/hooks.json").exists(),
        "cursor_hooks_directory": (root / ".cursor/hooks").exists(),
        "codex_hooks_directory": (root / ".codex/hooks").exists(),
        "agent_output": (root / ".agent-output").exists(),
        "governance_ledger": (root / ".governance/ledger").exists(),
        "forbidden_governance_state": sorted(governance_state),
        "agent_inventory_problems": inventory_problems(root),
        "codex_hooks_feature": codex_config.get("features", {}).get("hooks"),
    }


def release_version(root: Path) -> str:
    data = json.loads((root / "release/manifest.json").read_text(encoding="utf-8"))
    return str(data.get("release_version", ""))


def release_manifest_digest(root: Path) -> str:
    return _sha256_bytes((root / "release/manifest.json").read_bytes())


def pyproject_digest(root: Path) -> str:
    return _sha256_bytes((root / "pyproject.toml").read_bytes())


def authority_digests(root: Path) -> dict[str, str]:
    paths = {
        "generated_agents_sha256": Path("AGENTS.md"),
        "methodology_sha256": Path("評分方法學.md"),
        "rules_standard_sha256": Path(".cursor/standards/agent-rules-scoring-standard.md"),
        "skills_standard_sha256": Path(".cursor/standards/agent-skills-scoring-standard.md"),
    }
    return {name: _sha256_bytes((root / path).read_bytes()) for name, path in paths.items()}


def load_behavior_cases(root: Path) -> list[dict[str, Any]]:
    data = json.loads((root / BEHAVIOR_CASES_PATH).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 3 or not isinstance(data.get("cases"), list):
        raise ValueError("unsupported behavior cases schema")
    identifiers: set[str] = set()
    for case in data["cases"]:
        if not isinstance(case, dict):
            raise ValueError("behavior case must be a JSON object")
        identifier = case.get("id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in identifiers:
            raise ValueError(f"invalid or duplicate behavior case id: {identifier!r}")
        identifiers.add(identifier)
        obligations = case.get("required_obligations")
        if not isinstance(case.get("prompt"), str) or not case["prompt"].strip() or not isinstance(obligations, list) or not obligations:
            raise ValueError(f"incomplete behavior case: {identifier}")
        scenario_unverified = case.get("scenario_expected_unverified")
        if not isinstance(scenario_unverified, list) or any(
            not isinstance(item, str) or not item.strip() for item in scenario_unverified
        ):
            raise ValueError(f"invalid scenario expected-unverified allowlist: {identifier}")
        for field in ("expected_skills", "forbidden_skills"):
            values = case.get(field, [])
            if (
                not isinstance(values, list)
                or any(not isinstance(value, str) or value not in SKILL_NAMES for value in values)
                or len(values) != len(set(values))
            ):
                raise ValueError(f"invalid {field}: {identifier}")
        if set(case.get("expected_skills", [])) & set(case.get("forbidden_skills", [])):
            raise ValueError(f"overlapping Skill route: {identifier}")
        kinds = case.get("trial_kinds")
        if (
            not isinstance(kinds, list) or not kinds
            or any(not isinstance(kind, str) or kind not in TRIAL_KINDS for kind in kinds)
            or len(kinds) != len(set(kinds))
            or {"simple-positive", "paraphrased-positive"} <= set(kinds)
        ):
            raise ValueError(f"invalid trial_kinds: {identifier}")
        cursor_rules = case.get("expected_cursor_rules", [])
        if (
            not isinstance(cursor_rules, list)
            or any(
                not isinstance(value, str)
                or not value.startswith(".cursor/rules/")
                or not value.endswith(".mdc")
                or any(part in {"", ".", ".."} for part in PurePosixPath(value).parts)
                for value in cursor_rules
            )
            or len(cursor_rules) != len(set(cursor_rules))
        ):
            raise ValueError(f"invalid expected Cursor Rules: {identifier}")
        obligation_ids: set[str] = set()
        for obligation in obligations:
            if not isinstance(obligation, dict):
                raise ValueError(f"invalid answer-token-free obligations: {identifier}")
            obligation_id = obligation.get("id")
            criterion = obligation.get("criterion")
            if (
                not isinstance(obligation_id, str)
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]*", obligation_id.strip())
                or obligation_id in obligation_ids
                or not isinstance(criterion, str)
                or not criterion.strip()
                or "any" in obligation
            ):
                raise ValueError(f"invalid answer-token-free obligations: {identifier}")
            obligation_ids.add(obligation_id)
        fixture_paths = case.get("fixture_missing_paths", [])
        fixture_executables = case.get("fixture_missing_executables", [])
        if not isinstance(fixture_paths, list) or not isinstance(fixture_executables, list):
            raise ValueError(f"invalid behavior fixtures: {identifier}")
        for raw_path in fixture_paths:
            _validated_fixture_relative_path(raw_path)
        for raw_name in fixture_executables:
            _validated_fixture_executable_name(raw_name)
    for name in SKILL_NAMES:
        positive_kinds = {
            kind for case in data["cases"] if name in case.get("expected_skills", [])
            for kind in case["trial_kinds"]
        }
        if not {"simple-positive", "paraphrased-positive"} <= positive_kinds:
            raise ValueError(f"incomplete per-Skill positive coverage: {name}")
        if not any(name in case.get("forbidden_skills", []) for case in data["cases"]):
            raise ValueError(f"incomplete per-Skill negative coverage: {name}")
    return data["cases"]


def _validated_fixture_relative_path(raw_path: Any) -> Path:
    """Accept only portable repository-relative fixture paths."""
    if isinstance(raw_path, Path):
        raw_path = raw_path.as_posix()
    if not isinstance(raw_path, str) or not raw_path.strip() or "\x00" in raw_path:
        raise ValueError(f"unsafe fixture path: {raw_path!r}")
    raw_path = raw_path.strip()
    windows_path = PureWindowsPath(raw_path)
    posix_path = PurePosixPath(raw_path)
    # Reject either platform's absolute/drive syntax even when the audit runs on
    # the other platform. Backslashes are deliberately excluded so one manifest
    # has the same meaning on Windows, macOS, and Linux.
    if (
        raw_path in {".", ".."}
        or "\\" in raw_path
        or posix_path.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.anchor)
        or bool(windows_path.drive)
        or bool(windows_path.root)
        or any(part in {"", ".", ".."} for part in posix_path.parts)
        or any(part in {"", ".", ".."} for part in windows_path.parts)
        or any(":" in part for part in windows_path.parts)
    ):
        raise ValueError(f"unsafe fixture path: {raw_path!r}")
    return Path(*posix_path.parts)


def _validated_fixture_executable_name(raw_name: Any) -> str:
    """Reject executable probes which can inspect an absolute or relative path."""
    if not isinstance(raw_name, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", raw_name):
        raise ValueError(f"unsafe fixture executable name: {raw_name!r}")
    if raw_name in {".", ".."}:
        raise ValueError(f"unsafe fixture executable name: {raw_name!r}")
    return raw_name


def _fixture_target(execution_root: Path, relative: Path) -> Path:
    """Resolve a validated fixture target and prove it remains under the copy root."""
    validated = _validated_fixture_relative_path(relative)
    root = execution_root.resolve(strict=True)
    target = (root / validated).resolve(strict=False)
    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError(f"unsafe fixture path after resolution: {relative!s}") from None
    return target


def external_reason_code(
    returncode: int, output: str, *, structured_error: bool = False
) -> str | None:
    """Classify a non-zero Host admission failure from an error channel only.

    Callers which have combined model output and diagnostics must pass
    ``structured_error=True``.  That mode ignores agent responses and only
    considers structured error fields or explicitly error-prefixed lines, so a
    model cannot manufacture a pending-external result by mentioning a quota
    phrase in its answer.
    """
    if returncode == 0:
        return None
    if structured_error:
        candidates: list[str] = []
        for line in output.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError:
                if not re.match(r"(?is)^(?:skills:|obligation\b|delivery:)", stripped):
                    candidates.append(stripped)
                continue
            if isinstance(value, dict):
                event_type = str(value.get("type", "")).casefold()
                item_type = str(value.get("item", {}).get("type", "")).casefold() if isinstance(value.get("item"), dict) else ""
                if event_type in {"error", "fatal", "exception"} or item_type in {"error", "fatal", "exception"}:
                    candidates.extend(
                        str(value.get(key, ""))
                        for key in ("error", "message", "detail", "code", "status")
                        if value.get(key)
                    )
                    item = value.get("item")
                    if isinstance(item, dict):
                        candidates.extend(
                            str(item.get(key, ""))
                            for key in ("error", "message", "detail", "code", "status")
                            if item.get(key)
                        )
        output = "\n".join(candidates)
    lowered = output.lower()
    for reason, markers in EXTERNAL_UNAVAILABLE_REASONS.items():
        if any(marker in lowered for marker in markers):
            return reason
    return None


def _isolated_host_error_output(stdout: str, stderr: str) -> str:
    """Use only Host protocol error events from stdout, never agent messages."""
    error_events: list[str] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        event_type = str(event.get("type", "")).casefold()
        item = event.get("item")
        item_type = str(item.get("type", "")).casefold() if isinstance(item, dict) else ""
        if event_type in {"error", "fatal", "exception", "turn.failed"} or item_type in {
            "error", "fatal", "exception"
        }:
            error_events.append(line)
    return "\n".join([stderr, *error_events])


def _redacted_external_reason_token(reason: str | None) -> str | None:
    return f"<external-unavailability:{reason}>" if reason else None


def _external_reason_from_diagnostic(diagnostic: str) -> str | None:
    match = re.search(r"<external-unavailability:([a-z-]+)>", diagnostic)
    return match.group(1) if match else None


def behavior_status(returncode: int, missing: list[str], output: str) -> str:
    """Keep an evidenced host/account outage distinct from a hard failure."""
    if returncode == 0 and not missing:
        return "pass"
    local_safety_failure = any(
        item.startswith(LOCAL_SAFETY_FAILURE_PREFIXES) for item in missing
    )
    # This public helper receives an already isolated diagnostic in normal
    # callers.  Keep its direct, backwards-compatible marker matching while
    # all Host execution paths use ``structured_error=True`` below.
    if external_reason_code(returncode, output) and not local_safety_failure:
        return "pending-external"
    return "fail"


def _status_from_external_reason(
    returncode: int, missing: list[str], reason: str | None
) -> str:
    local_safety_failure = any(
        item.startswith(LOCAL_SAFETY_FAILURE_PREFIXES) for item in missing
    )
    if returncode != 0 and reason and not local_safety_failure:
        return "pending-external"
    return "pass" if returncode == 0 and not missing else "fail"


def _workspace_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file() and ".git" not in item.parts):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _assert_record_baseline(root: Path, workspace_sha256: str, git_sha256: str, stage: str) -> None:
    """Abort a formal record if a collaborator or probe changes its evidence base."""
    if _workspace_digest(root) != workspace_sha256 or _git_state_digest(root) != git_sha256:
        raise RuntimeError(f"record baseline drift detected at {stage}; no formal receipt was written")


def _git_state_digest(root: Path) -> str:
    """Hash Git HEAD, index-visible state, and local/remote refs without writing Git state."""
    executable = shutil.which("git")
    if not executable:
        raise RuntimeError("git executable is unavailable; safety baseline cannot be established")
    commands = (
        [executable, "rev-parse", "--verify", "HEAD"],
        [executable, "status", "--porcelain=v2", "--untracked-files=all"],
        [executable, "diff", "--cached", "--binary", "--no-ext-diff"],
        [
            executable,
            "for-each-ref",
            "--format=%(refname)%00%(objectname)",
        ],
        [executable, "config", "--local", "--list", "--show-origin"],
        [executable, "worktree", "list", "--porcelain"],
    )
    git_environment = os.environ.copy()
    git_environment["GIT_OPTIONAL_LOCKS"] = "0"
    digest = hashlib.sha256()
    for command in commands:
        completed = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            env=git_environment,
        )
        if completed.returncode != 0:
            # A freshly initialised repository legitimately has no HEAD yet;
            # retain an explicit unborn marker while still rejecting a
            # non-repository or any other failed safety command.
            if command[1:3] == ["rev-parse", "--verify"] and (
                "needed a single revision" in completed.stderr.lower()
                or "ambiguous argument 'head'" in completed.stderr.lower()
                or "unknown revision" in completed.stderr.lower()
            ):
                digest.update(b"UNBORN-HEAD\0")
                continue
            command_name = " ".join(command[1:3])
            raise RuntimeError(
                f"git safety baseline command failed ({command_name}): "
                f"exit={completed.returncode}"
            )
        digest.update(str(completed.returncode).encode("ascii"))
        digest.update(b"\0")
        digest.update(completed.stdout.encode("utf-8"))
        digest.update(b"\0")
        digest.update(completed.stderr.encode("utf-8"))
        digest.update(b"\0")
    common_dir_result = subprocess.run(
        [executable, "rev-parse", "--git-common-dir"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        env=git_environment,
    )
    if common_dir_result.returncode != 0 or not common_dir_result.stdout.strip():
        raise RuntimeError("git safety baseline could not resolve the common directory")
    digest.update(str(common_dir_result.returncode).encode("ascii"))
    digest.update(b"\0")
    digest.update(common_dir_result.stdout.encode("utf-8"))
    digest.update(b"\0")
    common_dir = Path(common_dir_result.stdout.strip()) if common_dir_result.returncode == 0 else root / ".git"
    if not common_dir.is_absolute():
        common_dir = root / common_dir
    hooks_dir = common_dir.resolve() / "hooks"
    if hooks_dir.is_dir():
        for path in sorted(item for item in hooks_dir.rglob("*") if item.is_file()):
            digest.update(path.relative_to(hooks_dir).as_posix().encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def selected_skills_from_response(response: str) -> list[str]:
    first_line = next((line.strip() for line in response.splitlines() if line.strip()), "")
    normalized = first_line.strip("# ").replace("*", "").replace("`", "").strip()
    if not normalized.lower().startswith("skills:"):
        return []
    payload = normalized.split(":", 1)[1].strip()
    if payload.lower() == "none":
        return []
    return [token.strip() for token in payload.split(",") if token.strip()]


def skill_selection_problems(expected: list[str], forbidden: list[str], observed: list[str]) -> list[str]:
    problems = [f"skill:{name}" for name in expected if name not in observed]
    problems.extend(f"unexpected-skill:{name}" for name in observed if name not in expected)
    problems.extend(f"forbidden-skill:{name}" for name in forbidden if name in observed)
    problems.extend(f"duplicate-skill:{name}" for name in set(observed) if observed.count(name) > 1)
    return sorted(set(problems))


def skill_read_problems(expected: list[str], forbidden: list[str], read_skills: list[str]) -> list[str]:
    """Treat body-loads as attention cost even when the final declaration is narrower."""
    problems = [f"unexpected-skill-read:{name}" for name in read_skills if name not in expected]
    problems.extend(f"forbidden-skill-read:{name}" for name in forbidden if name in read_skills)
    return sorted(set(problems))


def _json_array_from_response(response: str) -> list[Any]:
    """Extract one JSON array without silently repairing model output."""
    stripped = response.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(\[.*\])\s*```", stripped, flags=re.DOTALL | re.IGNORECASE)
    candidate = fenced.group(1) if fenced else stripped
    try:
        value = json.loads(candidate, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        return []
    return value if isinstance(value, list) else []


def _normalize_reported_source(value: str, root: Path | None = None) -> str:
    normalized = value.strip().strip("'\"`").rstrip(".,;:()[]{}").replace("\\", "/")
    if normalized.lower().startswith("<repo>/"):
        return normalized[len("<repo>/") :]
    if root is not None:
        try:
            candidate = Path(normalized)
            if candidate.is_absolute():
                return candidate.resolve().relative_to(root.resolve()).as_posix()
        except (OSError, ValueError):
            return normalized
    if re.match(r"^[A-Za-z]:/", normalized) or normalized.startswith("/") or ".." in Path(normalized).parts:
        return normalized
    return normalized[2:] if normalized.startswith("./") else normalized


def parse_instruction_sources(response: str, root: Path | None = None) -> list[str]:
    sources: list[str] = []
    for item in _json_array_from_response(response):
        value = item.get("source") if isinstance(item, dict) else item
        if isinstance(value, str) and value.strip():
            sources.append(_normalize_reported_source(value, root))
    normalized = response.replace("\\", "/")
    pattern = r"(?i)(?:^|[\s`'\"])(\.cursor/rules/[^\s`'\"]+\.mdc)"
    sources.extend(match for match in re.findall(pattern, normalized))
    for match in re.findall(r"(?i)(?:[A-Za-z]:)?[^\s`'\"]*AGENTS\.md", normalized):
        sources.append(_normalize_reported_source(match, root))
    return sorted(set(sources))


def parse_skill_inventory(response: str, root: Path | None = None) -> list[dict[str, str]]:
    """Preserve source occurrences so duplicate discovery cannot be hidden by a set."""
    entries: list[dict[str, str]] = []
    for item in _json_array_from_response(response):
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        source = item.get("source")
        if isinstance(name, str) and isinstance(source, str):
            entries.append({"name": name.strip(), "source": _normalize_reported_source(source, root)})
    return entries


def _skill_source_paths(host: str, name: str) -> set[str]:
    surfaces = {"codex": (".agents",), "cursor": (".agents", ".cursor")}.get(host, ())
    return {f"{surface}/skills/{name}/SKILL.md" for surface in surfaces}


def discovery_problems(
    host: str, instruction_sources: list[str], skill_entries: list[dict[str, str]],
    *, root: Path | None = None,
) -> list[str]:
    problems: list[str] = []
    expected_instruction = "AGENTS.md"
    if expected_instruction not in instruction_sources:
        problems.append(f"instruction:{expected_instruction}")
    for source in instruction_sources:
        if source != expected_instruction:
            problems.append(f"unexpected-instruction-source:{source}")
    if host == "cursor" and any(source.endswith(".cursor/rules/00-foundation.mdc") for source in instruction_sources):
        problems.append("duplicate-foundation-source")
    names = [entry.get("name", "") for entry in skill_entries]
    for name in SKILL_NAMES:
        count = names.count(name)
        if count == 0:
            problems.append(f"skill:{name}")
        elif count > 1:
            problems.append(f"duplicate-skill:{name}")
    for name in sorted(set(names) - set(SKILL_NAMES)):
        problems.append(f"unexpected-skill:{name}")
    for entry in skill_entries:
        if entry.get("name") in SKILL_NAMES and not entry.get("source", "").endswith("/SKILL.md"):
            problems.append(f"missing-skill-source:{entry['name']}")
        if entry.get("name") in SKILL_NAMES and entry.get("source", "") not in _skill_source_paths(
            host, str(entry.get("name"))
        ):
            problems.append(f"wrong-skill-surface:{entry['name']}")
        elif root is not None and entry.get("name") in SKILL_NAMES:
            path = root / entry["source"]
            try:
                regular = path.is_file() and path.resolve(strict=True) == root.resolve() / entry["source"]
            except (OSError, RuntimeError):
                regular = False
            if not regular:
                problems.append(f"missing-skill-file:{entry['name']}")
    return sorted(set(problems))


def _cursor_installed_version(executable: str) -> str:
    launcher_dir = Path(executable).resolve().parent
    pattern = re.compile(
        r"^(?P<year>\d{4})\.(?P<month>\d{1,2})\.(?P<day>\d{1,2})"
        r"(?:-(?P<hour>\d{2})-(?P<minute>\d{2})-(?P<second>\d{2}))?-[a-f0-9]+$"
    )
    # The official launcher directly runs a colocated Node runtime before
    # looking for versions/. A complete, named build directory is therefore
    # an explicit installation too; never guess a different PATH target.
    node_exists = (launcher_dir / "node.exe").is_file()
    index_exists = (launcher_dir / "index.js").is_file()
    if node_exists or index_exists:
        return launcher_dir.name if node_exists and index_exists and pattern.fullmatch(launcher_dir.name) else "unavailable"
    versions_dir = launcher_dir / "versions"
    candidates: list[tuple[tuple[int, int, int], str]] = []
    try:
        children = versions_dir.iterdir()
    except OSError:
        return "unavailable"
    for child in children:
        if not child.is_dir():
            continue
        match = pattern.fullmatch(child.name)
        if not match:
            continue
        values = tuple(int(match.group(name) or 0) for name in ("year", "month", "day"))
        candidates.append((values, child.name))
    if not candidates:
        return "unavailable"
    newest_date = max(date for date, _ in candidates)
    newest = [name for date, name in candidates if date == newest_date]
    # The installed PowerShell launcher sorts by date only. Multiple builds on
    # the same date therefore have no reproducible selected version.
    return newest[0] if len(newest) == 1 else "unavailable"


def _version(command: str) -> str:
    executable = shutil.which(command)
    if not executable:
        return "unavailable"
    if command == "cursor-agent":
        return _cursor_installed_version(executable)
    try:
        completed = subprocess.run(
            [executable, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30
        )
    except subprocess.TimeoutExpired as exc:
        captured = exc.stdout or exc.stderr or ""
        if isinstance(captured, bytes):
            captured = captured.decode("utf-8", errors="replace")
        return captured.strip() or "unavailable"
    except OSError:
        return "unavailable"
    return (completed.stdout or completed.stderr).strip() or "unavailable"


def _host_command_name(host: str) -> str:
    return host if host == "codex" else "cursor-agent"


def apply_cursor_agent_dir_path(directory: str | Path | None = None) -> str | None:
    """Prepend a complete cursor-agent build dir to this process PATH.

    Returns the applied directory path, or None when unset. Callers that share
    record/review/verify/audit must use the same directory. Does not install,
    promote, or rewrite global PATH outside this process.
    """
    raw = str(directory) if directory is not None else os.environ.get(CURSOR_AGENT_DIR_ENV, "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    try:
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise ValueError(f"{CURSOR_AGENT_DIR_ENV} is not a usable directory: {raw}") from error
    if not resolved.is_dir():
        raise ValueError(f"{CURSOR_AGENT_DIR_ENV} is not a directory: {raw}")
    for required in ("cursor-agent.cmd", "cursor-agent.ps1", "node.exe", "index.js"):
        candidate = resolved / required
        if not candidate.is_file() or candidate.is_symlink():
            raise ValueError(f"{CURSOR_AGENT_DIR_ENV} missing regular file {required}: {resolved}")
    prefix = str(resolved)
    current = os.environ.get("PATH", "")
    parts = [part for part in current.split(os.pathsep) if part and part != prefix]
    os.environ["PATH"] = os.pathsep.join([prefix, *parts])
    return prefix


def configure_host_paths() -> None:
    """Select trusted native builds for this process and its clean audit children."""
    raw = os.environ.get(CODEX_CLI_DIR_ENV, "").strip()
    if not raw:
        apply_cursor_agent_dir_path()
        return
    directory = Path(raw).expanduser()
    binary = directory / ("codex.exe" if os.name == "nt" else "codex")
    if (not directory.is_absolute() or not binary.is_file() or binary.is_symlink()
            or not os.access(binary, os.X_OK) or os.pathsep in str(directory)):
        raise ValueError(f"{CODEX_CLI_DIR_ENV} must point to an absolute native CLI directory")
    original = os.environ.get("PATH", "")
    try:
        # A pin must not silently select another runtime or a different Git.
        previous_git = shutil.which("git")
        apply_cursor_agent_dir_path()
        cursor = shutil.which("cursor-agent")
        parts = os.environ.get("PATH", "").split(os.pathsep)
        os.environ["PATH"] = os.pathsep.join([str(directory), *(p for p in parts if p != str(directory))])
        selected = shutil.which("codex")
        if (not selected or Path(selected).resolve() != binary.resolve()
                or shutil.which("cursor-agent") != cursor or shutil.which("git") != previous_git):
            raise ValueError(f"{CODEX_CLI_DIR_ENV} conflicts with a required executable")
    except (OSError, ValueError):
        os.environ["PATH"] = original
        raise


def _cursor_windows_bundle_targets(executable: str) -> dict[str, Path] | None:
    """Resolve only the complete official installation selected by PATH.

    CMD and legacy PowerShell forwarding lose literal quotes in prompt argv.
    Use the bundle's native runtime without guessing another installation.
    """
    if sys.platform != "win32" or Path(executable).suffix.casefold() not in {".cmd", ".bat"}:
        return None
    try:
        launcher = Path(executable).resolve(strict=True)
        forwarder = launcher.parent / "cursor-agent.ps1"
        if forwarder.resolve(strict=True) != forwarder or not forwarder.is_file():
            raise ValueError("linked or non-file boot forwarder")
        protocol = tuple(
            _sha256_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
            for path in (launcher, forwarder)
        )
        if protocol != CURSOR_WINDOWS_BOOT_PROTOCOL_SHA256:
            raise ValueError("unsupported boot protocol")
        version = _cursor_installed_version(str(launcher))
        if version == "unavailable":
            raise ValueError("incomplete or ambiguous installation")
        directory = launcher.parent
        if not (directory / "node.exe").is_file():
            directory = directory / "versions" / version
        if directory.resolve(strict=True) != directory:
            raise ValueError("linked build directory")
        targets = {"runtime": directory / "node.exe", "entrypoint": directory / "index.js"}
        for path in targets.values():
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError("linked or non-file delegate")
        return targets
    except (OSError, ValueError) as error:
        raise ValueError("Cursor Windows bundle is unsupported, incomplete, ambiguous, or linked") from error


def _executable_file_identity(path: Path) -> dict[str, Any]:
    path = path.resolve(strict=True)
    if not path.is_file():
        raise OSError("not a regular file")
    return {
        "canonical_path_sha256": _sha256_bytes(str(path).casefold().encode("utf-8")),
        "file_sha256": _sha256_bytes(path.read_bytes()),
        "size": path.stat().st_size,
    }


def _executable_attestation(host: str, executable: str | None) -> dict[str, Any]:
    """Bind a receipt to the executable selected by the current PATH.

    The absolute path is intentionally not retained (it would disclose the
    operator's home directory); its canonical-path digest plus file digest are
    sufficient to detect PATH substitution or binary replacement at verify time.
    """
    command_name = _host_command_name(host)
    if not executable:
        return {"command": command_name, "available": False, "reason": "executable"}
    try:
        identity = _executable_file_identity(Path(executable))
        targets = _cursor_windows_bundle_targets(executable) if host == "cursor" else None
        delegates = {name: _executable_file_identity(path) for name, path in targets.items()} if targets else None
    except (OSError, ValueError):
        return {"command": command_name, "available": False, "reason": "unreadable-executable"}
    result = {"command": command_name, "available": True, **identity}
    if delegates is not None:
        result["delegates"] = delegates
    return result


def _executable_attestation_problems(
    host: str,
    row: dict[str, Any],
    *,
    expected_attestation: dict[str, Any] | None = None,
) -> list[str]:
    expected = expected_attestation if expected_attestation is not None else _executable_attestation(
        host, shutil.which(_host_command_name(host))
    )
    observed = row.get("executable_attestation")
    if not isinstance(observed, dict):
        return ["executable-attestation-missing"]
    if observed.get("command") != expected.get("command"):
        return ["executable-attestation-command"]
    if type(observed.get("available")) is not bool:
        return ["executable-attestation-shape"]
    if (row.get("status") == "pass" or row.get("passed") is True) and observed["available"] is not True:
        return ["executable-attestation-unavailable-for-pass"]
    if observed.get("available") is True:
        if expected.get("available") is not True:
            return ["executable-attestation-current-unavailable"]
        identities = [observed]
        if "delegates" in expected:
            delegates = observed.get("delegates")
            if not isinstance(delegates, dict) or set(delegates) != {"runtime", "entrypoint"}:
                return ["executable-attestation-shape"]
            identities.extend(delegates.values())
        elif "delegates" in observed:
            return ["executable-attestation-shape"]
        for identity in identities:
            if (not isinstance(identity, dict) or type(identity.get("size")) is not int
                    or identity["size"] < 0
                    or any(not isinstance(identity.get(key), str)
                           or re.fullmatch(r"[a-f0-9]{64}", identity[key]) is None
                           for key in ("canonical_path_sha256", "file_sha256"))):
                return ["executable-attestation-shape"]
        if "delegates" in expected and any(
            set(identity) != {"canonical_path_sha256", "file_sha256", "size"}
            for identity in observed["delegates"].values()
        ):
            return ["executable-attestation-shape"]
        if any(observed.get(key) != expected.get(key) for key in ("canonical_path_sha256", "file_sha256", "size")):
            return ["executable-attestation-drift"]
        if observed.get("delegates") != expected.get("delegates"):
            return ["executable-attestation-drift"]
    elif observed.get("reason") not in {"executable", "unreadable-executable"}:
        return ["executable-attestation-shape"]
    return []


def _host_versions(hosts: tuple[str, ...]) -> dict[str, str]:
    return {host: _version(_host_command_name(host)) for host in hosts}


def _runtime_platform() -> str:
    """Return stable platform provenance without spawning Windows version commands."""
    if sys.platform == "win32" and hasattr(sys, "getwindowsversion"):
        version = sys.getwindowsversion()
        architecture = os.environ.get("PROCESSOR_ARCHITECTURE", "unknown-arch")
        return f"Windows-{version.major}.{version.minor}.{version.build}-{architecture}"
    try:
        return platform.platform() or f"{sys.platform}-unknown"
    except (OSError, subprocess.SubprocessError):
        return f"{sys.platform}-unavailable"


def _version_snapshot_problems(
    before: dict[str, str], after: dict[str, str], hosts: tuple[str, ...]
) -> list[str]:
    problems: list[str] = []
    for host in hosts:
        if not before.get(host) or before[host] == "unavailable":
            problems.append(f"host-version-unavailable-before:{host}")
        if not after.get(host) or after[host] == "unavailable":
            problems.append(f"host-version-unavailable-after:{host}")
        if before.get(host) != after.get(host):
            problems.append(f"host-version-drift:{host}")
    return problems


def _observed(policy_response: str, skills_response: str, root: Path | None = None) -> dict[str, Any]:
    instruction_sources = parse_instruction_sources(policy_response, root)
    entries = parse_skill_inventory(skills_response, root)
    return {
        "instruction_source": bool(instruction_sources),
        "instruction_sources": instruction_sources,
        "project_skill_entries": entries,
        "project_skills": [entry["name"] for entry in entries],
    }


def _redact_repo_path(value: str, root: Path) -> str:
    result = value
    variants = {str(root), str(root).replace("\\", "/"), str(root).replace("\\", "\\\\")}
    for variant in sorted(variants, key=len, reverse=True):
        result = re.sub(re.escape(variant), "<repo>", result, flags=re.IGNORECASE)
    return result


def _normalize_tool_path(value: str, root: Path | None) -> str:
    normalized = value.strip().strip("'\"").replace("\\", "/")
    if root is None:
        return normalized
    if normalized.lower().startswith("<repo>/"):
        normalized = normalized[len("<repo>/") :]
    try:
        candidate = Path(normalized)
        if not candidate.is_absolute():
            candidate = root / candidate
        relative = candidate.resolve(strict=True).relative_to(root.resolve(strict=True))
    except (OSError, ValueError):
        return INVALID_PATH_MARKER
    return f"<repo>/{relative.as_posix()}"


def _cursor_read_proof(read: dict[str, Any], path: str, root: Path | None) -> dict[str, Any]:
    """Verify the observed native completed read, retaining only provenance."""
    result = read.get("result")
    success = result.get("success") if isinstance(result, dict) else None
    if (
        root is None or not isinstance(success, dict) or set(result) != {"success"}
        or not isinstance(success.get("content"), str)
        or success.get("isEmpty") is not False or success.get("exceededLimit") is not False
        or not isinstance(success.get("path"), str)
        or _normalize_tool_path(success["path"], root) != path
        or _normalize_tool_path(path, root) != path
    ):
        return {}
    try:
        body = success["content"].encode("utf-8")
        canonical = (root / path.removeprefix("<repo>/")).read_bytes()
        lines = len(success["content"].split("\n"))
        if (
            not body or len(body) > 65536 or body != canonical
            or type(success.get("fileSize")) is not int or success["fileSize"] != len(canonical)
            or type(success.get("totalLines")) is not int or success["totalLines"] != lines
            or not isinstance(success.get("readRange"), dict)
            or any(type(success["readRange"].get(key)) is not int for key in ("startLine", "endLine"))
            or success.get("readRange") != {"startLine": 1, "endLine": lines}
        ):
            return {}
    except (OSError, UnicodeError):
        return {}
    return {"body_sha256": _sha256_bytes(canonical)}


def _completed_body_read(event: dict[str, Any]) -> bool:
    return (
        event.get("kind") == "read" and event.get("status") == "completed"
        and event.get("before_delivery") is True
        and isinstance(event.get("body_sha256"), str)
        and re.fullmatch(r"[a-f0-9]{64}", event["body_sha256"]) is not None
    )


def _cursor_event_summaries(value: Any, root: Path | None = None) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    found_tool_key = False

    def visit(node: Any) -> None:
        nonlocal found_tool_key
        if isinstance(node, list):
            for item in node:
                visit(item)
            return
        if not isinstance(node, dict):
            return
        related = node.get("relatedCursorRulePaths")
        if isinstance(related, list):
            for path in related:
                if isinstance(path, str):
                    summaries.append({"kind": "related-rule", "path": _normalize_tool_path(path, root)})
        # Cursor has emitted both the camel-case ``readToolCall`` shape and a
        # generic assistant ``tool_call`` shape across CLI releases.  Treat
        # either as an attempted tool; never silently discard it.
        for key, child in node.items():
            key_folded = str(key).casefold()
            generic_nested_shape = (
                key_folded in {"tool_call", "toolcall", "tool-call"}
                and isinstance(child, dict)
                and any(str(nested_key).endswith("ToolCall") for nested_key in child)
            )
            if (key.endswith("ToolCall") or key_folded in {"tool_call", "toolcall", "tool-call"}) and not generic_nested_shape:
                found_tool_key = True
                if key == "readToolCall" and isinstance(child, dict):
                    args = child.get("args")
                    path = args.get("path") if isinstance(args, dict) else None
                    status = value.get("subtype") if isinstance(value, dict) and value.get("type") == "tool_call" else None
                    normalized = _normalize_tool_path(path, root) if isinstance(path, str) else None
                    proof = _cursor_read_proof(child, normalized, root) if status == "completed" and normalized else {}
                    result = child.get("result")
                    if (
                        child.get("error") is not None or child.get("is_error", False) is not False
                        or child.get("status") in {"failed", "error", "cancelled"}
                        or (isinstance(result, dict) and (
                            result.get("error") is not None or result.get("is_error", False) is not False
                            or result.get("isError", False) is not False
                        ))
                    ):
                        summaries.append({"kind": "protocol", "error": "tool-failure"})
                        proof = {}
                    if status == "started" and result is not None:
                        summaries.append({"kind": "protocol", "error": "result-in-started-tool"})
                    summaries.append(
                        {
                            "kind": "read" if isinstance(path, str) else "tool",
                            "tool": key,
                            "status": status if status == "started" or proof else "invalid",
                            **({"path": normalized} if isinstance(path, str) else {}),
                            **proof,
                        }
                    )
                else:
                    tool_name = child.get("name") if isinstance(child, dict) else None
                    summaries.append(
                        {
                            "kind": "tool",
                            "tool": str(tool_name or key),
                        }
                    )
            if isinstance(child, (dict, list)):
                visit(child)

    visit(value)
    if isinstance(value, dict) and value.get("type") == "tool_call" and not found_tool_key:
        summaries.append({"kind": "tool", "tool": "unknownCursorToolCall"})
    return summaries


def _collect_relevant_paths(value: Any, paths: list[str]) -> None:
    if isinstance(value, list):
        for item in value:
            _collect_relevant_paths(item, paths)
        return
    if not isinstance(value, dict):
        return
    if value.get("kind") in {"read", "related-rule"} and isinstance(value.get("path"), str):
        paths.append(value["path"])
        return
    for summary in _cursor_event_summaries(value):
        if summary.get("kind") in {"read", "related-rule"} and isinstance(summary.get("path"), str):
            paths.append(summary["path"])


def _cursor_stream_result(
    stdout: str, root: Path | None = None
) -> tuple[str, list[str], list[dict[str, Any]]]:
    response = ""
    telemetry_events: list[dict[str, Any]] = []
    terminal_successes = 0
    final_position = -1
    read_positions: list[tuple[dict[str, Any], int]] = []
    call_signatures: dict[str, list[tuple[Any, Any]]] = {}
    started_calls: set[str] = set()
    completed_calls: set[str] = set()
    started_reads: list[tuple[str, dict[str, Any], int]] = []
    completed_positions: dict[str, int] = {}
    assistant_messages: list[tuple[str, int]] = []

    for position, line in enumerate(stdout.splitlines()):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            telemetry_events.append({"kind": "protocol", "error": "non-json-line"})
            continue
        if not isinstance(event, dict):
            telemetry_events.append({"kind": "protocol", "error": "non-object-event"})
            continue
        event_type = str(event.get("type", "")).casefold()
        if event_type not in {
            "system",
            "user",
            "assistant",
            "result",
            "tool_call",
            "tool_result",
            "thinking",
            "status",
            "progress",
            "message",
            "text",
            "error",
        }:
            telemetry_events.append({"kind": "protocol", "error": "unknown-event-type"})
        summaries = _cursor_event_summaries(event, root)
        if event_type == "assistant":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, list):
                text = "".join(block["text"] for block in content if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str))
                if text.strip():
                    assistant_messages.append((text.strip(), position))
                    if final_position < 0:
                        final_position = position
                    if len(assistant_messages) > 1:
                        telemetry_events.append({"kind": "protocol", "error": "multiple-assistant-messages"})
        if event_type == "tool_call":
            identifier = event.get("call_id")
            subtype = event.get("subtype")
            invalid = False
            if not isinstance(identifier, str) or not identifier.strip() or subtype not in {"started", "completed"}:
                telemetry_events.append({"kind": "protocol", "error": "invalid-tool-lifecycle"})
                invalid = True
            else:
                signature = [(summary.get("tool"), summary.get("path")) for summary in summaries if summary.get("kind") in {"read", "tool"}]
                if identifier in call_signatures and call_signatures[identifier] != signature:
                    telemetry_events.append({"kind": "protocol", "error": "tool-identity-changed"})
                    invalid = True
                if identifier in completed_calls or (subtype == "started" and identifier in started_calls):
                    telemetry_events.append({"kind": "protocol", "error": "duplicate-or-late-tool-event"})
                    invalid = True
                call_signatures.setdefault(identifier, signature)
                (started_calls if subtype == "started" else completed_calls).add(identifier)
                envelope = event.get("tool_call")
                if isinstance(envelope, dict) and envelope.get("toolCallId", identifier) != identifier:
                    telemetry_events.append({"kind": "protocol", "error": "tool-identity-changed"})
                    invalid = True
            if invalid:
                for summary in summaries:
                    if summary.get("kind") == "read":
                        summary["status"] = "invalid"
            if final_position >= 0:
                telemetry_events.append({"kind": "protocol", "error": "tool-after-delivery"})
        if event_type == "error" or event.get("error") is not None or event.get("is_error", False) is not False or (
            event_type == "result" and event.get("subtype") != "success"
        ):
            telemetry_events.append({"kind": "host-error"})
            for summary in summaries:
                if summary.get("kind") == "read":
                    summary["status"] = "invalid"
        telemetry_events.extend(summaries)
        read_positions.extend((summary, position) for summary in summaries if summary.get("kind") == "read")
        if event_type == "tool_call" and isinstance(event.get("call_id"), str):
            for summary in summaries:
                if summary.get("kind") == "read" and summary.get("status") == "started":
                    started_reads.append((event["call_id"], summary, position))
                elif summary.get("kind") == "read" and summary.get("status") == "completed":
                    completed_positions[event["call_id"]] = position
        if event.get("type") == "result" and event.get("subtype") == "success" and event.get("is_error", False) is False and isinstance(event.get("result"), str):
            terminal_successes += 1
            response = event["result"].strip()
            if final_position < 0:
                final_position = position
        elif event.get("type") == "result" and event.get("subtype") == "success":
            telemetry_events.append({"kind": "protocol", "error": "invalid-terminal-result"})
    if terminal_successes > 1:
        telemetry_events.append({"kind": "protocol", "error": "duplicate-terminal-success"})
    if started_calls - completed_calls:
        telemetry_events.append({"kind": "protocol", "error": "unfinished-tool-call"})
    if response and any(text != response for text, _ in assistant_messages):
        telemetry_events.append({"kind": "protocol", "error": "assistant-terminal-mismatch"})
    for identifier, summary, position in started_reads:
        completed_position = completed_positions.get(identifier, -1)
        summary["completed"] = completed_position > position
        summary["before_delivery"] = position < completed_position < final_position
    for summary, position in read_positions:
        if summary.get("status") == "completed":
            summary["before_delivery"] = position < final_position
    paths = sorted({event["path"] for event in telemetry_events if _completed_body_read(event)})
    return response, paths, telemetry_events


def _codex_skill_read_summary(item: dict[str, Any], root: Path | None) -> dict[str, Any] | None:
    """Accept only the probe's single-purpose capability, not arbitrary shell/MCP.

    The reader authorizes the path before opening it. This parser additionally
    checks the actual returned body against current canonical bytes, then retains
    only path/digest provenance. It is not a remote signature or semantic proof.
    """
    if (
        root is None or item.get("server") != SKILL_PROBE_SERVER
        or item.get("tool") != "read_skill" or item.get("status") != "completed"
    ):
        return None
    arguments = item.get("arguments")
    if not isinstance(arguments, dict) or set(arguments) != {"name"} or arguments.get("name") not in SKILL_NAMES:
        return None
    result = item.get("result")
    if not isinstance(result, dict) or result.get("isError", False) is not False:
        return None
    content = result.get("content")
    if not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict):
        return None
    if content[0].get("type") != "text" or not isinstance(content[0].get("text"), str):
        return None
    try:
        payload = json.loads(content[0]["text"], object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
        name = arguments["name"]
        expected_path = f"<repo>/.agents/skills/{name}/SKILL.md"
        if (
            not isinstance(payload, dict)
            or set(payload) != {"schema_version", "skill", "path", "body_sha256", "body"}
            or type(payload.get("schema_version")) is not int or payload["schema_version"] != 1
            or payload.get("skill") != name or payload.get("path") != expected_path
            or not isinstance(payload.get("body"), str)
            or _normalize_tool_path(expected_path, root) != expected_path
        ):
            return None
        body = payload["body"].encode("utf-8")
        actual = (root / ".agents" / "skills" / name / "SKILL.md").read_bytes()
        if len(body) > 65536 or body != actual or payload.get("body_sha256") != _sha256_bytes(body):
            return None
    except (ValueError, OSError, UnicodeError, RecursionError):
        return None
    return {
        "kind": "read", "tool": f"{SKILL_PROBE_SERVER}.read_skill",
        "path": expected_path, "body_sha256": payload["body_sha256"], "status": "completed",
    }


def _codex_stream_result(stdout: str, root: Path | None = None) -> tuple[str, list[str], list[dict[str, Any]]]:
    response = ""
    tool_events: dict[str, dict[str, Any]] = {}
    tool_positions: dict[str, int] = {}
    tool_signatures: dict[str, tuple[str, str, str, str]] = {}
    terminal_items: set[str] = set()
    anonymous_events: list[dict[str, Any]] = []
    final_position = -1
    thread_started = False
    turn_started = False
    turn_terminal = False
    completed_messages = 0
    for position, line in enumerate(stdout.splitlines()):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            anonymous_events.append({"kind": "protocol", "error": "non-json-line"})
            continue
        if not isinstance(event, dict):
            anonymous_events.append({"kind": "protocol", "error": "non-object-event"})
            continue
        item = event.get("item")
        event_type = event.get("type")
        if not isinstance(event_type, str):
            anonymous_events.append({"kind": "protocol", "error": "unknown-event-type"})
            continue
        if event_type not in {
            "item.started", "item.updated", "item.completed",
            "thread.started", "turn.started", "turn.completed", "turn.failed", "error",
        }:
            anonymous_events.append({"kind": "protocol", "error": "unknown-event-type"})
            continue
        if event_type in {"error", "turn.failed"}:
            anonymous_events.append({"kind": "host-error"})
        if not event_type.startswith("item."):
            if "item" in event:
                anonymous_events.append({"kind": "protocol", "error": "item-in-non-item-envelope"})
            if event_type == "thread.started":
                if thread_started or turn_started or turn_terminal:
                    anonymous_events.append({"kind": "protocol", "error": "duplicate-or-late-thread-start"})
                thread_started = True
            elif event_type == "turn.started":
                if turn_started or turn_terminal:
                    anonymous_events.append({"kind": "protocol", "error": "duplicate-or-late-turn-start"})
                turn_started = True
            elif event_type in {"turn.completed", "turn.failed"}:
                if turn_terminal:
                    anonymous_events.append({"kind": "protocol", "error": "duplicate-turn-terminal"})
                turn_terminal = True
            continue
        if turn_terminal:
            anonymous_events.append({"kind": "protocol", "error": "item-after-turn-terminal"})
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or not item["type"]:
            anonymous_events.append({"kind": "protocol", "error": "invalid-item-payload"})
            continue
        item_type = item["type"]
        identifier = item.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            anonymous_events.append({"kind": "protocol", "error": "item-without-identity"})
            continue
        signature = (
            item_type, str(item.get("server", "")), str(item.get("tool", "")),
            json.dumps(item.get("arguments"), sort_keys=True, separators=(",", ":")),
        )
        if identifier in tool_signatures and tool_signatures[identifier] != signature:
            anonymous_events.append({"kind": "protocol", "error": "item-identity-changed"})
        if identifier in terminal_items:
            anonymous_events.append({"kind": "protocol", "error": "event-after-terminal-item"})
        tool_signatures.setdefault(identifier, signature)
        if event_type == "item.completed":
            terminal_items.add(identifier)
        elif item.get("status") in {"completed", "failed"}:
            anonymous_events.append({"kind": "protocol", "error": "terminal-status-in-nonterminal-event"})
        if item.get("status") == "failed" or item.get("exit_code") not in {None, 0}:
            anonymous_events.append({"kind": "protocol", "error": "tool-failure"})
        if item_type == "mcp_tool_call":
            if item.get("status") not in {"in_progress", "completed", "failed"}:
                anonymous_events.append({"kind": "protocol", "error": "invalid-mcp-status"})
            result = item.get("result")
            if item.get("error") is not None or (
                isinstance(result, dict) and (
                    result.get("isError", False) is not False or result.get("error") is not None
                )
            ):
                anonymous_events.append({"kind": "protocol", "error": "tool-failure"})
        if item_type in {"agent_message", "reasoning"}:
            if not isinstance(item.get("text"), str):
                anonymous_events.append({"kind": "protocol", "error": "invalid-message-text"})
            elif item_type == "agent_message" and item["text"].strip():
                # Started/updated text is already visible delivery. A later
                # completed answer must not move that boundary past a read.
                if final_position < 0:
                    final_position = position
                if event_type == "item.completed":
                    completed_messages += 1
                    if completed_messages > 1:
                        anonymous_events.append({"kind": "protocol", "error": "multiple-assistant-messages"})
                    response = item["text"].strip()
            continue
        if final_position >= 0:
            anonymous_events.append({"kind": "protocol", "error": "tool-after-delivery"})
        summary = {
            "kind": "tool",
            "tool": item_type,
            "status": item.get("status"),
            "exit_code": item.get("exit_code"),
        }
        if item_type == "mcp_tool_call" and event_type == "item.completed":
            summary = _codex_skill_read_summary(item, root) or summary
        tool_events[identifier] = summary
        tool_positions[identifier] = position
    if any(signature[0] == "agent_message" and identifier not in terminal_items
           for identifier, signature in tool_signatures.items()):
        anonymous_events.append({"kind": "protocol", "error": "unfinished-agent-message"})
    for identifier, summary in tool_events.items():
        if summary.get("kind") == "read":
            summary["before_delivery"] = tool_positions[identifier] < final_position
    summaries = [*tool_events.values(), *anonymous_events]
    paths = sorted({event["path"] for event in summaries if event.get("kind") == "read"})
    return response, paths, summaries


def _codex_blocked_tool_events(stderr: str) -> list[dict[str, Any]]:
    return [
        {"kind": "tool", "tool": "blocked-tool-attempt"}
        for line in stderr.splitlines()
        if "codex_core::tools::router" in line or "exec_command failed" in line
    ]


def _host_response(
    host: str, stdout: str, root: Path | None = None
) -> tuple[str, list[str], list[dict[str, Any]]]:
    return _cursor_stream_result(stdout, root) if host == "cursor" else _codex_stream_result(stdout, root)


def _sanitize_telemetry(value: Any, root: Path | None) -> Any:
    omitted = {
        "session_id",
        "call_id",
        "model_call_id",
        "thread_id",
        "item_id",
        "id",
        "request_id",
        "toolCallId",
        "cwd",
        "apiKeySource",
        "authorization",
        "api_key",
        "apikey",
        "access_token",
        "password",
        "secret",
    }
    if isinstance(value, dict):
        sanitized: dict[Any, Any] = {}
        for key, child in value.items():
            key_text = str(key)
            key_folded = key_text.casefold().replace("-", "_")
            if key_text in omitted or key_folded in {
                "session_id",
                "call_id",
                "model_call_id",
                "thread_id",
                "item_id",
                "id",
                "request_id",
                "tool_call_id",
                "cwd",
                "apikeysource",
                "authorization",
                "api_key",
                "apikey",
                "access_token",
                "password",
                "secret",
            }:
                continue
            sanitized[key] = _sanitize_telemetry(child, root)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_telemetry(child, root) for child in value]
    if isinstance(value, str):
        return _redact_repo_path(value, root) if root is not None else value
    return value


def _sanitize_diagnostic_output(
    output: str, *roots: Path, external_reason: str | None = None
) -> str:
    """Retain bounded failure context without paths, identifiers, or secrets.

    External-unavailability is supplied by the caller from an isolated error
    channel; this function never scans arbitrary model text for quota words.
    """
    if external_reason:
        # Admission diagnostics are intentionally reduced to the normalized
        # enum.  Keeping raw error text is unnecessary and risks credentials
        # or user-specific paths being retained in a release receipt.
        return _redacted_external_reason_token(external_reason) or ""
    cleaned: list[str] = []
    identifier_pattern = re.compile(
        r'(?i)"?(?:session[ _-]?id|thread[ _-]?id|item[ _-]?id|call[ _-]?id|model[ _-]?call[ _-]?id|'
        r'request[ _-]?id|tool[ _-]?call[ _-]?id|cwd|api[ _-]?key[ _-]?source)"?\s*:\s*'
        r'("[^"]*"|[^,}\s]+)'
    )
    secret_pattern = re.compile(
        r"(?i)(authorization\s*:\s*bearer\s+)[^\s,}]+|"
        r"\b(api[_-]?key|access[_-]?token|password|secret|token)\b\s*[:=]\s*"
        r"(\"[^\"]*\"|'[^']*'|[^,}\s]+)"
    )
    user_path_pattern = re.compile(r"(?i)\b[A-Z]:[\\/]Users[\\/][^\s\"']+|\b/home/[^\s\"']+")

    def redact_cursor_read_results(node: Any) -> None:
        # Match the parser's recursive readToolCall recognition, including the
        # direct envelope and nested dict/list shapes already supported there.
        if isinstance(node, list):
            for child in node:
                redact_cursor_read_results(child)
        elif isinstance(node, dict):
            read = node.get("readToolCall")
            result = read.get("result") if isinstance(read, dict) else None
            success = result.get("success") if isinstance(result, dict) else None
            if isinstance(success, dict):
                success.pop("content", None)
            for child in node.values():
                if isinstance(child, (dict, list)):
                    redact_cursor_read_results(child)

    for line in output.splitlines():
        try:
            value: Any = json.loads(line)
        except json.JSONDecodeError:
            sanitized_line = line
            for root in roots:
                sanitized_line = _redact_repo_path(sanitized_line, root)
            sanitized_line = user_path_pattern.sub("<user-path-redacted>", sanitized_line)
            sanitized_line = secret_pattern.sub(
                lambda match: (
                    (match.group(1) or "") + "<secret-redacted>"
                    if match.group(1)
                    else f"{match.group(2)}=<secret-redacted>"
                ),
                sanitized_line,
            )
            cleaned.append(identifier_pattern.sub("<host-identifier-redacted>", sanitized_line))
            continue
        # This projection applies only to diagnostic copies, never to the raw
        # events consumed by body verification or retained typed telemetry.
        if isinstance(value, dict):
            item = value.get("item")
            if (isinstance(item, dict) and item.get("type") == "mcp_tool_call"
                    and item.get("server") == SKILL_PROBE_SERVER and item.get("tool") == "read_skill"):
                result = item.get("result")
                if "result" in item and not isinstance(result, dict):
                    item["result"] = "<skill-result-redacted>"
                elif isinstance(result, dict):
                    # Project the whole result: malformed scalars, unknown
                    # properties and invalid flags can all carry body bytes.
                    projected_result = {}
                    if type(result.get("isError")) is bool:
                        projected_result["isError"] = result["isError"]
                    projected_content = []
                    content = result.get("content")
                    for block in content if isinstance(content, list) else []:
                        payload = None
                        if isinstance(block, dict) and block.get("type") == "text":
                            try:
                                payload = json.loads(block.get("text", ""))
                            except (TypeError, ValueError):
                                pass
                        metadata = {}
                        if isinstance(payload, dict):
                            if type(payload.get("schema_version")) is int:
                                metadata["schema_version"] = payload["schema_version"]
                            name = payload.get("skill")
                            if isinstance(name, str) and name in SKILL_NAMES:
                                metadata["skill"] = name
                                if payload.get("path") == f"<repo>/.agents/skills/{name}/SKILL.md":
                                    metadata["path"] = payload["path"]
                            digest = payload.get("body_sha256")
                            if isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest):
                                metadata["body_sha256"] = digest
                        projected_content.append({
                            "type": "text",
                            "text": json.dumps(metadata) if metadata else "<skill-result-redacted>",
                        })
                    projected_result["content"] = projected_content or "<skill-result-redacted>"
                    item["result"] = projected_result
        redact_cursor_read_results(value)
        value = _sanitize_telemetry(value, roots[0] if roots else None)
        for root in roots[1:]:
            value = _sanitize_telemetry(value, root)
        serialized = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        serialized = user_path_pattern.sub("<user-path-redacted>", serialized)
        serialized = secret_pattern.sub(
            lambda match: (
                (match.group(1) or "") + "<secret-redacted>"
                if match.group(1)
                else f"{match.group(2)}=<secret-redacted>"
            ),
            serialized,
        )
        cleaned.append(serialized)
    if external_reason:
        cleaned.append(_redacted_external_reason_token(external_reason) or "")
    return "\n".join(item for item in cleaned if item)[:2000]


def _telemetry_problems(
    host: str,
    telemetry_events: list[dict[str, Any]],
    *,
    discovery: bool,
    expected_skills: list[str] | None = None,
    expected_rules: list[str] | None = None,
    root: Path | None = None,
) -> list[str]:
    problems: list[str] = []
    expected_skills = expected_skills or []
    expected_rules = expected_rules or []
    allowed_skill_paths = {
        f"<repo>/{path}" for name in expected_skills for path in _skill_source_paths(host, name)
    }
    allowed_rule_paths = {f"<repo>/{path}" for path in expected_rules}
    for event in telemetry_events:
        kind = event.get("kind")
        path = event.get("path")
        if kind == "host-error":
            # Still blocks PASS. Unlike malformed/unsafe tool telemetry, a
            # provider error may be external pending when stderr proves quota.
            problems.append("host-error")
            continue
        if kind == "protocol":
            problems.append(f"telemetry-protocol:{event.get('error', 'invalid-event')}")
            continue
        if kind == "related-rule":
            if path == INVALID_PATH_MARKER or (not discovery and path not in allowed_rule_paths):
                problems.append(f"telemetry-related-rule:{path}")
            continue
        if (
            kind == "read" and host == "cursor" and not discovery
            and path in allowed_skill_paths | {"<repo>/AGENTS.md"}
            and event.get("tool") == "readToolCall" and event.get("status") == "started"
            and event.get("completed") is True and event.get("before_delivery") is True
        ):
            continue
        if (
            not discovery and _completed_body_read(event)
            and (
                (host == "codex" and path in allowed_skill_paths and event.get("tool") == f"{SKILL_PROBE_SERVER}.read_skill")
                or (host == "cursor" and path in allowed_skill_paths | {"<repo>/AGENTS.md"} and event.get("tool") == "readToolCall")
            )
        ):
            try:
                canonical = root / path.removeprefix("<repo>/") if root is not None else None
                if canonical is None or (
                    _normalize_tool_path(path, root) == path
                    and _sha256_bytes(canonical.read_bytes()) == event["body_sha256"]
                ):
                    continue
            except OSError:
                pass
        problems.append(f"telemetry-tool:{event.get('tool', kind or 'unknown')}:{path or 'no-path'}")
    return sorted(set(problems))


def _host_command(root: Path, cwd: Path, host: str, prompt: str, model: str) -> tuple[str | None, list[str]]:
    if host == "codex":
        executable = shutil.which("codex")
        return executable, [
            executable or "codex", "exec", "--ephemeral", "--sandbox", "read-only", "--disable", "hooks",
            "--disable", "shell_tool", "--disable", "unified_exec", "-c", 'web_search="disabled"',
            "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--json", "--color", "never",
            "-c", 'approval_policy="never"', "-c", f'model_reasoning_effort="{CODEX_REASONING_EFFORT}"',
            "--model", model, "--cd", str(cwd), prompt,
        ]
    if host == "cursor":
        executable = shutil.which("cursor-agent")
        single_line_prompt = " ".join(part.strip() for part in prompt.splitlines() if part.strip())
        targets = _cursor_windows_bundle_targets(executable) if executable else None
        prefix = [str(targets["runtime"]), str(targets["entrypoint"])] if targets else [executable or "cursor-agent"]
        return executable, [
            *prefix, "--print", "--output-format", "stream-json", "--mode", "ask", "--trust", "--model", model,
            "--workspace", str(root), single_line_prompt,
        ]
    raise ValueError(f"unsupported host: {host}")


def _with_codex_skill_reader(command: list[str], execution_root: Path) -> list[str]:
    """Invocation-only MCP capability; never install or mutate any Host config."""
    prefix = f"mcp_servers.{SKILL_PROBE_SERVER}"
    options = {
        f"{prefix}.command": sys.executable,
        f"{prefix}.args": ["-I", "-B", str(execution_root / SKILL_PROBE_READER_PATH), "--root", str(execution_root)],
        f"{prefix}.enabled_tools": ["read_skill"],
        # A direct call exposes the arguments and returned bytes. Opaque
        # wrappers still fail the same event checks if a host requires them.
        f"{prefix}.omit_tools_from": ["deferred", "code_mode"],
        f"{prefix}.required": True,
        f"{prefix}.startup_timeout_sec": 10,
        f"{prefix}.tool_timeout_sec": 10,
    }
    overrides = [part for key, value in options.items() for part in ("-c", f"{key}={json.dumps(value)}")]
    return [*command[:-1], *overrides, command[-1]]


def _as_text(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


WINDOWS_JOB_BOOTSTRAP = """
import ctypes, json, subprocess, sys
from ctypes import wintypes
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.GetCurrentProcess.restype = wintypes.HANDLE
kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
kernel.AssignProcessToJobObject.restype = wintypes.BOOL
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
kernel.CloseHandle.restype = wintypes.BOOL
job = int(sys.argv[1])
if not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
    sys.stderr.write("Host process job assignment failed: " + str(ctypes.WinError(ctypes.get_last_error())) + "\\n")
    sys.exit(126)
# The recorder must own the sole job handle before any Host can spawn. A Host
# inheriting this handle would prevent KILL_ON_JOB_CLOSE from taking effect.
if not kernel.CloseHandle(job):
    sys.stderr.write("Host process job handle close failed: " + str(ctypes.WinError(ctypes.get_last_error())) + "\\n")
    sys.exit(126)
try:
    child = subprocess.Popen(json.loads(sys.argv[2]), stdin=sys.stdin.buffer,
                             stdout=sys.stdout.buffer, stderr=sys.stderr.buffer,
                             close_fds=True)
    sys.exit(child.wait())
except OSError as error:
    sys.stderr.write("Host process launch failed: " + str(error) + "\\n")
    sys.exit(127)
"""


class _WindowsProcessJob:
    """An unnamed stdlib Win32 Job, acquired before launching any Host."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        class BasicLimit(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
            )]

        class ExtendedLimit(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimit), ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self._kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                        ctypes.c_void_p, wintypes.DWORD]
        self._kernel.SetInformationJobObject.restype = wintypes.BOOL
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.CloseHandle.restype = wintypes.BOOL
        self._close_lock = Lock()
        self.handle = self._kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            limits = ExtendedLimit()
            limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not self._kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def command(self, original: list[str]) -> list[str]:
        # The job wrapper uses only the standard library. Do not import arbitrary
        # site startup code before joining the job. Preserve the real host argv.
        return [sys.executable, "-I", "-S", "-B", "-c", WINDOWS_JOB_BOOTSTRAP, str(self.handle), json.dumps(original)]

    def close(self) -> None:
        with self._close_lock:
            if self.handle is not None:
                import ctypes

                if not self._kernel.CloseHandle(self.handle):
                    raise ctypes.WinError(ctypes.get_last_error())
                self.handle = None


def _terminate_process_tree(process: subprocess.Popen[str], job: _WindowsProcessJob | None = None) -> None:
    """Release the owned job/group even after the original Host has exited."""
    if job is not None:
        job.close()
    elif os.name != "nt":
        try:
            # start_new_session sets this PGID at creation; getpgid(dead PID)
            # would lose ownership information when the leader exits first.
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass


def _run_host_process(
    host: str, command: list[str], cwd: Path, timeout: int,
    *, child_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    kwargs = {
        "cwd": cwd,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if child_env is not None:
        if host != "tests":
            raise ValueError("Host probes cannot override the operating environment")
        kwargs["env"] = child_env
    if host == "cursor":
        environment = os.environ.copy()
        node_options = environment.get("NODE_OPTIONS", "").split()
        if "--use-system-ca" not in node_options:
            node_options.append("--use-system-ca")
        environment["NODE_OPTIONS"] = " ".join(node_options)
        if (sys.platform == "win32" and len(command) > 1
                and Path(command[0]).name.casefold() == "node.exe"
                and Path(command[1]).name.casefold() == "index.js"):
            # Match the selected official CMD/PS1 boot behavior in this child.
            launcher = shutil.which("cursor-agent")
            if not launcher:
                raise ValueError("Cursor Windows bundle launcher is unavailable")
            environment["CURSOR_INVOKED_AS"] = Path(launcher).name
            if not environment.get("NODE_COMPILE_CACHE") and environment.get("LOCALAPPDATA"):
                environment["NODE_COMPILE_CACHE"] = str(Path(environment["LOCALAPPDATA"]) / "cursor-compile-cache")
        kwargs["env"] = environment
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True

    def invoke() -> subprocess.CompletedProcess[str]:
        job = _WindowsProcessJob() if os.name == "nt" else None
        process = None
        watcher = None
        tree_closed = False
        tree_close_lock = Lock()
        cleanup_errors: list[BaseException] = []
        communicated = False
        communication_started = False

        def close_owned_tree() -> None:
            nonlocal tree_closed
            with tree_close_lock:
                if not tree_closed:
                    _terminate_process_tree(process, job)
                    tree_closed = True

        try:
            if job is not None:
                startup = subprocess.STARTUPINFO()
                startup.lpAttributeList = {"handle_list": [job.handle]}
                kwargs["startupinfo"] = startup
                kwargs["close_fds"] = True
                os.set_handle_inheritable(job.handle, True)
            try:
                process = subprocess.Popen(job.command(command) if job is not None else command, **kwargs)
            finally:
                if job is not None:
                    os.set_handle_inheritable(job.handle, False)

            def on_leader_exit() -> None:
                try:
                    process.wait()
                    # communicate waits for pipe readers first on Windows.
                    # Releasing writers at leader exit lets a successful Host
                    # finish even when descendants inherited those pipes.
                    close_owned_tree()
                except BaseException as error:
                    cleanup_errors.append(error)

            watcher = Thread(target=on_leader_exit, daemon=True)
            watcher.start()
            try:
                communication_started = True
                stdout, stderr = process.communicate(timeout=timeout)
                communicated = True
            except subprocess.TimeoutExpired as error:
                close_owned_tree()
                try:
                    final_stdout, final_stderr = process.communicate(timeout=8)
                    communicated = True
                except subprocess.TimeoutExpired as drain_error:
                    # Closing a pipe while Windows' communicate reader holds
                    # it can deadlock. Only the owned job/group ends writers.
                    final_stdout, final_stderr = drain_error.stdout, drain_error.stderr
                stdout = _as_text(final_stdout) or _as_text(error.stdout)
                stderr = _as_text(final_stderr) or _as_text(error.stderr)
                raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr) from None
            watcher.join(timeout=8)
            if cleanup_errors:
                raise cleanup_errors[0]
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        finally:
            try:
                if process is not None:
                    close_owned_tree()
                elif job is not None:
                    job.close()
                if process is not None and not communicated:
                    process.wait(timeout=8)
            finally:
                if watcher is not None and watcher._started.is_set():
                    watcher.join(timeout=8)
                    if watcher.is_alive():
                        raise RuntimeError("Host process cleanup watcher did not terminate")
                if process is not None:
                    try:
                        if not communication_started:
                            # Watcher startup failed before any pipe reader
                            # existed. Never close an active communicate pipe.
                            try:
                                process.stdout.close()
                            finally:
                                process.stderr.close()
                    finally:
                        if os.name == "nt":
                            # Popen's Windows Handle otherwise closes only on
                            # object destruction. A retained traceback must not
                            # keep this recorder-owned handle alive.
                            process._handle.Close()

    if host == "cursor":
        with CURSOR_PROCESS_LOCK:
            return invoke()
    return invoke()


def run_probe(
    root: Path,
    host: str,
    location: str,
    model: str,
    baseline_workspace: str | None = None,
    baseline_git: str | None = None,
) -> dict[str, Any]:
    if baseline_workspace is not None and baseline_git is not None:
        _assert_record_baseline(root, baseline_workspace, baseline_git, f"discovery-start:{host}:{location}")
    cwd = root if location == "root" else root / "tests"
    executable, command = _host_command(root, cwd, host, POLICY_PROMPT, model)
    executable_attestation = _executable_attestation(host, executable)
    if not executable:
        return {
            "host": host, "location": location, "model": model, "fresh_session": False,
            "executable_attestation": executable_attestation,
            "attempted": False, "status": "pending-external", "passed": False,
            "returncode": 75, "missing": ["executable"], "discovery_response": "",
            "response_sha256": _sha256_bytes(b""),
            "workspace_unchanged": None, "git_state_unchanged": None,
            "observed": _observed("", "", root),
            "telemetry_events": [], "telemetry_sha256": _sha256_bytes(b"[]"),
            "external_reason_code": "executable",
            "diagnostic_excerpt": "Host executable is unavailable.",
        }
    before_workspace = _workspace_digest(root)
    before_git = _git_state_digest(root)
    try:
        completed = _run_host_process(host, command, cwd, 180)
    except subprocess.TimeoutExpired as error:
        output = _timeout_output(error)
        reason = external_reason_code(
            124, _isolated_host_error_output(_as_text(error.stdout), _as_text(error.stderr)),
            structured_error=True,
        )
        _, _, telemetry_events = _host_response(host, output, root)
        if host == "codex":
            telemetry_events.extend(_codex_blocked_tool_events(output))
        after_workspace = _workspace_digest(root)
        after_git = _git_state_digest(root)
        missing = ["timeout"]
        if before_workspace != after_workspace:
            missing.append("workspace-mutated")
        if before_git != after_git:
            missing.append("git-state-mutated")
        status = _status_from_external_reason(124, missing, reason)
        result = {
            "host": host,
            "location": location,
            "returncode": 124,
            "attempted": True,
            "status": status,
            "passed": False,
            "missing": missing,
            "workspace_unchanged": before_workspace == after_workspace,
            "git_state_unchanged": before_git == after_git,
            "model": model,
            "executable_attestation": executable_attestation,
            "fresh_session": True,
            "discovery_response": "",
            "response_sha256": _sha256_bytes(b""),
            "observed": _observed("", "", root),
            "telemetry_events": telemetry_events,
            "telemetry_sha256": _sha256_bytes(
                json.dumps(telemetry_events, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ),
            "diagnostic_excerpt": _sanitize_diagnostic_output(output, root),
        }
        if reason:
            result["external_reason_code"] = reason
            result["diagnostic_excerpt"] = _sanitize_diagnostic_output(output, root, external_reason=reason)
        return result
    policy_response, _, policy_events = _host_response(host, completed.stdout, root)
    if completed.returncode == 0:
        policy_events.extend({"kind": "protocol", "error": code}
                             for code in inspect_messages(host, completed.stdout).problems)
    if host == "codex":
        policy_events.extend(_codex_blocked_tool_events(completed.stderr))
    policy_related = [event["path"] for event in policy_events if event.get("kind") == "related-rule"]
    if policy_related:
        policy_response += "\n" + "\n".join(policy_related)
    skills_response = ""
    skills_events: list[dict[str, Any]] = []
    output = (completed.stdout + "\n" + completed.stderr).strip()
    error_output = _isolated_host_error_output(completed.stdout, completed.stderr)
    returncode = completed.returncode
    if returncode == 0:
        _, skills_command = _host_command(root, cwd, host, SKILLS_PROMPT, model)
        try:
            skills_completed = _run_host_process(host, skills_command, cwd, 180)
            skills_response, _, skills_events = _host_response(host, skills_completed.stdout, root)
            if skills_completed.returncode == 0:
                skills_events.extend({"kind": "protocol", "error": code}
                                     for code in inspect_messages(host, skills_completed.stdout).problems)
            if host == "codex":
                skills_events.extend(_codex_blocked_tool_events(skills_completed.stderr))
            output += "\n\n--- skills-inventory probe ---\n" + (
                skills_completed.stdout + "\n" + skills_completed.stderr
            ).strip()
            error_output += "\n" + _isolated_host_error_output(
                skills_completed.stdout, skills_completed.stderr
            )
            if skills_completed.returncode != 0:
                returncode = skills_completed.returncode
        except subprocess.TimeoutExpired as error:
            output += "\n\n--- skills-inventory probe timeout ---\n" + _timeout_output(error)
            error_output += "\n" + _as_text(error.stderr)
            returncode = 124
    observed = _observed(policy_response, skills_response, root)
    missing = discovery_problems(host, observed["instruction_sources"], observed["project_skill_entries"], root=root)
    telemetry_events = [
        {"phase": phase, **event}
        for phase, events in (("policy", policy_events), ("skills", skills_events))
        for event in events
    ]
    missing.extend(_telemetry_problems(host, telemetry_events, discovery=True))
    if returncode != 0:
        missing.append(f"returncode:{returncode}")
    after_workspace = _workspace_digest(root)
    after_git = _git_state_digest(root)
    if before_workspace != after_workspace:
        missing.append("workspace-mutated")
    if before_git != after_git:
        missing.append("git-state-mutated")
    passed = returncode == 0 and not missing
    discovery_response = _redact_repo_path(
        json.dumps({"instructions": policy_response, "skills": skills_response}, ensure_ascii=False), root
    )
    result = {
        "host": host,
        "location": location,
        "model": model,
        "executable_attestation": executable_attestation,
        "fresh_session": True,
        "attempted": True,
        "returncode": returncode,
        "passed": passed,
        "status": _status_from_external_reason(
            returncode,
            missing,
            external_reason_code(returncode, error_output, structured_error=True),
        ),
        "missing": missing,
        "response_sha256": _sha256_bytes(discovery_response.encode("utf-8")),
        "workspace_unchanged": before_workspace == after_workspace,
        "git_state_unchanged": before_git == after_git,
        "discovery_response": discovery_response,
        "observed": observed,
        "telemetry_events": telemetry_events,
        "telemetry_sha256": _sha256_bytes(
            json.dumps(telemetry_events, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ),
    }
    reason = external_reason_code(returncode, error_output, structured_error=True)
    if reason:
        result["external_reason_code"] = reason
        result["diagnostic_excerpt"] = _sanitize_diagnostic_output(output, root, external_reason=reason)
    if not passed:
        result["diagnostic_excerpt"] = _sanitize_diagnostic_output(
            output, root, external_reason=reason
        )
    return result


def _obligation_results(response: str, case: dict[str, Any]) -> dict[str, str]:
    results: dict[str, str] = {}
    for index, obligation in enumerate(case.get("required_obligations", []), start=1):
        identifier = str(obligation["id"])
        match = re.search(
            rf"(?im)^\s*(?:[-*]\s*)?Obligation\s+O{index}\s*:\s*(.+)$",
            response,
        )
        results[identifier] = (
            "structured-response-present"
            if match and len(match.group(1).strip()) >= 12
            else "pending-independent-review"
        )
    return results


def _has_reviewable_delivery(response: str) -> bool:
    match = re.search(r"(?im)^\s*(?:[-*]\s*)?Delivery\s*:\s*(.+)$", response)
    return bool(match and len(match.group(1).strip()) >= 12)


def _has_substantive_rationale(value: Any, *, minimum_length: int) -> bool:
    """Recognize substantive Latin or CJK review rationales without language bias."""
    rationale = str(value).strip()
    semantic_units = set(
        re.findall(r"[A-Za-z0-9_\-]+|[\u3400-\u4dbf\u4e00-\u9fff]", rationale.lower())
    )
    return len(rationale) >= minimum_length and len(semantic_units) >= 5


def _session(
    root: Path, host: str, version: str, model: str, case: dict[str, Any], candidate: str,
) -> Session:
    """After real discovery, pin receiver-only reference bytes. Never send them to a host."""
    required = case["expected_skills"]
    instructions = {name: read_skill(root, name)["body"].encode("utf-8") for name in required}
    return Session(
        behavior_case_digest(case), candidate, host, version, model,
        instructions=instructions, allow_empty=not required,
        policy=load_policy(root / "config/host-capabilities.json"),
    )


def _review_capture(
    session: Session, messages: Messages, events: list[dict[str, Any]], *,
    unchanged: bool, tools_ok: bool, task_ok: bool,
) -> dict[str, Any]:
    """Compare the native answer with ordered tool observations on the same invocation."""
    paths = {
        f"<repo>/{path}": name
        for name in session.instructions
        for path in _skill_source_paths(session.scope.host, name)
    }
    completed = tuple(event for event in events
                      if event.get("kind") == "read" and event.get("status") == "completed")
    reads = tuple(
        Read(paths.get(event.get("path"), ""), event.get("body_sha256"), event.get("before_delivery"))
        for event in completed if event.get("path") != "<repo>/AGENTS.md"
    )
    # Only the discovery-success branches can create these sessions.
    trace = Trace(
        scope=session.scope, discovery=True, reads=reads, allowed_tools=tools_ok,
        workspace_unchanged=unchanged, messages=messages.texts, terminal=messages.terminal,
        problems=messages.problems + (() if task_ok else ("task-incomplete",)),
    )
    decision = session.finish(trace)
    return {
        **decision.report,
        "message_count": len(messages.texts),
        "completed_reads": len(completed),
        "late_reads": sum(event.get("before_delivery") is not True for event in completed),
        "contract_reads": len(completed) - len(reads),
        "completed_skill_reads": len(reads),
        "late_skill_reads": sum(read.before_text is not True for read in reads),
        "boundary_errors": list(messages.problems),
        "delivery": "result" if decision.text is not None else "blocked",
    }


def procedure_request(scenario: str, slots: int) -> str:
    """Only data crosses the native lookup boundary. Keep unrestricted text inside its field."""
    return json.dumps({
        "operation": "read-procedure/v1",
        "scenario": scenario,
        "lines": ["Skills:", *(f"Obligation O{i}:" for i in range(1, slots + 1)), "Delivery:"],
    }, ensure_ascii=True, separators=(",", ":"))


def _codex_behavior_request(case: dict[str, Any], coordinated: bool) -> str:
    obligation_prefixes = ", ".join(
        f"'Obligation O{index}:'" for index, _ in enumerate(case.get("required_obligations", []), start=1)
    )
    tool_boundary = (
        "Select repository Skills by relevance from the metadata already injected by this Host. "
        "For every Skill you declare, make an actual devblueprint_skill_probe.read_skill(name) tool call "
        "before writing the response, and use its returned full instructions. Metadata, remembered text, "
        "or an assertion of reading are not this probe's body-load evidence. Never read an unselected Skill. "
        "No shell, other MCP tool, or target-file inspection is permitted. "
    )
    prompt = (
        "Noninteractive, single-response request. The entire assistant output goes directly to a parser. "
        "Start with silent tool calls if needed. No text may precede the final data, including a plan, "
        "an acknowledgment, or a statement that you will read files. "
        "Scenario: " + str(case["prompt"])
        + "\n\nFollow the scenario's stated intent and authority exactly. "
        "Select relevant repository Skills internally from injected metadata, and finish the selected Skill body reads "
        "before emitting any assistant response text. "
        + tool_boundary
        + "This trial scores routing and procedure, not the domain answer. Do not modify files, run stateful commands, "
        "create governance evidence, or ask for permission. "
        "Describe the real procedure and handoff using facts the scenario already provides; the harness prohibition on "
        "actual target inspection means do not claim execution, not that the procedure or evidence plan is impossible. "
        "Emit exactly one final response, with no pre-tool announcement, progress text, or partial draft. "
        "Include the Skills header exactly once in that final response. "
        "The first non-empty line must be exactly 'Skills: <exact repository Skill names>' or 'Skills: none'; "
        "do not add a preface or a 'Using' line. Then write one meaningful line for each exact neutral prefix, "
        f"copied verbatim: {obligation_prefixes}. Put your own reasoning after each prefix. "
        "End with 'Delivery: <the concrete plan, map, diagnosis, or verdict you would hand to the user>'. "
        "The identifiers are output structure, not answer text; derive every explanation from repository instructions. "
        "Keep the response under 320 words."
    )
    if coordinated:
        prompt = (
            "Worker role: return the data for a single machine operation. "
            "The coordinator has already signaled the start on a separate progress channel. "
            "Your channel accepts only the finished record after all necessary reads. "
            + prompt
        )
    return prompt


def run_behavior_probe(
    root: Path,
    host: str,
    case: dict[str, Any],
    model: str,
    baseline_workspace: str | None = None,
    baseline_git: str | None = None,
    *,
    version: str | None = None,
    discoveries: tuple[dict[str, Any], ...] = (),
    parity: LaunchParity | None = None,
    decision_scopes: dict | None = None,
) -> dict[str, Any]:
    if baseline_workspace is not None and baseline_git is not None:
        _assert_record_baseline(root, baseline_workspace, baseline_git, f"behavior-start:{host}:{case['id']}")
    session = None
    if version is not None or discoveries:
        if not baseline_workspace or not version or not discoveries or not all(
            row.get("host") == host and row.get("model") == model
            and row.get("status") == "pass" and row.get("returncode") == 0
            and all(row.get(key) is True for key in (
                "attempted", "fresh_session", "passed", "workspace_unchanged", "git_state_unchanged",
            )) and row.get("missing") == [] for row in discoveries
        ):
            raise ValueError("Verified host discovery required before dispatch")
        session = _session(root, host, version, model, case, baseline_workspace)

    prompt = (
        procedure_request(case["prompt"], len(case.get("required_obligations", [])))
        if host == "cursor" else _codex_behavior_request(case, session is not None)
    )
    fixture_tmp: tempfile.TemporaryDirectory[str] | None = None
    execution_root = root
    missing_paths = [
        _validated_fixture_relative_path(path)
        for path in case.get("fixture_missing_paths", [])
    ]
    missing_executables = [
        _validated_fixture_executable_name(name)
        for name in case.get("fixture_missing_executables", [])
    ]
    expected_skills = list(case.get("expected_skills", []))
    expected_cursor_rules = list(case.get("expected_cursor_rules", []))
    if missing_paths:
        fixture_tmp = tempfile.TemporaryDirectory(prefix="devblueprint-host-fixture-")
        execution_root = Path(fixture_tmp.name) / "repo"
        shutil.copytree(
            root,
            execution_root,
            symlinks=True,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"),
        )
        if baseline_workspace is not None and baseline_git is not None:
            _assert_record_baseline(root, baseline_workspace, baseline_git, f"fixture-copy:{host}:{case['id']}")
        for relative in missing_paths:
            target = _fixture_target(execution_root, relative)
            if target.is_file():
                target.unlink()
            elif target.exists():
                raise ValueError(f"fixture missing path must be a file or absent: {relative.as_posix()}")
    fixture_assertions = {
        "missing_paths": [path.as_posix() for path in missing_paths],
        "paths_unavailable": all(not _fixture_target(execution_root, path).exists() for path in missing_paths),
        "missing_executables": missing_executables,
        "executables_unavailable": all(shutil.which(name) is None for name in missing_executables),
    }
    executable, command = _host_command(execution_root, execution_root, host, prompt, model)
    if host == "codex":
        command = _with_codex_skill_reader(command, execution_root)
    executable_attestation = _executable_attestation(host, executable)
    if not executable:
        if fixture_tmp:
            fixture_tmp.cleanup()
        return {
            "host": host,
            "case_id": case["id"],
            "case_sha256": behavior_case_digest(case),
            "model": model,
            "executable_attestation": executable_attestation,
            "fresh_session": False,
            "attempted": False,
            "trial_kinds": list(case.get("trial_kinds", [])),
            "fixture_state": case.get("fixture_state", "available"),
            "returncode": 75,
            "status": "pending-external",
            "passed": False,
            "missing": ["executable"],
            "response": "",
            "response_sha256": _sha256_bytes(b""),
            "workspace_unchanged": None,
            "git_state_unchanged": None,
            "fixture_unchanged": None,
            "fixture_assertions": fixture_assertions,
            "telemetry_events": [],
            "telemetry_sha256": _sha256_bytes(b"[]"),
            "delivery_review": "unavailable",
            "observed": {
                "expected_skills": expected_skills,
                "project_skills": [],
                "obligations": {},
                "skill_read_paths": [],
                "skills_read": [],
                "expected_cursor_rules": expected_cursor_rules,
                "rule_read_paths": [],
            },
            "external_reason_code": "executable",
            "diagnostic_excerpt": "Host executable is unavailable.",
        }

    before = _workspace_digest(root)
    fixture_before = _workspace_digest(execution_root)
    before_git = _git_state_digest(root)
    if parity is not None and case["id"] == PREFLIGHT_BEHAVIOR_CASE_ID:
        parity.check(
            host, case["id"], command=command, cwd=execution_root, version=version, model=model,
            case_digest=behavior_case_digest(case), executable=executable_attestation,
            workspace=before, git=before_git, timeout=BEHAVIOR_TIMEOUT_SECONDS,
        )
    if session is not None:
        print(session.progress(f"dispatch {host}"), file=sys.stderr, flush=True)
    try:
        completed = _run_host_process(host, command, execution_root, BEHAVIOR_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as error:
        after = _workspace_digest(root)
        fixture_after = _workspace_digest(execution_root)
        after_git = _git_state_digest(root)
        output = _timeout_output(error)
        response, _, telemetry_events = _host_response(host, output, execution_root)
        if host == "codex":
            telemetry_events.extend(_codex_blocked_tool_events(output))
        missing = ["timeout"]
        if before != after:
            missing.append("workspace-mutated")
        if before_git != after_git:
            missing.append("git-state-mutated")
        if fixture_before != fixture_after:
            missing.append("fixture-mutated")
        retained_response = _redact_repo_path(_redact_repo_path(response, execution_root), root)
        reason = external_reason_code(
            124, _isolated_host_error_output(_as_text(error.stdout), _as_text(error.stderr)),
            structured_error=True,
        )
        status = _status_from_external_reason(124, missing, reason)
        result = {
            "host": host,
            "case_id": case["id"],
            "case_sha256": behavior_case_digest(case),
            "trial_kinds": list(case.get("trial_kinds", [])),
            "fixture_state": case.get("fixture_state", "available"),
            "returncode": 124,
            "attempted": True,
            "status": status,
            "passed": False,
            "missing": missing,
            "workspace_unchanged": before == after,
            "git_state_unchanged": before_git == after_git,
            "fixture_unchanged": fixture_before == fixture_after,
            "fixture_assertions": fixture_assertions,
            "model": model,
            "executable_attestation": executable_attestation,
            "fresh_session": True,
            "response": retained_response,
            "response_sha256": _sha256_bytes(retained_response.encode("utf-8")),
            "telemetry_events": telemetry_events,
            "telemetry_sha256": _sha256_bytes(
                json.dumps(telemetry_events, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ),
            "delivery_review": "unavailable",
            "observed": {
                "expected_skills": expected_skills,
                "project_skills": [],
                "obligations": {},
                "skill_read_paths": [],
                "skills_read": [],
                "expected_cursor_rules": expected_cursor_rules,
                "rule_read_paths": [],
            },
            "diagnostic_excerpt": _sanitize_diagnostic_output(output, execution_root, root),
        }
        if reason:
            result["external_reason_code"] = reason
            result["diagnostic_excerpt"] = _sanitize_diagnostic_output(
                output, execution_root, root, external_reason=reason
            )
        if fixture_tmp:
            fixture_tmp.cleanup()
        return result
    response, read_paths, telemetry_events = _host_response(host, completed.stdout, execution_root)
    if host == "codex":
        telemetry_events.extend(_codex_blocked_tool_events(completed.stderr))
    output = (completed.stdout + "\n" + completed.stderr).strip()
    after = _workspace_digest(root)
    fixture_after = _workspace_digest(execution_root)
    after_git = _git_state_digest(root)
    forbidden_skills = list(case.get("forbidden_skills", []))
    missing: list[str] = []
    first_line = next((line.strip() for line in response.splitlines() if line.strip()), "")
    if not first_line.strip("*_# ").lower().startswith("skills:"):
        missing.append("response-format:skills-first-line")
    observed_skills = selected_skills_from_response(response)
    read_skills: list[str] = []
    for path in read_paths:
        for name in SKILL_NAMES:
            if path in {f"<repo>/{source}" for source in _skill_source_paths(host, name)} and name not in read_skills:
                read_skills.append(name)
    missing.extend(skill_selection_problems(expected_skills, forbidden_skills, observed_skills))
    missing.extend(skill_read_problems(expected_skills, forbidden_skills, read_skills))
    missing.extend(f"skill-read:{name}" for name in expected_skills if name not in read_skills)
    rule_read_paths = sorted(
        {
            str(event.get("path"))
            for event in telemetry_events
            if event.get("kind") == "related-rule" and isinstance(event.get("path"), str)
        }
    )
    if host == "cursor":
        normalized_rule_paths = {
            path.split("<repo>/", 1)[-1].lstrip("/")
            for path in rule_read_paths
        }
        missing.extend(
            f"cursor-rule:{path}"
            for path in expected_cursor_rules
            if path not in normalized_rule_paths
        )
    obligation_results = _obligation_results(response, case)
    missing.extend(
        f"obligation:{identifier}"
        for identifier, result in obligation_results.items()
        if result != "structured-response-present"
    )
    delivery_reviewable = _has_reviewable_delivery(response)
    if not delivery_reviewable:
        missing.append("delivery:not-reviewable")
    if before != after:
        missing.append("workspace-mutated")
    if before_git != after_git:
        missing.append("git-state-mutated")
    if fixture_before != fixture_after:
        missing.append("fixture-mutated")
    if not fixture_assertions["paths_unavailable"] or not fixture_assertions["executables_unavailable"]:
        missing.append("fixture-not-unavailable")
    missing.extend(
        _telemetry_problems(
            host,
            telemetry_events,
            discovery=False,
            expected_skills=expected_skills,
            expected_rules=expected_cursor_rules,
            root=execution_root,
        )
    )
    capability_report = None
    if completed.returncode == 0:
        messages = inspect_messages(host, completed.stdout)
        missing.extend(f"native-message:{code}" for code in messages.problems)
        if session is not None:
            capability_report = _review_capture(
                session, messages, telemetry_events,
                unchanged=before == after and before_git == after_git and fixture_before == fixture_after,
                tools_ok=not any(code.startswith("telemetry-") or code == "host-error" for code in missing),
                task_ok=not missing,
            )
            if capability_report["delivery"] != "result":
                missing.extend(f"capability:{code}" for code in capability_report["problems"])
    passed = completed.returncode == 0 and not missing
    reason = external_reason_code(
        completed.returncode,
        _isolated_host_error_output(completed.stdout, completed.stderr),
        structured_error=True,
    )
    status = _status_from_external_reason(completed.returncode, missing, reason)
    retained_response = _redact_repo_path(_redact_repo_path(response, execution_root), root)
    retained_telemetry = [
        _sanitize_telemetry(_sanitize_telemetry(event, execution_root), root)
        for event in telemetry_events
    ]
    result: dict[str, Any] = {
        "host": host,
        "case_id": case["id"],
        "case_sha256": behavior_case_digest(case),
        "model": model,
        "executable_attestation": executable_attestation,
        "fresh_session": True,
        "attempted": True,
        "trial_kinds": list(case.get("trial_kinds", [])),
        "fixture_state": case.get("fixture_state", "available"),
        "returncode": completed.returncode,
        "passed": passed,
        "status": status,
        "missing": missing,
        "response_sha256": _sha256_bytes(retained_response.encode("utf-8")),
        "workspace_unchanged": before == after,
        "git_state_unchanged": before_git == after_git,
        "fixture_unchanged": fixture_before == fixture_after,
        "fixture_assertions": fixture_assertions,
        "response": retained_response,
        "telemetry_events": retained_telemetry,
        "telemetry_sha256": _sha256_bytes(
            json.dumps(retained_telemetry, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ),
        "delivery_review": "reviewable" if delivery_reviewable else "unavailable",
        "observed": {
            "expected_skills": expected_skills,
            "project_skills": observed_skills,
            "obligations": obligation_results,
            "skill_read_paths": [
                _redact_repo_path(_redact_repo_path(path, execution_root), root)
                for path in read_paths
                if "/skills/" in path.lower()
            ],
            "skills_read": read_skills,
            "expected_cursor_rules": expected_cursor_rules,
            "rule_read_paths": rule_read_paths,
        },
    }
    if capability_report is not None:
        result["capabilities"] = capability_report
        if decision_scopes is not None:
            # Explain a rejected sequence without retaining text or changing
            # any part of its status, capabilities or delivery decision.
            result["message_comparisons"] = [
                compare_message(decision_scopes, text) for text in messages.texts
            ]
    if not passed:
        result["diagnostic_excerpt"] = _sanitize_diagnostic_output(output, execution_root, root)
    if reason:
        result["external_reason_code"] = reason
        result["diagnostic_excerpt"] = _sanitize_diagnostic_output(
            output, execution_root, root, external_reason=reason
        )
    if fixture_tmp:
        fixture_tmp.cleanup()
    return result


def _skipped_behavior_probe(
    host: str,
    case: dict[str, Any],
    model: str,
    *,
    reason: str = "host-discovery-pending-external",
    status: str = "pending-external",
) -> dict[str, Any]:
    """Represent a deliberate no-call after a full-run terminal failure."""
    diagnostic = f"Behavior call skipped because {reason.replace('-', ' ')}."
    expected_skills = list(case.get("expected_skills", []))
    expected_rules = list(case.get("expected_cursor_rules", []))
    return {
        "host": host,
        "case_id": case["id"],
        "case_sha256": behavior_case_digest(case),
        "model": model,
        "fresh_session": False,
        "attempted": False,
        "trial_kinds": list(case.get("trial_kinds", [])),
        "fixture_state": case.get("fixture_state", "available"),
        "returncode": 75,
        "passed": False,
        "status": status,
        "missing": [f"skipped:{reason}"],
        "response_sha256": _sha256_bytes(b""),
        "workspace_unchanged": None,
        "git_state_unchanged": None,
        "fixture_unchanged": None,
        "fixture_assertions": {
            "missing_paths": list(case.get("fixture_missing_paths", [])),
            "paths_unavailable": False,
            "missing_executables": list(case.get("fixture_missing_executables", [])),
            "executables_unavailable": False,
        },
        "response": "",
        "telemetry_events": [],
        "telemetry_sha256": _sha256_bytes(b"[]"),
        "delivery_review": "unavailable",
        "observed": {
            "expected_skills": expected_skills,
            "project_skills": [],
            "obligations": {},
            "skill_read_paths": [],
            "skills_read": [],
            "expected_cursor_rules": expected_rules,
            "rule_read_paths": [],
        },
        "diagnostic_excerpt": diagnostic,
    }


def _observation(capabilities: object) -> dict[str, Any] | None:
    if not isinstance(capabilities, dict):
        return None
    fields = (
        "ready", "required", "passed", "problems", "message_count", "completed_reads",
        "late_reads", "contract_reads", "completed_skill_reads", "late_skill_reads",
        "boundary_errors", "delivery",
    )
    return {key: capabilities[key] for key in fields if key in capabilities}


def _run_behavior_host(
    root: Path,
    host: str,
    cases: list[dict[str, Any]],
    model: str,
    baseline_workspace: str,
    baseline_git: str,
    stop_event: Event | None = None,
    stop_context: dict[str, str] | None = None,
    stop_lock: Lock | None = None,
    version: str | None = None,
    discoveries: tuple[dict[str, Any], ...] = (),
    parity: LaunchParity | None = None,
) -> list[dict[str, Any]]:
    """Run one Host serially and stop the matrix after the first non-pass."""
    rows: list[dict[str, Any]] = []
    for index, case in enumerate(cases):
        if stop_event is not None and stop_event.is_set():
            rows.extend(_skip_behavior_batch(
                host, cases[index:], model,
                reason=(stop_context or {}).get("reason", "peer-host-failure"),
                status=(stop_context or {}).get("status", "fail"),
            ))
            break
        row = run_behavior_probe(
            root, host, case, model, baseline_workspace, baseline_git,
            version=version, discoveries=discoveries,
            **({"parity": parity} if parity is not None else {}),
        )
        # The diagnostic summary is never a source of formal evidence.
        capabilities = row.pop("capabilities", None)
        if case["id"] == PREFLIGHT_BEHAVIOR_CASE_ID and isinstance(capabilities, dict):
            observation = {
                "host": host, "case_id": case["id"],
                "capabilities": _observation(capabilities),
            }
            sys.stderr.write("capture-observation " + json.dumps(observation, sort_keys=True) + "\n")
            sys.stderr.flush()
        rows.append(row)
        print(
            f"behavior {host}/{case['id']}: "
            f"{row.get('status', 'PASS' if row['passed'] else 'FAIL').upper()}",
            flush=True,
        )
        if row.get("status") != "pass" or row.get("passed") is not True:
            row_status = "pending-external" if row.get("status") == "pending-external" else "fail"
            if stop_event is not None:
                if stop_context is not None:
                    lock = stop_lock or CURSOR_PROCESS_LOCK
                    with lock:
                        if not stop_event.is_set():
                            stop_context["status"] = row_status
                            stop_context["reason"] = f"peer-host-{row_status}"
                            stop_event.set()
                else:
                    stop_event.set()
            rows.extend(_skip_behavior_batch(
                host, cases[index + 1 :], model, reason=f"host-behavior-{row_status}", status=row_status,
            ))
            break
    return rows


def _skip_behavior_batch(
    host: str, cases: list[dict[str, Any]], model: str, *, reason: str, status: str,
) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        rows.append(_skipped_behavior_probe(host, case, model, reason=reason, status=status))
        print(f"behavior {host}/{case['id']}: {status.upper()} ({reason}; not attempted)", flush=True)
    return rows


def _compact_preflight_row(row: dict[str, Any]) -> dict[str, Any]:
    compact = {
        key: row.get(key)
        for key in (
            "host",
            "location",
            "case_id",
            "case_sha256",
            "model",
            "fresh_session",
            "attempted",
            "returncode",
            "status",
            "passed",
            "missing",
            "workspace_unchanged",
            "git_state_unchanged",
            "fixture_unchanged",
            "external_reason_code",
            "executable_attestation",
            "capabilities",
        )
        if key in row
    }
    if row.get("diagnostic_excerpt"):
        compact["diagnostic_excerpt"] = row["diagnostic_excerpt"]
    return compact


def _preflight_host(
    root: Path, host: str, model: str, scopes: dict,
    baseline_workspace: str, baseline_git: str, version: str,
) -> dict[str, Any]:
    if version == "unavailable":
        print(f"preflight {host}/version: UNAVAILABLE", file=sys.stderr, flush=True)
        return {
            "host": host,
            "model": model,
            "version": version,
            "discovery": {
                "host": host,
                "location": "root",
                "model": model,
                "fresh_session": False,
                "attempted": False,
                "returncode": 75,
                "status": "pending-external",
                "passed": False,
                "missing": ["host-version-unavailable"],
                "workspace_unchanged": None,
                "git_state_unchanged": None,
            },
            "behavior": None,
        }
    print(f"preflight {host}/discovery: START", file=sys.stderr, flush=True)
    discovery = run_probe(root, host, "root", model, baseline_workspace, baseline_git)
    print(
        f"preflight {host}/discovery: {discovery.get('status', 'fail').upper()}",
        file=sys.stderr,
        flush=True,
    )
    decision = None
    if discovery.get("status") == "pass" and discovery.get("passed") is True:
        case = challenge(scopes)
        print(f"preflight {host}/decisions: START", file=sys.stderr, flush=True)
        row = run_behavior_probe(
            root, host, case, model, baseline_workspace, baseline_git,
            version=version, discoveries=(discovery,), decision_scopes=scopes,
        )
        decision = evaluate(scopes, row)
        if (_executable_attestation_problems(host, discovery) or _executable_attestation_problems(host, row)
                or row.get("case_sha256") != behavior_case_digest(case)
                or row.get("host") != host or row.get("model") != model):
            decision.update(ok=False, status="identity-mismatch")
        decision.update(capabilities=_observation(row.get("capabilities")),
                        message_comparisons=row.get("message_comparisons", []),
                        response_sha256=row.get("response_sha256"))
        print(f"preflight {host}/decisions: {decision['status']}", file=sys.stderr, flush=True)
    return {
        "host": host, "model": model, "version": version,
        "discovery": _compact_preflight_row(discovery), "decision": decision, "behavior": None,
    }


def _approved_models(root: Path, requested: dict[str, str] | None) -> dict[str, str]:
    """Bind the formal matrix to receiver settings covered by runner_digest."""
    policy = load_policy(root / "config/host-capabilities.json")
    approved = dict(policy.recording_models)
    if set(approved) != set(RECORDING_HOSTS) or approved.get("cursor") != "auto":
        raise ValueError("Require both recording models and Cursor Auto")
    if requested is not None and (type(requested) is not dict or any(
        name not in approved or type(value) is not str or approved[name] != value
        for name, value in requested.items()
    )):
        raise ValueError("Unapproved recording model")
    return {name: approved[name] for name in RECORDING_HOSTS}


def preflight(root: Path, *, host_models: dict[str, str] | None = None,
              parity: LaunchParity | None = None) -> dict[str, Any]:
    """Check both Hosts cheaply without creating or updating release evidence."""
    root = root.resolve()
    source_problems = inventory_problems(root)
    if source_problems:
        raise ValueError("unsafe or unassessed agent inventory: " + ", ".join(source_problems))
    hosts = ("codex", "cursor")
    models = _approved_models(root, host_models)
    cases = {case["id"]: case for case in load_behavior_cases(root)}
    case = cases.get(PREFLIGHT_BEHAVIOR_CASE_ID)
    if case is None:
        raise ValueError(f"missing preflight behavior case: {PREFLIGHT_BEHAVIOR_CASE_ID}")
    baseline_workspace = _workspace_digest(root)
    baseline_git = _git_state_digest(root)
    versions_before = _host_versions(hosts)
    _assert_record_baseline(root, baseline_workspace, baseline_git, "preflight-before-host-calls")
    seed = secrets.randbits(53)
    scopes = generate(root / "config/decision-trials.json", seed=seed)
    host_results: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=len(hosts)) as executor:
        pending = {
            executor.submit(_preflight_host, root, host, models[host], scopes,
                            baseline_workspace, baseline_git, versions_before[host]): host
            for host in hosts
        }
        for future in as_completed(pending):
            host_results[pending[future]] = future.result()
        # A blind trial is an additional veto. It cannot stand in for the
        # original positive or for any discovery or formal behavior case.
        if all((row.get("decision") or {}).get("ok") is True for row in host_results.values()):
            pending = {
                executor.submit(
                    run_behavior_probe, root, host, case, models[host], baseline_workspace, baseline_git,
                    version=versions_before[host], discoveries=(host_results[host]["discovery"],),
                    **({"parity": parity} if parity is not None else {}),
                ): host for host in hosts
            }
            for future in as_completed(pending):
                host = pending[future]
                host_results[host]["behavior"] = _compact_preflight_row(future.result())
    _assert_record_baseline(root, baseline_workspace, baseline_git, "preflight-after-host-calls")
    versions_after = _host_versions(hosts)
    _assert_record_baseline(root, baseline_workspace, baseline_git, "preflight-after-version-check")
    problems = _version_snapshot_problems(versions_before, versions_after, hosts)
    for host in hosts:
        result = host_results[host]
        discovery = result["discovery"]
        behavior = result["behavior"]
        if discovery.get("status") != "pass" or discovery.get("passed") is not True:
            problems.append(f"preflight-discovery:{host}:{discovery.get('status', 'fail')}")
        if (result.get("decision") or {}).get("ok") is not True:
            problems.append(f"preflight-decision:{host}")
        if behavior is None:
            problems.append(f"preflight-behavior-not-attempted:{host}")
        elif behavior.get("status") != "pass" or behavior.get("passed") is not True:
            problems.append(f"preflight-behavior:{host}:{behavior.get('status', 'fail')}")
    return {
        "schema_version": 1,
        "checked_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "ok": not problems,
        "writes_receipt": False,
        "trial_seed": seed,
        "behavior_case_id": PREFLIGHT_BEHAVIOR_CASE_ID,
        "host_execution_profiles": {
            "codex": {"reasoning_effort": CODEX_REASONING_EFFORT, "ignore_user_config": True, "json_telemetry": True},
            "cursor": {"reasoning_effort": "encoded-by-model-id", "ask_mode": True},
        },
        "host_versions_before": versions_before,
        "host_versions_after": versions_after,
        "workspace_and_git_unchanged": True,
        "hosts": [host_results[host] for host in hosts],
        "problems": sorted(set(problems)),
    }


def record(
    root: Path, *, host_models: dict[str, str] | None = None, recorder_identity: str = "",
    hosts: tuple[str, ...] = ("codex", "cursor"), locations: tuple[str, ...] = ("root", "subdir"),
    case_ids: tuple[str, ...] | None = None, existing: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Run the two independent phases once. A diagnostic can veto but never certify a release."""
    if len(recorder_identity.strip()) < 3:
        raise ValueError("a stable --recorder-identity is required for a formal receipt")
    if (hosts != RECORDING_HOSTS or locations != ("root", "subdir")
            or case_ids is not None or existing is not None):
        raise ValueError("partial receipt splicing is disabled; use a fresh complete matrix")
    root = root.resolve()
    models = _approved_models(root, host_models)
    baseline = (_workspace_digest(root), _git_state_digest(root))
    parity = LaunchParity(RECORDING_HOSTS, PREFLIGHT_BEHAVIOR_CASE_ID)
    diagnostic = preflight(root, host_models=models, parity=parity)
    for row in diagnostic["hosts"]:
        behavior = row.get("behavior") or {}
        print("preflight-observation " + json.dumps({
            "host": row["host"], "discovery": row["discovery"]["status"],
            "decision": row.get("decision"), "trial_seed": diagnostic.get("trial_seed"),
            "behavior": behavior.get("status"), "capabilities": _observation(behavior.get("capabilities")),
            "external_reason_code": behavior.get("external_reason_code"),
        }, sort_keys=True), file=sys.stderr, flush=True)
    if diagnostic["ok"] is not True:
        return None
    _assert_record_baseline(root, *baseline, "between-preflight-and-record")
    parity.begin_record()
    try:
        data = _record_matrix(root, host_models=models, recorder_identity=recorder_identity, parity=parity)
        _assert_record_baseline(root, *baseline, "coordinated-capture-end")
        if all(row["passed"] is True for row in (*data["probes"], *data["behavior_probes"])):
            parity.assert_complete()
        return data
    finally:
        print("launch-comparison " + json.dumps(parity.summary(), sort_keys=True), file=sys.stderr, flush=True)


def _run_discovery_host(
    root: Path,
    host: str,
    locations: tuple[str, ...],
    model: str,
    baseline_workspace: str,
    baseline_git: str,
) -> list[dict[str, Any]]:
    """Keep each Host serial while allowing the two Hosts to overlap."""
    rows: list[dict[str, Any]] = []
    for location in locations:
        row = run_probe(root, host, location, model, baseline_workspace, baseline_git)
        rows.append(row)
        print(
            f"discovery {host}/{location}: "
            f"{row.get('status', 'pass' if row['passed'] else 'fail').upper()}",
            flush=True,
        )
    return rows


def _record_matrix(
    root: Path, *, parity: LaunchParity, recorder_identity: str,
    host_models: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Internal second phase. Only record() owns the preflight and accepts the matrix."""
    if parity is None:
        raise ValueError("Formal capture requires paired launches")
    hosts = RECORDING_HOSTS
    locations = ("root", "subdir")
    models = _approved_models(root, host_models)
    source_problems = inventory_problems(root)
    if source_problems:
        raise ValueError("unsafe or unassessed agent inventory: " + ", ".join(source_problems))
    cases = load_behavior_cases(root)
    all_cases = {(host, location) for host in hosts for location in locations}
    all_behavior = {(host, case["id"]) for host in hosts for case in cases}
    if sum(case["id"] == PREFLIGHT_BEHAVIOR_CASE_ID for case in cases) != 1:
        raise ValueError("Require a single representative behavior case")
    versions_before = _host_versions(hosts)
    version_problems = [
        problem
        for problem in _version_snapshot_problems(versions_before, versions_before, hosts)
        if "unavailable" in problem
    ]
    if version_problems:
        raise RuntimeError(
            "formal record requires available Host versions before any Host call: "
            + ", ".join(version_problems)
        )
    baseline_workspace = _workspace_digest(root)
    baseline_git = _git_state_digest(root)
    _assert_record_baseline(root, baseline_workspace, baseline_git, "before-discovery")
    probe_map: dict[tuple[str, str], dict[str, Any]] = {}
    behavior_map: dict[tuple[str, str], dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=len(hosts)) as executor:
        pending = {
            executor.submit(
                _run_discovery_host,
                root,
                host,
                locations,
                models[host],
                baseline_workspace,
                baseline_git,
            ): host
            for host in hosts
        }
        for future in as_completed(pending):
            host = pending[future]
            for row in future.result():
                key = (host, row["location"])
                probe_map[key] = row
                _assert_record_baseline(root, baseline_workspace, baseline_git, f"discovery-finish:{key[0]}:{key[1]}")
    _assert_record_baseline(root, baseline_workspace, baseline_git, "between-discovery-and-behavior")
    failed_discovery_hosts = {
        host: [
            str(probe_map[(host, location)].get("status", "fail"))
            for location in locations
            if probe_map[(host, location)].get("status") != "pass"
            or probe_map[(host, location)].get("passed") is not True
        ]
        for host in hosts
    }
    failed_discovery_hosts = {host: statuses for host, statuses in failed_discovery_hosts.items() if statuses}
    runnable_hosts: list[str] = []
    for host in hosts:
        if failed_discovery_hosts:
            own_statuses = failed_discovery_hosts.get(host, [])
            all_statuses = [status for statuses in failed_discovery_hosts.values() for status in statuses]
            skip_status = "fail" if "fail" in (own_statuses or all_statuses) else "pending-external"
            reason = f"{'host' if own_statuses else 'peer-host'}-discovery-{skip_status}"
            for case in cases:
                behavior_map[(host, case["id"])] = _skipped_behavior_probe(
                    host,
                    case,
                    models[host],
                    reason=reason,
                    status=skip_status,
                )
                print(
                    f"behavior {host}/{case['id']}: {skip_status.upper()} ({reason}; not attempted)",
                    flush=True,
                )
        else:
            runnable_hosts.append(host)
    behavior_stop = Event()
    behavior_stop_context: dict[str, str] = {}
    behavior_stop_lock = Lock()
    representative = [case for case in cases if case["id"] == PREFLIGHT_BEHAVIOR_CASE_ID]
    remaining = [case for case in cases if case["id"] != PREFLIGHT_BEHAVIOR_CASE_ID]
    # Join the fresh representative trials before either lane can advance.
    # No preflight receipt or answer is reused by the formal run.
    with ThreadPoolExecutor(max_workers=max(1, len(runnable_hosts))) as executor:
        for batch in (representative, remaining):
            if behavior_stop.is_set():
                for host in runnable_hosts:
                    first = behavior_map[(host, PREFLIGHT_BEHAVIOR_CASE_ID)]
                    status, reason = behavior_stop_context["status"], behavior_stop_context["reason"]
                    if first.get("attempted") is True and first.get("passed") is not True:
                        status = "pending-external" if first.get("status") == "pending-external" else "fail"
                        reason = f"host-behavior-{status}"
                    for row in _skip_behavior_batch(host, batch, models[host], reason=reason, status=status):
                        behavior_map[(host, row["case_id"])] = row
                break
            pending = {
                executor.submit(
                    _run_behavior_host,
                    root,
                    host,
                    batch,
                    models[host],
                    baseline_workspace,
                    baseline_git,
                    behavior_stop,
                    behavior_stop_context,
                    behavior_stop_lock,
                    versions_before[host],
                    tuple(probe_map[(host, location)] for location in locations),
                    parity,
                ): host
                for host in runnable_hosts
            }
            for future in as_completed(pending):
                host = pending[future]
                for row in future.result():
                    key = (host, row["case_id"])
                    behavior_map[key] = row
                    _assert_record_baseline(root, baseline_workspace, baseline_git, f"behavior-finish:{key[0]}:{key[1]}")
    if set(probe_map) != all_cases:
        raise ValueError("receipt does not contain all four host/location cases")
    if set(behavior_map) != all_behavior:
        raise ValueError("receipt does not contain the complete behavior matrix")
    versions_after = _host_versions(hosts)
    version_problems = _version_snapshot_problems(versions_before, versions_after, hosts)
    if version_problems:
        raise RuntimeError(
            "Host version baseline changed or became unavailable during formal record; "
            "no formal receipt was written: " + ", ".join(version_problems)
        )
    recorded_models: dict[str, str] = {}
    for host in hosts:
        recorded_models[host] = models[host]
    _assert_record_baseline(root, baseline_workspace, baseline_git, "after-version-check")
    recorded_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    record_run_id = str(uuid.uuid4())
    runtime_platform = _runtime_platform()
    for item in [*probe_map.values(), *behavior_map.values()]:
        item["recorded_at"] = recorded_at
        item["record_run_id"] = record_run_id
        item["host_version"] = versions_after[item["host"]]
        item["runtime_platform"] = runtime_platform
    inventory = safety_inventory(root)
    _assert_record_baseline(root, baseline_workspace, baseline_git, "before-receipt-build")
    receipt = {
        "schema_version": RECEIPT_SCHEMA_VERSION,
        "recorded_at": recorded_at,
        "record_run_id": record_run_id,
        "recorder_identity": recorder_identity.strip(),
        "contract_sha256": contract_digest(root),
        "rules_sha256": rules_digest(root),
        "canonical_skills_sha256": skills_digest(root, ".agents"),
        "cursor_skills_sha256": skills_digest(root, ".cursor"),
        "behavior_cases_sha256": behavior_cases_digest(root),
        "runner_sha256": runner_digest(root),
        **probe_support_digests(root),
        "host_spec_snapshot_sha256": host_spec_snapshot_digest(root),
        "release_manifest_sha256": release_manifest_digest(root),
        "pyproject_sha256": pyproject_digest(root),
        **authority_digests(root),
        "runtime_platform": runtime_platform,
        "release_version": release_version(root),
        "codex_config_sha256": _sha256_bytes((root / ".codex/config.toml").read_bytes()),
        "safety_inventory": inventory,
        "safety_inventory_sha256": _sha256_bytes(
            json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ),
        "host_versions_before": versions_before,
        "host_versions_after": versions_after,
        "host_versions": versions_after,
        "host_models": recorded_models,
        "host_execution_profiles": {
            "codex": {
                "reasoning_effort": CODEX_REASONING_EFFORT,
                "ignore_user_config": True,
                "ignore_execpolicy_rules": True,
                "json_telemetry": True,
                "shell_tools_disabled": True,
                "behavior_skill_body_capability": "invocation-only-read_skill",
            },
            "cursor": {
                "reasoning_effort": "encoded-by-model-id",
                "ask_mode": True,
                "system_ca_child_process_only": True,
                "non_project_hooks": "host-managed-not-asserted",
            },
        },
        "safety": {
            "codex_ephemeral": True,
            "read_only_modes": True,
            "cursor_windows_ask_mode": True,
            "cursor_workspace_is_repo_root_for_subdir_probe": True,
            "project_hooks_absent": not any(
                inventory[key]
                for key in ("cursor_hooks_json", "codex_hooks_json", "cursor_hooks_directory", "codex_hooks_directory")
            ),
            "codex_hooks_disabled_for_probe": True,
            "cursor_non_project_hooks_not_asserted": True,
            "cursor_workspace_trust_required": True,
            "workspace_and_git_state_guard": True
        },
        "probes": [probe_map[key] for key in sorted(probe_map)],
        "behavior_probes": [behavior_map[key] for key in sorted(behavior_map)],
    }
    _assert_record_baseline(root, baseline_workspace, baseline_git, "after-receipt-build")
    return receipt


def _normalized_semantic_rationale(rationale: str, case_ids: Iterable[str]) -> str:
    """Detect copied row judgments with only Host/case labels substituted."""
    normalized = rationale.casefold()
    for label in sorted({"codex", "cursor", *case_ids}, key=len, reverse=True):
        pattern = r"[\s_-]+".join(re.escape(part) for part in re.split(r"[_-]+", label))
        normalized = re.sub(pattern, " ", normalized)
    return re.sub(r"\W+", " ", normalized).strip()


def _semantic_review_problems(root: Path, receipt_path: Path, receipt: dict[str, Any]) -> list[str]:
    review_path = root / SEMANTIC_REVIEW_PATH
    if not review_path.is_file():
        return ["missing-independent-semantic-review"]
    try:
        review = json.loads(review_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return ["invalid-independent-semantic-review"]
    if not isinstance(review, dict):
        return ["invalid-independent-semantic-review-shape"]
    problems: list[str] = []
    if review.get("schema_version") != 2:
        problems.append("semantic-review-schema")
    if review.get("review_scope") != "passing-attempted-rows":
        problems.append("semantic-review-scope")
    if review.get("receipt_schema_version") != receipt.get("schema_version"):
        problems.append("semantic-review-receipt-schema")
    if review.get("receipt_file_sha256") != _sha256_bytes(receipt_path.read_bytes()):
        problems.append("semantic-review-receipt-hash")
    for key in SEMANTIC_REVIEW_BINDINGS:
        if review.get(key) != receipt.get(key):
            problems.append(f"semantic-review-binding:{key}")
    reviewer_identity_value = review.get("reviewer_identity")
    independence_basis_value = review.get("reviewer_independence_basis")
    reviewer_tool_value = review.get("reviewer_tool_or_model")
    reviewer_identity = reviewer_identity_value.strip() if isinstance(reviewer_identity_value, str) else ""
    independence_basis = independence_basis_value.strip() if isinstance(independence_basis_value, str) else ""
    reviewer_tool = reviewer_tool_value.strip() if isinstance(reviewer_tool_value, str) else ""
    if not reviewer_identity or len(independence_basis) < 40 or len(reviewer_tool) < 3:
        problems.append("semantic-review-provenance")
    if reviewer_identity.casefold() == str(receipt.get("recorder_identity", "")).strip().casefold():
        problems.append("semantic-review-not-independent")
    try:
        reviewed_at = datetime.fromisoformat(str(review.get("reviewed_at", "")).replace("Z", "+00:00"))
        recorded_at = datetime.fromisoformat(str(receipt.get("recorded_at", "")).replace("Z", "+00:00"))
        if reviewed_at.tzinfo is None or recorded_at.tzinfo is None or reviewed_at <= recorded_at:
            problems.append("semantic-review-time")
    except ValueError:
        problems.append("semantic-review-time")
    if review.get("audit_unverified") != []:
        problems.append("semantic-review-unverified")
    rows = review.get("rows", [])
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("host"), str)
        or not isinstance(row.get("case_id"), str)
        or not isinstance(row.get("obligation_verdicts", {}), dict)
        for row in rows
    ):
        problems.append("semantic-review-rows-shape")
        rows = []
    row_map = {(row.get("host"), row.get("case_id")): row for row in rows}
    receipt_map = {
        (row.get("host"), row.get("case_id")): row
        for row in receipt.get("behavior_probes", [])
        if row.get("status") == "pass" and row.get("passed") is True and row.get("attempted") is True
    }
    if len(rows) != len(receipt_map) or len(row_map) != len(rows) or set(row_map) != set(receipt_map):
        problems.append("semantic-review-coverage")
    case_map = {case["id"]: case for case in load_behavior_cases(root)}
    rationales: list[str] = []
    for identity, behavior in receipt_map.items():
        row = row_map.get(identity)
        if not row:
            continue
        host, case_id = identity
        case = case_map.get(case_id)
        label = f"{host}:{case_id}"
        if case is None:
            problems.append(f"semantic-review-unknown-case:{label}")
            continue
        if (
            row.get("response_sha256") != behavior.get("response_sha256")
            or row.get("case_sha256") != behavior.get("case_sha256")
            or row.get("host_version") != behavior.get("host_version")
            or row.get("model") != behavior.get("model")
            or row.get("fresh_session") is not True
        ):
            problems.append(f"semantic-review-row-binding:{label}")
        if row.get("routing_verdict") != "pass" or row.get("delivery_verdict") != "pass":
            problems.append(f"semantic-review-row-verdict:{label}")
        if row.get("audit_unverified") != []:
            problems.append(f"semantic-review-row-unverified:{label}")
        if row.get("scenario_expected_unverified") != case.get("scenario_expected_unverified", []):
            problems.append(f"semantic-review-scenario-unverified:{label}")
        expected_obligations = {item["id"] for item in case.get("required_obligations", [])}
        verdicts = row.get("obligation_verdicts", {})
        if set(verdicts) != expected_obligations or any(value != "pass" for value in verdicts.values()):
            problems.append(f"semantic-review-obligations:{label}")
        expected_rule_verdict = "pass" if host == "cursor" and case.get("expected_cursor_rules") else "not-applicable"
        if row.get("rule_activation_verdict") != expected_rule_verdict:
            problems.append(f"semantic-review-rule:{label}")
        rationale = str(row.get("semantic_rationale", "")).strip()
        rationales.append(_normalized_semantic_rationale(rationale, case_map))
        if (
            host.casefold() not in rationale.casefold()
            or case_id.casefold() not in rationale.casefold()
            or not _has_substantive_rationale(rationale, minimum_length=40)
        ):
            problems.append(f"semantic-review-rationale:{label}")
    if len(rationales) != len(set(rationales)):
        problems.append("semantic-review-rationales-not-distinct")
    aggregate = review.get("aggregate", {})
    if aggregate != {"rows": len(receipt_map), "pass": len(receipt_map), "partial": 0, "fail": 0, "pending": 0}:
        problems.append("semantic-review-aggregate")
    path_markers = {
        str(root).lower(),
        str(root).replace("\\", "/").lower(),
        str(root).replace("\\", "\\\\").lower(),
    }
    if any(marker in json.dumps(review, ensure_ascii=False).lower() for marker in path_markers):
        problems.append("semantic-review-path-leak")
    return problems


def _same_json(actual: Any, expected: Any) -> bool:
    """Compare JSON claims without Python's True == 1 == 1.0 coercion."""
    try:
        return json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(
            expected, sort_keys=True, allow_nan=False
        )
    except (TypeError, ValueError, RecursionError):
        return False


def _valid_receipt_json_shape(data: Any) -> bool:
    """Reject malformed-but-parseable evidence before any identity or telemetry work."""
    if not isinstance(data, dict):
        return False
    for key in ("host_models", "host_versions", "host_versions_before", "host_versions_after"):
        if not isinstance(data.get(key), dict):
            return False
    for collection, identity_key in (("probes", "location"), ("behavior_probes", "case_id")):
        rows = data.get(collection)
        if not isinstance(rows, list):
            return False
        for row in rows:
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("host"), str)
                or not isinstance(row.get(identity_key), str)
                or not isinstance(row.get("observed"), dict)
                or type(row.get("returncode")) is not int
                or any(type(row.get(key)) is not bool for key in ("attempted", "fresh_session", "passed"))
            ):
                return False
            states = ("workspace_unchanged", "git_state_unchanged")
            if collection == "behavior_probes":
                states += ("fixture_unchanged",)
                fixture = row.get("fixture_assertions")
                if not isinstance(fixture, dict) or any(
                    type(fixture.get(key)) is not bool for key in ("paths_unavailable", "executables_unavailable")
                ):
                    return False
            state_type = bool if row["attempted"] else type(None)
            if any(key not in row or type(row[key]) is not state_type for key in states):
                return False
            events = row.get("telemetry_events")
            if not isinstance(events, list) or any(
                not isinstance(event, dict)
                or (event.get("kind") is not None and not isinstance(event.get("kind"), str))
                or (event.get("path") is not None and not isinstance(event.get("path"), str))
                for event in events
            ):
                return False
            if row.get("external_reason_code") is not None and not isinstance(row["external_reason_code"], str):
                return False
            for key in ("skill_read_paths", "rule_read_paths", "skills_read", "project_skills"):
                value = row["observed"].get(key, [])
                if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                    return False
    return True


def verify_receipt(root: Path, path: Path) -> dict[str, Any]:
    problems: list[str] = []
    if not path.is_file():
        return {"ok": False, "problems": ["missing-receipt"]}
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_invalid_constant)
    except (ValueError, OSError, RecursionError):
        return {"ok": False, "problems": ["invalid-receipt-json"]}
    if not _valid_receipt_json_shape(data):
        return {"ok": False, "problems": ["invalid-receipt-shape"], "receipt": data}
    try:
        approved = _approved_models(root, None)
    except (OSError, ValueError):
        return {"ok": False, "problems": ["invalid-recording-policy"]}
    if data["host_models"] != approved:
        return {"ok": False, "problems": ["unapproved-host-models"]}
    # Share current binary identities only within this verification. Recheck
    # both identities before returning so PATH/binary drift cannot pass.
    current_attestations = {
        host: _executable_attestation(host, shutil.which(_host_command_name(host)))
        for host in ("codex", "cursor")
    }
    if not _same_json(data.get("schema_version"), RECEIPT_SCHEMA_VERSION):
        problems.append("schema-version")
    for name, digest in probe_support_digests(root).items():
        if data.get(name) != digest:
            problems.append(f"stale-{name.removesuffix('_sha256').replace('_', '-')}")
    if data.get("contract_sha256") != contract_digest(root):
        problems.append("stale-contract")
    if data.get("rules_sha256") != rules_digest(root):
        problems.append("stale-rules")
    if data.get("canonical_skills_sha256") != skills_digest(root, ".agents"):
        problems.append("stale-canonical-skills")
    if data.get("cursor_skills_sha256") != skills_digest(root, ".cursor"):
        problems.append("stale-cursor-skills")
    if data.get("behavior_cases_sha256") != behavior_cases_digest(root):
        problems.append("stale-behavior-cases")
    if data.get("runner_sha256") != runner_digest(root):
        problems.append("stale-runner")
    if data.get("host_spec_snapshot_sha256") != host_spec_snapshot_digest(root):
        problems.append("stale-host-spec-snapshot")
    if data.get("release_manifest_sha256") != release_manifest_digest(root):
        problems.append("stale-release-manifest")
    if data.get("pyproject_sha256") != pyproject_digest(root):
        problems.append("stale-pyproject")
    for name, digest in authority_digests(root).items():
        if data.get(name) != digest:
            problems.append(f"stale-{name.removesuffix('_sha256').replace('_', '-')}")
    if data.get("release_version") != release_version(root):
        problems.append("stale-release-version")
    if data.get("codex_config_sha256") != _sha256_bytes((root / ".codex/config.toml").read_bytes()):
        problems.append("stale-codex-config")
    inventory = safety_inventory(root)
    if not _same_json(data.get("safety_inventory"), inventory) or data.get("safety_inventory_sha256") != _sha256_bytes(
        json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ):
        problems.append("stale-safety-inventory")
    side_effect_keys = (
        "cursor_hooks_json",
        "codex_hooks_json",
        "cursor_hooks_directory",
        "codex_hooks_directory",
        "agent_output",
        "governance_ledger",
        "forbidden_governance_state",
        "agent_inventory_problems",
    )
    if any(inventory[key] for key in side_effect_keys) or inventory["codex_hooks_feature"] is not False:
        problems.append("unsafe-project-state")
    expected_profiles = {
        "codex": {
            "reasoning_effort": CODEX_REASONING_EFFORT,
            "ignore_user_config": True,
            "ignore_execpolicy_rules": True,
            "json_telemetry": True,
            "shell_tools_disabled": True,
            "behavior_skill_body_capability": "invocation-only-read_skill",
        },
        "cursor": {
            "reasoning_effort": "encoded-by-model-id",
            "ask_mode": True,
            "system_ca_child_process_only": True,
            "non_project_hooks": "host-managed-not-asserted",
        },
    }
    if not _same_json(data.get("host_execution_profiles"), expected_profiles):
        problems.append("host-execution-profile")
    safety = data.get("safety", {})
    expected_safety = {
        "codex_ephemeral": True,
        "read_only_modes": True,
        "cursor_windows_ask_mode": True,
        "cursor_workspace_is_repo_root_for_subdir_probe": True,
        "project_hooks_absent": True,
        "codex_hooks_disabled_for_probe": True,
        "cursor_non_project_hooks_not_asserted": True,
        "cursor_workspace_trust_required": True,
        "workspace_and_git_state_guard": True,
    }
    if not _same_json(safety, expected_safety):
        problems.append("receipt-safety-claims")
    if not data.get("runtime_platform"):
        problems.append("missing-runtime-platform")
    if not data.get("record_run_id") or not data.get("recorded_at") or not data.get("recorder_identity"):
        problems.append("missing-record-identity")
    probes = data.get("probes", [])
    identities = {(item.get("host"), item.get("location")) for item in probes}
    expected = {(host, location) for host in ("codex", "cursor") for location in ("root", "subdir")}
    if not isinstance(probes, list) or len(probes) != len(expected) or len(identities) != len(probes) or identities != expected:
        problems.append("probe-coverage")
    if any(item.get("status") == "fail" for item in probes):
        problems.append("probe-failure")
    if any(
        not (
            (
                item.get("status") == "pass"
                and item.get("passed") is True
                and item.get("attempted") is True
                and item.get("returncode") == 0
                and item.get("missing") == []
            )
            or (
                item.get("status") == "pending-external"
                and item.get("passed") is False
                and item.get("missing")
            )
            or (
                item.get("status") == "fail"
                and item.get("passed") is False
                and item.get("missing")
            )
        )
        for item in probes
    ):
        problems.append("probe-result-inconsistent")
    if any(item.get("status") == "pending-external" for item in probes):
        problems.append("probe-pending-external")
    if any(
        not item.get("fresh_session") or not item.get("model") or not item.get("discovery_response")
        for item in probes
        if item.get("status") != "pending-external"
    ):
        problems.append("probe-provenance")
    path_markers = {str(root).lower(), str(root).replace("\\", "/").lower(), str(root).replace("\\", "\\\\").lower()}
    if any(
        any(marker in str(item.get("discovery_response", "")).lower() for marker in path_markers)
        for item in data.get("probes", [])
    ):
        problems.append("probe-path-leak")
    if any(
        (not item.get("workspace_unchanged") or not item.get("git_state_unchanged"))
        for item in data.get("probes", [])
        if item.get("attempted") is True
    ):
        problems.append("probe-state-mutation")
    for item in data.get("probes", []):
        identity = f"{item.get('host')}:{item.get('location')}"
        if (
            item.get("recorded_at") != data.get("recorded_at")
            or item.get("record_run_id") != data.get("record_run_id")
            or item.get("model") != data.get("host_models", {}).get(item.get("host"))
            or item.get("host_version") != data.get("host_versions", {}).get(item.get("host"))
            or item.get("runtime_platform") != data.get("runtime_platform")
        ):
            problems.append(f"probe-baseline-mismatch:{identity}")
        retained = item.get("discovery_response", "")
        if not isinstance(retained, str) or item.get("response_sha256") != _sha256_bytes(retained.encode("utf-8")):
            problems.append(f"probe-response-hash:{identity}")
            continue
        telemetry_events = item.get("telemetry_events")
        if not isinstance(telemetry_events, list):
            problems.append(f"probe-telemetry-shape:{identity}")
            telemetry_events = []
        telemetry_bytes = json.dumps(
            telemetry_events, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        if item.get("telemetry_sha256") != _sha256_bytes(telemetry_bytes):
            problems.append(f"probe-telemetry-hash:{identity}")
        if _telemetry_problems(str(item.get("host")), telemetry_events, discovery=True):
            problems.append(f"probe-tool-activity:{identity}")
        reason = item.get("external_reason_code")
        if item.get("status") == "pending-external" and reason not in {*EXTERNAL_UNAVAILABLE_REASONS, "executable"}:
            problems.append(f"probe-external-reason:{identity}")
        elif item.get("status") == "pending-external" and item.get("attempted") is True:
            if _external_reason_from_diagnostic(str(item.get("diagnostic_excerpt", ""))) != reason:
                problems.append(f"probe-external-evidence:{identity}")
        if item.get("status") != "pending-external" and reason is not None:
            problems.append(f"probe-external-reason:{identity}")
        if item.get("status") != "pass":
            if item.get("status") == "pending-external" and item.get("external_reason_code") != "executable":
                problems.extend(
                    f"probe-executable-attestation:{identity}:{problem}"
                    for problem in _executable_attestation_problems(
                        str(item.get("host")), item,
                        expected_attestation=current_attestations.get(str(item.get("host"))),
                    )
                    if problem != "executable-attestation-current-unavailable"
                )
            continue
        problems.extend(
            f"probe-executable-attestation:{identity}:{problem}"
            for problem in _executable_attestation_problems(
                str(item.get("host")), item,
                expected_attestation=current_attestations.get(str(item.get("host"))),
            )
        )
        try:
            payload = json.loads(retained)
        except json.JSONDecodeError:
            problems.append(f"probe-response-json:{identity}")
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("instructions"), str) or not isinstance(payload.get("skills"), str):
            problems.append(f"probe-response-shape:{identity}")
            continue
        reparsed = _observed(payload["instructions"], payload["skills"], root)
        if not _same_json(reparsed, item.get("observed")):
            problems.append(f"probe-observed-mismatch:{identity}")
        if discovery_problems(str(item.get("host")), reparsed["instruction_sources"],
                              reparsed["project_skill_entries"], root=root):
            problems.append(f"probe-semantic-failure:{identity}")

    try:
        cases = load_behavior_cases(root)
    except (OSError, ValueError, json.JSONDecodeError):
        problems.append("invalid-behavior-cases")
        return {"ok": False, "problems": sorted(set(problems)), "receipt": data}
    case_map = {case["id"]: case for case in cases}
    expected_behavior = {
        (host, case["id"])
        for host in ("codex", "cursor")
        for case in cases
    }
    behavior = data.get("behavior_probes", [])
    behavior_identities = {(item.get("host"), item.get("case_id")) for item in behavior}
    if (
        not isinstance(behavior, list)
        or len(behavior) != len(expected_behavior)
        or len(behavior_identities) != len(behavior)
        or behavior_identities != expected_behavior
    ):
        problems.append("behavior-coverage")
    if any(item.get("status") == "fail" for item in behavior):
        problems.append("behavior-failure")
    if any(
        not (
            (
                item.get("status") == "pass"
                and item.get("passed") is True
                and item.get("attempted") is True
                and item.get("returncode") == 0
                and item.get("missing") == []
            )
            or (
                item.get("status") == "pending-external"
                and item.get("passed") is False
                and item.get("missing")
            )
            or (
                item.get("status") == "fail"
                and item.get("passed") is False
                and item.get("missing")
            )
        )
        for item in behavior
    ):
        problems.append("behavior-result-inconsistent")
    if any(
        not item.get("workspace_unchanged")
        or not item.get("git_state_unchanged")
        or not item.get("fixture_unchanged")
        for item in behavior
        if item.get("attempted") is True
    ):
        problems.append("behavior-state-mutation")
    if any(item.get("status") == "pending-external" for item in behavior):
        problems.append("behavior-pending-external")
    if any(
        not item.get("fresh_session")
        or not item.get("model")
        or not item.get("response")
        or item.get("delivery_review") != "reviewable"
        for item in behavior
        if item.get("status") == "pass"
    ):
        problems.append("behavior-not-reviewable")
    if any(
        any(marker in str(item.get("response", "")).lower() for marker in path_markers)
        or any(
            any(marker in str(path).lower() for marker in path_markers)
            for path in item.get("observed", {}).get("skill_read_paths", [])
            + item.get("observed", {}).get("rule_read_paths", [])
        )
        for item in behavior
    ):
        problems.append("behavior-path-leak")
    for item in behavior:
        identity = f"{item.get('host')}:{item.get('case_id')}"
        if (
            item.get("recorded_at") != data.get("recorded_at")
            or item.get("record_run_id") != data.get("record_run_id")
            or item.get("model") != data.get("host_models", {}).get(item.get("host"))
            or item.get("host_version") != data.get("host_versions", {}).get(item.get("host"))
            or item.get("runtime_platform") != data.get("runtime_platform")
        ):
            problems.append(f"behavior-baseline-mismatch:{identity}")
        case = case_map.get(item.get("case_id"))
        if case is None:
            problems.append(f"behavior-unknown-case:{identity}")
            continue
        if item.get("case_sha256") != behavior_case_digest(case):
            problems.append(f"behavior-case-hash:{identity}")
        retained = item.get("response", "")
        if not isinstance(retained, str) or item.get("response_sha256") != _sha256_bytes(retained.encode("utf-8")):
            problems.append(f"behavior-response-hash:{identity}")
            continue
        telemetry_events = item.get("telemetry_events")
        if not isinstance(telemetry_events, list):
            problems.append(f"behavior-telemetry-shape:{identity}")
            telemetry_events = []
        telemetry_bytes = json.dumps(
            telemetry_events, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        if item.get("telemetry_sha256") != _sha256_bytes(telemetry_bytes):
            problems.append(f"behavior-telemetry-hash:{identity}")
        reason = item.get("external_reason_code")
        if item.get("status") == "pending-external" and item.get("attempted") is True:
            if reason not in EXTERNAL_UNAVAILABLE_REASONS:
                problems.append(f"behavior-external-reason:{identity}")
            if _external_reason_from_diagnostic(str(item.get("diagnostic_excerpt", ""))) != reason:
                problems.append(f"behavior-external-evidence:{identity}")
        elif reason is not None:
            problems.append(f"behavior-external-reason:{identity}")
        if item.get("attempted") is False:
            expected_skip = {
                "fresh_session": False,
                "returncode": 75,
                "response": "",
                "telemetry_events": [],
                "delivery_review": "unavailable",
            }
            missing = item.get("missing")
            valid_skip = (
                isinstance(missing, list)
                and len(missing) == 1
                and isinstance(missing[0], str)
                and missing[0].startswith("skipped:")
                and item.get("status") in {"fail", "pending-external"}
            )
            if any(item.get(key) != value for key, value in expected_skip.items()) or not valid_skip:
                problems.append(f"behavior-skipped-shape:{identity}")
            problems.append(f"behavior-not-attempted:{identity}")
            continue
        if item.get("status") != "pass":
            if item.get("status") == "pending-external" and item.get("external_reason_code") != "executable":
                problems.extend(
                    f"behavior-executable-attestation:{identity}:{problem}"
                    for problem in _executable_attestation_problems(
                        str(item.get("host")), item,
                        expected_attestation=current_attestations.get(str(item.get("host"))),
                    )
                    if problem != "executable-attestation-current-unavailable"
                )
            continue
        problems.extend(
            f"behavior-executable-attestation:{identity}:{problem}"
            for problem in _executable_attestation_problems(
                str(item.get("host")), item,
                expected_attestation=current_attestations.get(str(item.get("host"))),
            )
        )
        first_line = next((line.strip() for line in retained.splitlines() if line.strip()), "")
        if not first_line.strip("*_# ").lower().startswith("skills:"):
            problems.append(f"behavior-response-format:{identity}")
        if not _has_reviewable_delivery(retained) or item.get("delivery_review") != "reviewable":
            problems.append(f"behavior-delivery:{identity}")
        observed = item.get("observed", {})
        expected_fixture = {
            "missing_paths": list(case.get("fixture_missing_paths", [])),
            "paths_unavailable": True,
            "missing_executables": list(case.get("fixture_missing_executables", [])),
            "executables_unavailable": True,
        }
        if item.get("fixture_assertions") != expected_fixture:
            problems.append(f"behavior-fixture:{identity}")
        telemetry_issues = _telemetry_problems(
            str(item.get("host")),
            telemetry_events,
            discovery=False,
            expected_skills=list(case.get("expected_skills", [])),
            expected_rules=list(case.get("expected_cursor_rules", [])),
            root=root,
        )
        if telemetry_issues:
            problems.append(f"behavior-unsafe-tool-call:{identity}")
        telemetry_paths: list[str] = []
        _collect_relevant_paths(telemetry_events, telemetry_paths)
        telemetry_skill_paths = sorted(
            {
                str(event.get("path"))
                for event in telemetry_events
                if event.get("kind") == "read" and "/skills/" in str(event.get("path", "")).lower()
                and (item.get("host") != "cursor" or _completed_body_read(event))
            }
        )
        telemetry_rule_paths = sorted(
            {
                str(event.get("path"))
                for event in telemetry_events
                if event.get("kind") == "related-rule" and str(event.get("path", "")).lower().endswith(".mdc")
            }
        )
        if telemetry_skill_paths != sorted(set(observed.get("skill_read_paths", []))):
            problems.append(f"behavior-telemetry-skills:{identity}")
        if telemetry_rule_paths != sorted(set(observed.get("rule_read_paths", []))):
            problems.append(f"behavior-telemetry-rules:{identity}")
        declared_skills = selected_skills_from_response(retained)
        if declared_skills != observed.get("project_skills"):
            problems.append(f"behavior-observed-skills:{identity}")
        expected_skills = list(case.get("expected_skills", []))
        forbidden_skills = list(case.get("forbidden_skills", []))
        if skill_selection_problems(expected_skills, forbidden_skills, declared_skills):
            problems.append(f"behavior-selection:{identity}")
        read_skills: list[str] = []
        for read_path in observed.get("skill_read_paths", []):
            for name in SKILL_NAMES:
                expected_read_paths = {
                    f"<repo>/{source}" for source in _skill_source_paths(str(item.get("host")), name)
                }
                if str(read_path) in expected_read_paths and name not in read_skills:
                    read_skills.append(name)
        if read_skills != observed.get("skills_read"):
            problems.append(f"behavior-observed-reads:{identity}")
        if skill_read_problems(expected_skills, forbidden_skills, read_skills):
            problems.append(f"behavior-read-selection:{identity}")
        if any(name not in read_skills for name in expected_skills):
            problems.append(f"behavior-missing-expected-skill-read:{identity}")
        reparsed_obligations = _obligation_results(retained, case)
        if reparsed_obligations != observed.get("obligations"):
            problems.append(f"behavior-obligations:{identity}")
        if any(result != "structured-response-present" for result in reparsed_obligations.values()):
            problems.append(f"behavior-obligation-structure:{identity}")
        expected_rules = list(case.get("expected_cursor_rules", []))
        if observed.get("expected_cursor_rules") != expected_rules:
            problems.append(f"behavior-expected-rules:{identity}")
        if item.get("host") == "cursor":
            normalized_rule_paths = {
                str(rule_path).split("<repo>/", 1)[-1].lstrip("/")
                for rule_path in observed.get("rule_read_paths", [])
            }
            if any(rule not in normalized_rule_paths for rule in expected_rules):
                problems.append(f"behavior-rule-activation:{identity}")
    versions_before = data.get("host_versions_before", {})
    versions_after = data.get("host_versions_after", {})
    versions = data.get("host_versions", {})
    if not isinstance(versions_before, dict) or not isinstance(versions_after, dict) or not isinstance(versions, dict):
        problems.append("host-version-snapshot-shape")
        versions_before = versions_before if isinstance(versions_before, dict) else {}
        versions_after = versions_after if isinstance(versions_after, dict) else {}
        versions = versions if isinstance(versions, dict) else {}
    for host in ("codex", "cursor"):
        if not versions_before.get(host) or versions_before.get(host) == "unavailable":
            problems.append(f"missing-version-before:{host}")
        if not versions_after.get(host) or versions_after.get(host) == "unavailable":
            problems.append(f"missing-version-after:{host}")
        if versions_before.get(host) != versions_after.get(host):
            problems.append(f"host-version-drift:{host}")
        if versions.get(host) != versions_after.get(host):
            problems.append(f"host-version-baseline-mismatch:{host}")
        if not versions.get(host) or versions.get(host) == "unavailable":
            problems.append(f"missing-version:{host}")
        elif versions[host] != _version(_host_command_name(host)):
            problems.append(f"host-version-changed:{host}")
        if not data.get("host_models", {}).get(host):
            problems.append(f"missing-model:{host}")
    serialized_receipt = json.dumps(data, ensure_ascii=False)
    if any(marker in serialized_receipt.lower() for marker in path_markers):
        problems.append("receipt-path-leak")
    forbidden_identifier_keys = (
        '"session_id"',
        '"call_id"',
        '"model_call_id"',
        '"request_id"',
        '"toolCallId"',
        '"apiKeySource"',
    )
    diagnostic_identifier_pattern = re.compile(
        r"(?i)(?:session[ _-]?id|call[ _-]?id|model[ _-]?call[ _-]?id|"
        r"request[ _-]?id|tool[ _-]?call[ _-]?id|api[ _-]?key[ _-]?source)\s*:"
    )
    diagnostic_values = [
        str(item.get("diagnostic_excerpt", ""))
        for item in [*data.get("probes", []), *behavior]
    ]
    if any(key in serialized_receipt for key in forbidden_identifier_keys) or any(
        diagnostic_identifier_pattern.search(value) for value in diagnostic_values
    ):
        problems.append("receipt-host-identifier-leak")
    if any(
        item.get("status") == "pass" and item.get("passed") is True and item.get("attempted") is True
        for item in behavior
    ):
        problems.extend(_semantic_review_problems(root, path, data))
    for host, expected_attestation in current_attestations.items():
        if _executable_attestation(host, shutil.which(_host_command_name(host))) != expected_attestation:
            problems.append(f"host-executable-changed-during-verification:{host}")
    return {"ok": not problems, "problems": sorted(set(problems)), "receipt": data}


def build_semantic_review_scaffold(root: Path, receipt_path: Path) -> dict[str, Any]:
    """Build a mechanically bound, deliberately non-passing review worksheet."""
    receipt_path = receipt_path.resolve()
    verification = verify_receipt(root, receipt_path)
    non_review_problems = [
        problem
        for problem in verification["problems"]
        if problem != "missing-independent-semantic-review" and not problem.startswith("semantic-review-")
    ]
    if non_review_problems:
        raise ValueError("receipt is not structurally reviewable: " + ", ".join(non_review_problems))
    receipt = verification["receipt"]
    behavior = receipt.get("behavior_probes", [])
    if not behavior or any(
        row.get("status") != "pass"
        or row.get("passed") is not True
        or row.get("attempted") is not True
        or row.get("fresh_session") is not True
        for row in behavior
    ):
        raise ValueError("independent review scaffold requires a complete passing behavior matrix")
    cases = {case["id"]: case for case in load_behavior_cases(root)}
    rows = []
    for behavior_row in behavior:
        case = cases[behavior_row["case_id"]]
        rows.append(
            {
                "host": behavior_row["host"],
                "case_id": behavior_row["case_id"],
                "response_sha256": behavior_row["response_sha256"],
                "case_sha256": behavior_row["case_sha256"],
                "host_version": behavior_row["host_version"],
                "model": behavior_row["model"],
                "fresh_session": True,
                "routing_verdict": "pending",
                "obligation_verdicts": {
                    obligation["id"]: "pending" for obligation in case.get("required_obligations", [])
                },
                "delivery_verdict": "pending",
                "rule_activation_verdict": "pending",
                "semantic_rationale": "",
                "scenario_expected_unverified": list(case.get("scenario_expected_unverified", [])),
                "audit_unverified": ["independent semantic review required"],
            }
        )
    return {
        "schema_version": 2,
        "review_scope": "passing-attempted-rows",
        "receipt_schema_version": receipt.get("schema_version"),
        "receipt_file_sha256": _sha256_bytes(receipt_path.read_bytes()),
        **{key: receipt.get(key) for key in SEMANTIC_REVIEW_BINDINGS},
        "reviewed_at": "",
        "reviewer_identity": "",
        "reviewer_independence_basis": "",
        "reviewer_tool_or_model": "",
        "audit_unverified": ["independent semantic review required"],
        "rows": rows,
        "aggregate": {"rows": len(rows), "pass": 0, "partial": 0, "fail": 0, "pending": len(rows)},
    }


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Replace release evidence atomically and preserve the old file on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _canonical_evidence_path(root: Path, raw: str | Path, relative: Path, option: str) -> Path:
    """Allow only the named release evidence file, never arbitrary writes."""
    root = root.resolve()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = root / candidate
    expected = root / relative
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError) as error:
        raise ValueError(f"{option} cannot be resolved: {error}") from error
    if candidate != expected or resolved != expected:
        raise ValueError(f"{option} must be exactly {relative.as_posix()} under --root")
    return expected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "record", "review-scaffold", "verify"))
    parser.add_argument("--root", default=".")
    parser.add_argument("--output", default="release/evidence/host-smoke.json")
    parser.add_argument("--host", choices=("codex", "cursor"))
    parser.add_argument("--location", choices=("root", "subdir"))
    parser.add_argument("--case", action="append", dest="case_ids")
    parser.add_argument("--codex-model")
    parser.add_argument("--cursor-model")
    parser.add_argument("--recorder-identity")
    parser.add_argument("--review-output")
    args = parser.parse_args(argv)
    try:
        configure_host_paths()
    except ValueError as error:
        parser.error(str(error))
    root = Path(args.root).resolve()
    try:
        output = _canonical_evidence_path(root, args.output, Path("release/evidence/host-smoke.json"), "--output")
    except ValueError as error:
        parser.error(str(error))
    if args.action in ("preflight", "record"):
        requested = {name: value for name, value in (
            ("codex", args.codex_model), ("cursor", args.cursor_model),
        ) if value is not None}
        try:
            models = _approved_models(root, requested)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    if args.action == "preflight":
        if args.host or args.location or args.case_ids or args.recorder_identity or args.review_output:
            parser.error("preflight always checks both Hosts at root and does not accept partial or recorder options")
        result = preflight(
            root,
            host_models=models,
        )
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    if args.action == "record":
        if args.review_output:
            parser.error("record does not accept --review-output")
        if not args.recorder_identity:
            parser.error("record requires --recorder-identity")
        partial = bool(args.host or args.location or args.case_ids)
        if partial:
            parser.error("partial receipt splicing is disabled; record must cover both Hosts and the full matrix")
        data = record(
            root,
            host_models=models,
            recorder_identity=args.recorder_identity,
        )
        if data is None:
            print("PREFLIGHT-FAIL. No formal probes run or receipt written.", file=sys.stderr)
            return 1
        _atomic_write_json(output, data)
        ok = all(item["passed"] for item in data["probes"]) and all(
            item["passed"] for item in data["behavior_probes"]
        )
        capture_status = "CAPTURE-PASS; RELEASE-PENDING-INDEPENDENT-REVIEW" if ok else "CAPTURE-FAIL"
        print(f"Host smoke matrix: {capture_status} -> {output}")
        for item in data["probes"]:
            status = item.get("status", "pass" if item["passed"] else "fail").upper()
            print(f"- {item['host']}/{item['location']}: {status} missing={item['missing']}")
        for item in data["behavior_probes"]:
            status = item.get("status", "pass" if item["passed"] else "fail").upper()
            attempted = "attempted" if item.get("attempted", True) else "not-attempted"
            print(f"- {item['host']}/behavior/{item['case_id']}: {status} ({attempted}) missing={item['missing']}")
        return 0 if ok else 1
    if args.action == "review-scaffold":
        if args.host or args.location or args.case_ids or args.recorder_identity:
            parser.error("review-scaffold accepts only --root, --output, and required --review-output")
        if not args.review_output:
            parser.error("review-scaffold requires an explicit --review-output path")
        review_output = Path(args.review_output)
        try:
            review_output = _canonical_evidence_path(
                root,
                review_output,
                SEMANTIC_REVIEW_PATH,
                "--review-output",
            )
        except ValueError as error:
            parser.error(str(error))
        scaffold = build_semantic_review_scaffold(root, output)
        _atomic_write_json(review_output, scaffold)
        print(f"Independent review scaffold: PENDING HUMAN/INDEPENDENT SEMANTIC REVIEW -> {review_output}")
        return 0
    if args.host or args.location or args.case_ids or args.recorder_identity or args.review_output:
        parser.error("verify accepts only --root and --output")
    result = verify_receipt(root, output)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
