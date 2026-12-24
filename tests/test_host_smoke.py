from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import threading
import time

import pytest

import tools.host_smoke as host_smoke
from tools.host_smoke import (
    _collect_relevant_paths,
    _git_state_digest,
    _host_command,
    _semantic_review_problems,
    _workspace_digest,
    _cursor_stream_result,
    behavior_status,
    discovery_problems,
    parse_instruction_sources,
    parse_skill_inventory,
    record,
    selected_skills_from_response,
    skill_read_problems,
    skill_selection_problems,
    verify_receipt,
)


ROOT = Path(__file__).resolve().parents[1]


class _FakeProcessHandle:
    closed = False

    def Close(self):
        self.closed = True


# Complete supported boot pair, independent of the operator's installed bundle.
CURSOR_WINDOWS_TEST_CMD = r'''@echo off
setlocal enabledelayedexpansion
set "CURSOR_INVOKED_AS=%~nx0"

REM Get the directory of this script
set "SCRIPT_DIR=%~dp0"
REM Remove trailing backslash
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%\cursor-agent.ps1" %*
'''
CURSOR_WINDOWS_TEST_PS1 = r'''if (-not $env:CURSOR_INVOKED_AS) {
    $env:CURSOR_INVOKED_AS = Split-Path -leaf $MyInvocation.MyCommand.Name
}
$scriptPath = Split-Path -parent $MyInvocation.MyCommand.Definition

function Parse-VersionString {
    param (
        [string]$versionString
    )

    # Split on '-' to remove the commit hash part
    $datePart = $versionString.Split('-')[0]

    # Split on '.' to get year, month, day
    $parts = $datePart.Split('.')

    # Ensure we have exactly 3 parts (year, month, day)
    if ($parts.Length -ne 3) {
        throw "Invalid version format. Expected format: YYYY.MM.DD-commit"
    }

    # Pad month and day to 2 digits if needed, then concatenate
    $year = $parts[0]
    $month = $parts[1].PadLeft(2, '0')
    $day = $parts[2].PadLeft(2, '0')

    # Return as integer for proper numeric comparison
    return [int]($year + $month + $day)
}

## Enable Node.js compile cache for faster CLI startup (requires Node.js >= 22.1.0)
## Cache is automatically invalidated when source files change
if (-not $env:NODE_COMPILE_CACHE) {
    $env:NODE_COMPILE_CACHE = "$env:LOCALAPPDATA\cursor-compile-cache"
}

## Are we somehow in the same dir as the script? Just run it. Look for node.exe
if (Test-Path "$scriptPath\node.exe") {
    & "$scriptPath\node.exe" "$scriptPath\index.js" $args
    exit $LASTEXITCODE
}

## Otherwise, we're in a version directory. Find the latest version.
$versionDir = Get-ChildItem -Path "$scriptPath\versions" -Directory |
    Where-Object {
        $name = $_.Name
        # Check if directory name matches version format. Supports both the
        # legacy YYYY.MM.DD-commit form and the newer
        # YYYY.MM.DD-HH-MM-SS-commit form that adds a build timestamp between
        # the date and the commit hash.
        $name -match '^\d{4}\.\d{1,2}\.\d{1,2}(-\d{2}-\d{2}-\d{2})?-[a-f0-9]+$'
    } |
    Sort-Object { Parse-VersionString $_.Name } -Descending |
    Select-Object -First 1

if (-not $versionDir) {
    Write-Error "No version directories found in $scriptPath"
    exit 1
}

$versionName = $versionDir.Name
$nodePath = "$scriptPath\versions\$versionName\node.exe"

## Run the version's index.js
& "$nodePath" "$scriptPath\versions\$versionName\index.js" $args
exit $LASTEXITCODE'''


def _write_windows_cursor_boot_pair(launcher):
    launcher.write_bytes(CURSOR_WINDOWS_TEST_CMD.encode("utf-8"))
    launcher.with_suffix(".ps1").write_bytes(CURSOR_WINDOWS_TEST_PS1.encode("utf-8"))


def _windows_cursor_bundle(tmp_path, monkeypatch, *, name="2026.08.11-e8db854"):
    build = tmp_path / name
    build.mkdir()
    launcher = build / "cursor-agent.cmd"
    _write_windows_cursor_boot_pair(launcher)
    (build / "node.exe").write_bytes(b"runtime")
    (build / "index.js").write_bytes(b"entrypoint")
    original_which = host_smoke.shutil.which
    monkeypatch.setattr(host_smoke.sys, "platform", "win32")
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command:
                        str(launcher) if command == "cursor-agent" else original_which(command))
    return launcher, build / "node.exe", build / "index.js"


def test_windows_cursor_bundle_command_preserves_literal_single_line_prompt(tmp_path, monkeypatch):
    launcher, runtime, entrypoint = _windows_cursor_bundle(tmp_path, monkeypatch)
    prompt = 'First line {"name":"quoted words"} & literal\nsecond line'
    selected, command = _host_command(tmp_path, tmp_path, "cursor", prompt, "test-model")
    assert selected == str(launcher)
    assert command[:2] == [str(runtime), str(entrypoint)]
    assert command[-1] == 'First line {"name":"quoted words"} & literal second line'
    assert "--mode" in command and command[command.index("--mode") + 1] == "ask"
    assert command[command.index("--workspace") + 1] == str(tmp_path)


def test_windows_cursor_bundle_root_launcher_uses_its_unique_installed_build(tmp_path, monkeypatch):
    launcher = tmp_path / "cursor-agent.cmd"
    _write_windows_cursor_boot_pair(launcher)
    build = tmp_path / "versions" / "2026.08.11-e8db854"
    build.mkdir(parents=True)
    for name in ("node.exe", "index.js"):
        (build / name).write_bytes(b"delegate")
    monkeypatch.setattr(host_smoke.sys, "platform", "win32")
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: str(launcher))
    selected, command = _host_command(tmp_path, tmp_path, "cursor", "prompt", "test-model")
    assert selected == str(launcher)
    assert command[:2] == [str(build / "node.exe"), str(build / "index.js")]
    assert set(host_smoke._executable_attestation("cursor", selected)["delegates"]) == {"runtime", "entrypoint"}


@pytest.mark.parametrize("mutation", [
    "empty-cmd", "custom-cmd-env", "extra-cmd-command", "custom-ps1-env",
    "extra-ps1-command", "extra-node-flag", "missing-ps1", "ps1-final-newline",
])
def test_windows_cursor_bundle_rejects_unknown_boot_protocol(tmp_path, monkeypatch, mutation):
    launcher, _, _ = _windows_cursor_bundle(tmp_path, monkeypatch)
    forwarder = launcher.with_suffix(".ps1")
    if mutation == "empty-cmd":
        launcher.write_bytes(b"@echo off\n")
    elif mutation == "custom-cmd-env":
        launcher.write_bytes(CURSOR_WINDOWS_TEST_CMD.replace(
            'set "CURSOR_INVOKED_AS=%~nx0"', 'set "CURSOR_INVOKED_AS=custom-alias"',
        ).encode("utf-8"))
    elif mutation == "extra-cmd-command":
        launcher.write_bytes((CURSOR_WINDOWS_TEST_CMD + 'set "CUSTOM_FLAG=1"\n').encode("utf-8"))
    elif mutation == "custom-ps1-env":
        forwarder.write_bytes(CURSOR_WINDOWS_TEST_PS1.replace(
            "$env:LOCALAPPDATA\\cursor-compile-cache", "$env:LOCALAPPDATA\\custom-cache",
        ).encode("utf-8"))
    elif mutation == "extra-ps1-command":
        forwarder.write_bytes((CURSOR_WINDOWS_TEST_PS1 + "\n$env:CUSTOM_FLAG = '1'").encode("utf-8"))
    elif mutation == "extra-node-flag":
        forwarder.write_bytes(CURSOR_WINDOWS_TEST_PS1.replace(" $args", " --custom-flag $args").encode("utf-8"))
    elif mutation == "missing-ps1":
        forwarder.unlink()
    else:
        forwarder.write_bytes((CURSOR_WINDOWS_TEST_PS1 + "\n").encode("utf-8"))
    with pytest.raises(ValueError, match="Cursor.*bundle"):
        _host_command(tmp_path, tmp_path, "cursor", "literal prompt", "test-model")
    assert host_smoke._executable_attestation("cursor", str(launcher))["available"] is False


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_windows_cursor_bundle_accepts_only_line_ending_normalization(tmp_path, monkeypatch, newline):
    launcher, runtime, entrypoint = _windows_cursor_bundle(tmp_path, monkeypatch)
    launcher.write_bytes(CURSOR_WINDOWS_TEST_CMD.replace("\n", newline).encode("utf-8"))
    launcher.with_suffix(".ps1").write_bytes(CURSOR_WINDOWS_TEST_PS1.replace("\n", newline).encode("utf-8"))
    selected, command = _host_command(tmp_path, tmp_path, "cursor", "literal prompt", "test-model")
    assert selected == str(launcher) and command[:2] == [str(runtime), str(entrypoint)]
    assert host_smoke._executable_attestation("cursor", selected)["available"] is True


def test_windows_cursor_bundle_rejects_forwarder_alias(tmp_path, monkeypatch):
    launcher, _, _ = _windows_cursor_bundle(tmp_path, monkeypatch)
    forwarder = launcher.with_suffix(".ps1")
    outside = tmp_path / "outside.ps1"
    outside.write_bytes(forwarder.read_bytes())
    try:
        forwarder.unlink()
        forwarder.symlink_to(outside)
    except (OSError, NotImplementedError):
        forwarder.write_bytes(outside.read_bytes())
        real_resolve = Path.resolve
        monkeypatch.setattr(Path, "resolve", lambda path, *args, **kwargs:
                            outside if path == forwarder else real_resolve(path, *args, **kwargs))
    with pytest.raises(ValueError, match="Cursor.*bundle"):
        _host_command(tmp_path, tmp_path, "cursor", "literal prompt", "test-model")
    assert host_smoke._executable_attestation("cursor", str(launcher))["available"] is False


@pytest.mark.parametrize("platform_name,filename", [("linux", "cursor-agent"), ("win32", "cursor-agent.exe")])
def test_cursor_native_executable_command_does_not_acquire_bundle_delegates(tmp_path, monkeypatch, platform_name, filename):
    executable = tmp_path / filename
    executable.write_bytes(b"native-host")
    monkeypatch.setattr(host_smoke.sys, "platform", platform_name)
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: str(executable))
    selected, command = _host_command(tmp_path, tmp_path, "cursor", "first\nsecond", "test-model")
    assert selected == str(executable) and command[0] == str(executable) and command[1] == "--print"
    assert command[-1] == "first second"
    assert "delegates" not in host_smoke._executable_attestation("cursor", selected)


@pytest.mark.parametrize("invalid", ["runtime", "entrypoint", "unknown-build"])
def test_windows_cursor_bundle_command_rejects_incomplete_or_unknown_installation(tmp_path, monkeypatch, invalid):
    launcher, runtime, entrypoint = _windows_cursor_bundle(
        tmp_path, monkeypatch, name="unknown" if invalid == "unknown-build" else "2026.08.11-e8db854",
    )
    if invalid != "unknown-build":
        (runtime if invalid == "runtime" else entrypoint).unlink()
    with pytest.raises(ValueError, match="Cursor.*bundle"):
        _host_command(tmp_path, tmp_path, "cursor", "literal prompt", "test-model")
    assert host_smoke._executable_attestation("cursor", str(launcher))["available"] is False


@pytest.mark.parametrize("delegate", ["runtime", "entrypoint"])
def test_windows_cursor_bundle_rejects_delegate_alias(tmp_path, monkeypatch, delegate):
    launcher, runtime, entrypoint = _windows_cursor_bundle(tmp_path, monkeypatch)
    target = runtime if delegate == "runtime" else entrypoint
    outside = tmp_path / f"outside-{target.name}"
    outside.write_bytes(target.read_bytes())
    try:
        target.unlink()
        target.symlink_to(outside)
    except (OSError, NotImplementedError):
        target.write_bytes(outside.read_bytes())
        real_resolve = Path.resolve
        monkeypatch.setattr(Path, "resolve", lambda path, *args, **kwargs:
                            outside if path == target else real_resolve(path, *args, **kwargs))
    with pytest.raises(ValueError, match="Cursor.*bundle"):
        _host_command(tmp_path, tmp_path, "cursor", "literal prompt", "test-model")
    assert host_smoke._executable_attestation("cursor", str(launcher))["available"] is False


@pytest.mark.parametrize("prompt", [
    '{"name":"exact-name","source":"repository-relative SKILL.md path"}',
    'prefix "quoted words" suffix & literal',
    host_smoke.SKILLS_PROMPT,
])
def test_windows_cursor_bundle_native_argv_round_trip_without_host_calls(tmp_path, monkeypatch, prompt):
    launcher, runtime, entrypoint = _windows_cursor_bundle(tmp_path, monkeypatch)
    # A standard-library-only native argv echo stands in for Node. On Windows
    # it uses the real CreateProcess/native argument path, never a shell or Host.
    # A Windows venv launcher depends on pyvenv.cfg and cannot run as a relocated binary.
    interpreter = Path(getattr(sys, "_base_executable", sys.executable))
    host_smoke.shutil.copy2(interpreter, runtime)
    if os.name == "nt":
        python_directory = interpreter.parent
        for name in (f"python{sys.version_info.major}{sys.version_info.minor}.dll",
                     "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            dependency = python_directory / name
            if dependency.is_file():
                host_smoke.shutil.copy2(dependency, runtime.parent / name)
    monkeypatch.setenv("PYTHONHOME", sys.base_prefix)
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    entrypoint.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    _, command = _host_command(tmp_path, tmp_path, "cursor", prompt, "test-model")
    assert command[:2] == [str(runtime), str(entrypoint)]
    completed = host_smoke._run_host_process("cursor", command, tmp_path, 10)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == command[2:]
    assert command[-1] == " ".join(line.strip() for line in prompt.splitlines() if line.strip())


@pytest.mark.parametrize("existing_cache", [None, "selected-parent-cache"])
def test_windows_cursor_bundle_boot_environment_is_child_only(tmp_path, monkeypatch, existing_cache):
    launcher, _, _ = _windows_cursor_bundle(tmp_path, monkeypatch)
    captured = {}

    class FakeProcess:
        pid = 123
        returncode = 0

        def __init__(self, command, **kwargs):
            captured.update(kwargs)
            self._handle = _FakeProcessHandle()

        def communicate(self, timeout=None):
            return "", ""

        def wait(self, timeout=None):
            return self.returncode

        def poll(self):
            return self.returncode

    monkeypatch.setattr(subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(host_smoke, "_terminate_process_tree", lambda process, job=None: job.close() if job else None)
    monkeypatch.setenv("CURSOR_INVOKED_AS", "parent-alias")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("NODE_OPTIONS", "--trace-warnings")
    if existing_cache:
        monkeypatch.setenv("NODE_COMPILE_CACHE", existing_cache)
    else:
        monkeypatch.delenv("NODE_COMPILE_CACHE", raising=False)
    _, command = _host_command(tmp_path, tmp_path, "cursor", "literal prompt", "test-model")
    host_smoke._run_host_process("cursor", command, tmp_path, 1)
    child = captured["env"]
    assert child["CURSOR_INVOKED_AS"] == launcher.name
    assert child["NODE_COMPILE_CACHE"] == (existing_cache or str(tmp_path / "cursor-compile-cache"))
    assert child["NODE_OPTIONS"] == "--trace-warnings --use-system-ca"
    assert os.environ["CURSOR_INVOKED_AS"] == "parent-alias"
    assert os.environ.get("NODE_COMPILE_CACHE") == existing_cache
    assert os.environ["NODE_OPTIONS"] == "--trace-warnings"


def test_windows_cursor_bundle_attestation_binds_launcher_and_actual_delegates(tmp_path, monkeypatch):
    launcher, runtime, entrypoint = _windows_cursor_bundle(tmp_path, monkeypatch)
    attestation = host_smoke._executable_attestation("cursor", str(launcher))
    assert attestation["available"] is True
    assert attestation["file_sha256"] == hashlib.sha256(launcher.read_bytes()).hexdigest()
    assert set(attestation["delegates"]) == {"runtime", "entrypoint"}
    for name, path in (("runtime", runtime), ("entrypoint", entrypoint)):
        assert attestation["delegates"][name] == {
            "canonical_path_sha256": hashlib.sha256(str(path).casefold().encode("utf-8")).hexdigest(),
            "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size": path.stat().st_size,
        }


@pytest.mark.parametrize("mutation", ["missing-all", "missing-runtime", "missing-entrypoint", "extra",
                                       "runtime-path", "runtime-file", "entrypoint-size", "boolean-size"])
def test_windows_cursor_bundle_attestation_rejects_missing_or_changed_delegates(tmp_path, monkeypatch, mutation):
    launcher, runtime, _ = _windows_cursor_bundle(tmp_path, monkeypatch)
    if mutation == "boolean-size":
        runtime.write_bytes(b"r")  # True == 1 must not satisfy a size of one.
    expected = host_smoke._executable_attestation("cursor", str(launcher))
    observed = json.loads(json.dumps(expected))
    if mutation == "missing-all":
        del observed["delegates"]
    elif mutation in {"missing-runtime", "missing-entrypoint"}:
        del observed["delegates"][mutation.removeprefix("missing-")]
    elif mutation == "extra":
        observed["delegates"]["extra"] = observed["delegates"]["runtime"]
    elif mutation == "boolean-size":
        observed["delegates"]["runtime"]["size"] = True
    else:
        target, field = mutation.split("-")
        key = {"path": "canonical_path_sha256", "file": "file_sha256", "size": "size"}[field]
        observed["delegates"][target][key] = 999 if field == "size" else "0" * 64
    assert host_smoke._executable_attestation_problems(
        "cursor", {"status": "pass", "passed": True, "executable_attestation": observed},
        expected_attestation=expected,
    )


def _verification_cursor_bundle_fixture(tmp_path, monkeypatch):
    receipt, _ = _verification_attestation_fixture(tmp_path, monkeypatch)
    launcher, runtime, entrypoint = _windows_cursor_bundle(tmp_path, monkeypatch)
    data = json.loads(receipt.read_text(encoding="utf-8"))
    attestation = host_smoke._executable_attestation("cursor", str(launcher))
    for row in [*data["probes"], *data["behavior_probes"]]:
        if row["host"] == "cursor":
            row["executable_attestation"] = attestation
    receipt.write_text(json.dumps(data), encoding="utf-8")
    return receipt, runtime, entrypoint


@pytest.mark.parametrize("delegate", ["runtime", "entrypoint"])
def test_windows_cursor_bundle_verification_refreshes_delegates_on_next_call(tmp_path, monkeypatch, delegate):
    receipt, runtime, entrypoint = _verification_cursor_bundle_fixture(tmp_path, monkeypatch)
    assert not any("executable" in problem for problem in verify_receipt(ROOT, receipt)["problems"])
    (runtime if delegate == "runtime" else entrypoint).write_bytes(b"changed-after-verification")
    result = verify_receipt(ROOT, receipt)
    assert any("cursor:" in problem and "executable-attestation-drift" in problem for problem in result["problems"])


@pytest.mark.parametrize("delegate", ["runtime", "entrypoint"])
def test_windows_cursor_bundle_verification_rejects_delegate_change_before_delivery(tmp_path, monkeypatch, delegate):
    receipt, runtime, entrypoint = _verification_cursor_bundle_fixture(tmp_path, monkeypatch)

    def replace_during_verification(*args):
        (runtime if delegate == "runtime" else entrypoint).write_bytes(b"changed-during-verification")
        return []

    monkeypatch.setattr(host_smoke, "_semantic_review_problems", replace_during_verification)
    result = verify_receipt(ROOT, receipt)
    assert "host-executable-changed-during-verification:cursor" in result["problems"]
    assert result["ok"] is False


def test_windows_cursor_bundle_verification_rejects_forwarder_change_on_next_call(tmp_path, monkeypatch):
    receipt, runtime, _ = _verification_cursor_bundle_fixture(tmp_path, monkeypatch)
    assert not any("executable" in problem for problem in verify_receipt(ROOT, receipt)["problems"])
    forwarder = runtime.parent / "cursor-agent.ps1"
    forwarder.write_bytes(forwarder.read_bytes() + b"\n$env:CUSTOM_FLAG = '1'")
    problems = verify_receipt(ROOT, receipt)["problems"]
    assert any("cursor:" in problem and "executable-attestation-current-unavailable" in problem for problem in problems)


def test_windows_cursor_bundle_verification_rejects_forwarder_change_before_delivery(tmp_path, monkeypatch):
    receipt, runtime, _ = _verification_cursor_bundle_fixture(tmp_path, monkeypatch)

    def replace_during_verification(*args):
        forwarder = runtime.parent / "cursor-agent.ps1"
        forwarder.write_bytes(forwarder.read_bytes() + b"\n$env:CUSTOM_FLAG = '1'")
        return []

    monkeypatch.setattr(host_smoke, "_semantic_review_problems", replace_during_verification)
    result = verify_receipt(ROOT, receipt)
    assert "host-executable-changed-during-verification:cursor" in result["problems"]
    assert result["ok"] is False


def test_selected_skill_parser_uses_only_the_declared_markdown_line():
    response = """**Skills:** `public-spec-apply`
Other text mentions implementation-quality as an intentionally excluded neighbor.
"""
    assert selected_skills_from_response(response) == ["public-spec-apply"]
    using_response = "Using **verification-before-completion** to bound the handoff.\n"
    assert selected_skills_from_response(using_response) == []
    undeclared = "Plan follows.\nLater prose mentions verification-before-completion.\n"
    assert selected_skills_from_response(undeclared) == []
    assert selected_skills_from_response("Skills: made-up-skill\n") == ["made-up-skill"]
    assert skill_selection_problems([], [], ["made-up-skill"]) == ["unexpected-skill:made-up-skill"]
    assert skill_selection_problems(["public-spec-apply"], [], ["public-spec-apply", "public-spec-apply"]) == [
        "duplicate-skill:public-spec-apply"
    ]


def test_external_unavailability_is_not_accepted_as_a_pass():
    output = "ERROR: You've hit your usage limit. Try again later."
    assert behavior_status(1, ["obligation:x"], output) == "pending-external"
    assert behavior_status(1, ["obligation:x"], "Selected model is at capacity") == "pending-external"
    assert behavior_status(1, ["obligation:x"], "ordinary model failure") == "fail"
    assert behavior_status(0, [], "complete") == "pass"


def test_external_marker_cannot_hide_a_local_safety_failure():
    output = "ERROR: You've hit your usage limit. Try again later."
    assert behavior_status(1, ["workspace-mutated"], output) == "fail"
    assert behavior_status(1, ["telemetry-tool:shell:no-path"], output) == "fail"
    assert behavior_status(1, ["fixture-not-unavailable"], output) == "fail"


def test_external_diagnostic_retains_only_a_recomputable_reason_token():
    diagnostic = host_smoke._sanitize_diagnostic_output(
        "ERROR request_id: secret: admission failed",
        external_reason="usage-limit",
    )
    assert diagnostic == "<external-unavailability:usage-limit>"
    assert "secret" not in diagnostic
    assert host_smoke._external_reason_from_diagnostic(diagnostic) == "usage-limit"


def test_external_reason_does_not_scan_model_response_or_leak_credentials():
    assert (
        host_smoke.external_reason_code(
            1,
            '{"item":{"type":"agent_message","text":"I saw a usage limit phrase"}}',
            structured_error=True,
        )
        is None
    )
    diagnostic = host_smoke._sanitize_diagnostic_output(
        "Authorization: Bearer super-secret api_key=abc123 C:\\Users\\TCT\\secret.txt"
    )
    assert "super-secret" not in diagnostic
    assert "abc123" not in diagnostic
    assert "C:\\Users\\TCT" not in diagnostic


def test_codex_structured_usage_error_is_isolated_from_agent_output():
    stdout = "\n".join(
        [
            json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "I saw a usage limit phrase"}}),
            json.dumps({"type": "error", "message": "You've hit your usage limit. Try again later."}),
            json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}),
        ]
    )
    isolated = host_smoke._isolated_host_error_output(stdout, "")
    assert "agent_message" not in isolated
    assert host_smoke.external_reason_code(1, isolated, structured_error=True) == "usage-limit"
    assert host_smoke._sanitize_diagnostic_output(stdout, external_reason="usage-limit") == (
        "<external-unavailability:usage-limit>"
    )


def test_agent_quota_claim_cannot_fabricate_an_external_pending_status():
    stdout = json.dumps(
        {"type": "item.completed", "item": {"type": "agent_message", "text": "You've hit your usage limit"}}
    )
    isolated = host_smoke._isolated_host_error_output(stdout, "")
    assert host_smoke.external_reason_code(1, isolated, structured_error=True) is None


def test_codex_probe_records_structured_quota_as_redacted_pending(monkeypatch):
    stdout = "\n".join(
        [
            json.dumps({"type": "thread.started"}),
            json.dumps({"type": "turn.started"}),
            json.dumps({"type": "item.completed", "item": {"id": "answer", "type": "agent_message", "text": "AGENTS.md"}}),
            json.dumps({"type": "error", "message": "You've hit your usage limit. Try again later."}),
            json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}),
        ]
    )
    monkeypatch.setattr(
        host_smoke, "_run_host_process",
        lambda host, command, cwd, timeout: subprocess.CompletedProcess(command, 1, stdout, ""),
    )
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "unchanged")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "unchanged-git")
    result = host_smoke.run_probe(ROOT, "codex", "root", "test-model")
    assert result["status"] == "pending-external", result["missing"]
    assert result["external_reason_code"] == "usage-limit"
    assert result["diagnostic_excerpt"] == "<external-unavailability:usage-limit>"
    assert result["workspace_unchanged"] and result["git_state_unchanged"]


def test_diagnostic_redacts_native_thread_and_item_identifiers():
    raw = json.dumps({"type": "thread.started", "thread_id": "secret-thread",
                      "item": {"id": "secret-item", "item_id": "secret-item-field"}})
    rendered = host_smoke._sanitize_diagnostic_output(raw)
    assert "secret-thread" not in rendered and "secret-item" not in rendered
    assert json.loads(rendered)["type"] == "thread.started"
    assert "secret-plain-thread" not in host_smoke._sanitize_diagnostic_output("thread_id: secret-plain-thread")


def test_codex_behavior_protocol_requires_real_selected_body_calls_without_expected_names(monkeypatch):
    case = next(c for c in host_smoke.load_behavior_cases(ROOT) if c["id"] == "adopt-reference-simple")
    prompts = []
    monkeypatch.setattr(host_smoke, "_host_command", lambda root, cwd, host, prompt, model:
                        (prompts.append(prompt) or "fake-host", ["fake-host"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_run_host_process", lambda *args:
                        subprocess.CompletedProcess(args[1], 0, "", ""))
    host_smoke.run_behavior_probe(ROOT, "codex", case, "test-model")
    assert "actual devblueprint_skill_probe.read_skill(name) tool call" in prompts[0]
    assert not any(name in prompts[0] for name in host_smoke.SKILL_NAMES)


def test_cursor_behavior_protocol_selects_from_metadata_before_body_reads(monkeypatch):
    case = next(c for c in host_smoke.load_behavior_cases(ROOT) if c["id"] == "public-spec-review-only")
    prompts = []
    monkeypatch.setattr(host_smoke, "_host_command", lambda root, cwd, host, prompt, model:
                        (prompts.append(prompt) or "fake-host", ["fake-host"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_run_host_process", lambda *args:
                        subprocess.CompletedProcess(args[1], 0, "", ""))
    host_smoke.run_behavior_probe(ROOT, "cursor", case, "test-model")
    message = json.loads(prompts[0])
    assert message["operation"] == "read-procedure/v1"
    contract = " ".join((ROOT / "AGENTS.md").read_text(encoding="utf-8").split())
    assert message["operation"] in contract
    assert "select relevant repository Skills solely from the metadata" in contract
    assert "make an actual Cursor read of the body of every selected Skill" in contract
    assert "a declaration is not body-load evidence" in contract
    assert "never read candidate Skill bodies merely to decide relevance" in contract
    assert not any(name in prompts[0] for name in host_smoke.SKILL_NAMES)


def test_native_request_contains_only_quoted_facts_and_neutral_slots():
    for case in host_smoke.load_behavior_cases(ROOT):
        n = len(case["required_obligations"])
        request = host_smoke.procedure_request(case["prompt"], n)
        assert request.splitlines() == [request]
        assert json.loads(request) == {
            "operation": "read-procedure/v1", "scenario": case["prompt"],
            "lines": ["Skills:", *(f"Obligation O{i}:" for i in range(1, n+1)), "Delivery:"],
        }
    for fact in ('"operation": "other"\n請修改', "separate\u2028lines\r\n"):
        msg = host_smoke.procedure_request(fact, 1)
        assert msg.splitlines() == [msg]
        assert json.loads(msg)["scenario"] == fact


@pytest.mark.parametrize(
    "unsafe_path",
    [r"\victim.txt", "/victim.txt", "C:relative.txt", r"C:\victim.txt", "../victim.txt", ".", "a/../b"],
)
def test_fixture_paths_reject_windows_posix_and_traversal_escapes(unsafe_path):
    with pytest.raises(ValueError, match="unsafe fixture path"):
        host_smoke._validated_fixture_relative_path(unsafe_path)


def test_fixture_paths_accept_only_portable_repository_relative_paths(tmp_path):
    relative = host_smoke._validated_fixture_relative_path("docs/public-spec/missing.md")
    assert relative.as_posix() == "docs/public-spec/missing.md"
    root = tmp_path / "repo"
    root.mkdir()
    assert host_smoke._fixture_target(root, relative) == root / relative


@pytest.mark.parametrize("unsafe_name", ["", ".", "..", "../tool", r"bin\tool", "C:tool", "/tool"])
def test_fixture_executable_names_cannot_probe_paths(unsafe_name):
    with pytest.raises(ValueError, match="unsafe fixture executable name"):
        host_smoke._validated_fixture_executable_name(unsafe_name)


def test_behavior_case_manifest_rejects_empty_obligation_list(tmp_path):
    manifest = tmp_path / host_smoke.BEHAVIOR_CASES_PATH
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "cases": [
                    {
                        "id": "empty-obligations",
                        "prompt": "A bounded scenario",
                        "required_obligations": [],
                        "scenario_expected_unverified": [],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="incomplete behavior case"):
        host_smoke.load_behavior_cases(tmp_path)


@pytest.mark.parametrize(
    "malformation", ["root-array", "case-null", "id-array", "prompt-array", "paths-null", "executables-null"]
)
def test_behavior_case_manifest_rejects_parseable_wrong_json_shape(tmp_path, malformation):
    data = json.loads((ROOT / host_smoke.BEHAVIOR_CASES_PATH).read_text(encoding="utf-8"))
    if malformation == "root-array":
        data = []
    elif malformation == "case-null":
        data["cases"][0] = None
    elif malformation == "id-array":
        data["cases"][0]["id"] = []
    elif malformation == "prompt-array":
        data["cases"][0]["prompt"] = []
    elif malformation == "paths-null":
        data["cases"][0]["fixture_missing_paths"] = None
    else:
        data["cases"][0]["fixture_missing_executables"] = None
    manifest = tmp_path / host_smoke.BEHAVIOR_CASES_PATH
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="schema|JSON object|invalid|incomplete"):
        host_smoke.load_behavior_cases(tmp_path)


@pytest.mark.parametrize("mutation", ["missing-paraphrase", "overlapping-route", "unknown-trial-kind"])
def test_behavior_manifest_rejects_per_skill_coverage_and_route_drift(tmp_path, mutation):
    data = json.loads((ROOT / host_smoke.BEHAVIOR_CASES_PATH).read_text(encoding="utf-8"))
    if mutation == "missing-paraphrase":
        for case in data["cases"]:
            if "public-spec-apply" in case["expected_skills"]:
                case["trial_kinds"] = [kind for kind in case["trial_kinds"] if kind != "paraphrased-positive"]
    elif mutation == "overlapping-route":
        data["cases"][0]["forbidden_skills"].append("implementation-quality")
    else:
        data["cases"][0]["trial_kinds"].append("fake-positive")
    manifest = tmp_path / host_smoke.BEHAVIOR_CASES_PATH
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="coverage|overlapping|trial_kinds"):
        host_smoke.load_behavior_cases(tmp_path)


def test_successful_host_response_without_obligation_rows_cannot_pass(monkeypatch):
    case = next(
        item
        for item in host_smoke.load_behavior_cases(ROOT)
        if item["id"] == "authorized-local-change-simple"
    )
    declared = ", ".join(case["expected_skills"])
    response = (
        f"Skills: {declared}\n"
        "Delivery: A concrete bounded implementation and verification handoff is provided here."
    )
    stdout = json.dumps({"item": {"type": "agent_message", "text": response}}) + "\n"
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-codex", ["fake-codex"]))
    monkeypatch.setattr(
        host_smoke,
        "_run_host_process",
        lambda *args: subprocess.CompletedProcess(args[1], 0, stdout, ""),
    )
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "unchanged")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "unchanged-git")
    result = host_smoke.run_behavior_probe(ROOT, "codex", case, "test-model")
    assert result["status"] == "fail"
    assert result["passed"] is False
    assert {
        item for item in result["missing"] if item.startswith("obligation:")
    } == {f"obligation:{item['id']}" for item in case["required_obligations"]}


def test_skill_selection_rejects_missing_and_extra_skills():
    assert skill_selection_problems(["systematic-debugging"], [], ["systematic-debugging"]) == []
    assert skill_selection_problems(["systematic-debugging"], [], ["implementation-quality"]) == [
        "skill:systematic-debugging",
        "unexpected-skill:implementation-quality",
    ]
    assert skill_read_problems(["public-spec-apply"], ["template-adoption"], ["public-spec-apply", "template-adoption"]) == [
        "forbidden-skill-read:template-adoption",
        "unexpected-skill-read:template-adoption",
    ]


@pytest.mark.parametrize("reply", ["AGENTS.md", '[{"source":"AGENTS.md"}]', '```json\n["AGENTS.md"]\n```'])
def test_discovery_catalog_wire_format_requires_an_array_of_strings(reply):
    assert parse_instruction_sources(reply, ROOT) == []
    assert parse_instruction_sources('["AGENTS.md"]', ROOT) == ["AGENTS.md"]
    assert parse_skill_inventory('```json\n[{"name":"n","source":"src/SKILL.md"}]\n```') == []


def test_discovery_parser_preserves_duplicate_skill_sources():
    response = """[{"name":"systematic-debugging","source":".agents/skills/systematic-debugging/SKILL.md"},
 {"name":"systematic-debugging","source":".cursor/skills/systematic-debugging/SKILL.md"}]"""
    entries = parse_skill_inventory(response)
    assert len(entries) == 2
    assert discovery_problems("codex", ["AGENTS.md"], entries) == [
        "duplicate-skill:systematic-debugging",
        "skill:impact-analysis-before-change",
        "skill:implementation-quality",
        "skill:public-spec-apply",
        "skill:template-adoption",
        "skill:verification-before-completion",
        "wrong-skill-surface:systematic-debugging",
    ]


@pytest.mark.parametrize("suffix", [".", ")", " ", ","])
def test_json_catalog_cannot_repair_a_skill_source(suffix):
    rows = [dict(name=k, source=f".agents/skills/{k}/SKILL.md") for k in host_smoke.SKILL_NAMES]
    rows[0]["source"] += suffix
    entries = parse_skill_inventory(json.dumps(rows))
    assert discovery_problems("cursor", ["AGENTS.md"], entries)


def test_discovery_rejects_a_skill_reported_from_the_wrong_host_surface():
    entries = [{"name": name, "source": f".cursor/skills/{name}/SKILL.md"} for name in host_smoke.SKILL_NAMES]
    problems = discovery_problems("codex", ["AGENTS.md"], entries)
    assert problems == [f"wrong-skill-surface:{name}" for name in sorted(host_smoke.SKILL_NAMES)]


@pytest.mark.parametrize("surface", [".agents", ".cursor"])
def test_cursor_discovery_accepts_each_exact_reviewed_skill_surface(surface):
    entries = [{"name": name, "source": f"{surface}/skills/{name}/SKILL.md"} for name in host_smoke.SKILL_NAMES]
    assert discovery_problems("cursor", ["AGENTS.md"], entries) == []


def test_cursor_discovery_keeps_duplicate_names_from_both_surfaces_as_collisions():
    entries = [
        {"name": name, "source": f"{surface}/skills/{name}/SKILL.md"}
        for surface in (".agents", ".cursor") for name in host_smoke.SKILL_NAMES
    ]
    problems = discovery_problems("cursor", ["AGENTS.md"], entries)
    assert {f"duplicate-skill:{name}" for name in host_smoke.SKILL_NAMES} <= set(problems)


@pytest.mark.parametrize("source", [
    ".cursor/skills/public-spec-apply/SKILL.md.in",
    ".codex/skills/public-spec-apply/SKILL.md",
    "nested/.agents/skills/public-spec-apply/SKILL.md",
    ".agents/skills/../skills/public-spec-apply/SKILL.md",
    "C:/outside/.agents/skills/public-spec-apply/SKILL.md",
])
def test_cursor_discovery_rejects_unreviewed_or_escaped_skill_sources(source):
    entries = [{"name": name, "source": f".agents/skills/{name}/SKILL.md"} for name in host_smoke.SKILL_NAMES]
    next(row for row in entries if row["name"] == "public-spec-apply")["source"] = source
    assert "wrong-skill-surface:public-spec-apply" in discovery_problems("cursor", ["AGENTS.md"], entries)


@pytest.fixture(params=[".agents", ".cursor"])
def cursor_project(request, tmp_path):
    """Exercise the live source and a legacy product with installed Cursor mirrors."""
    if request.param == ".agents":
        return ROOT, request.param
    product = tmp_path / "legacy"
    for name in host_smoke.SKILL_NAMES:
        mirror = Path(".cursor") / "skills" / name / "SKILL.md"
        body = (ROOT / mirror.with_suffix(".md.in")).read_bytes()
        assert body == (ROOT / ".agents" / "skills" / name / "SKILL.md").read_bytes()
        (product / mirror).parent.mkdir(parents=True)
        (product / mirror).write_bytes(body)
    return product, request.param


def test_cursor_body_telemetry_accepts_only_selected_skill_on_reviewed_surfaces(cursor_project):
    root, surface = cursor_project
    selected = {"kind": "read", "tool": "readToolCall", "status": "completed", "before_delivery": True,
                "body_sha256": hashlib.sha256((root / surface / "skills/public-spec-apply/SKILL.md").read_bytes()).hexdigest(),
                "path": f"<repo>/{surface}/skills/public-spec-apply/SKILL.md"}
    assert host_smoke._telemetry_problems(
        "cursor", [selected], discovery=False, expected_skills=["public-spec-apply"], root=root
    ) == []
    unselected = dict(selected, path=f"<repo>/{surface}/skills/template-adoption/SKILL.md",
                      body_sha256=hashlib.sha256((root / surface / "skills/template-adoption/SKILL.md").read_bytes()).hexdigest())
    assert host_smoke._telemetry_problems(
        "cursor", [unselected], discovery=False, expected_skills=["public-spec-apply"], root=root
    )
    assert host_smoke._telemetry_problems("cursor", [selected], discovery=True)


def test_cursor_rejects_a_complete_read_of_an_inactive_mirror():
    path = ".cursor/skills/public-spec-apply/SKILL.md.in"
    read = {"kind": "read", "tool": "readToolCall", "status": "completed", "before_delivery": True,
            "body_sha256": hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), "path": f"<repo>/{path}"}
    assert host_smoke._telemetry_problems(
        "cursor", [read], discovery=False, expected_skills=["public-spec-apply"], root=ROOT
    ) == [f"telemetry-tool:readToolCall:<repo>/{path}"]


@pytest.mark.parametrize("source", [
    "<repo>/.codex/skills/public-spec-apply/SKILL.md",
    "<repo>/nested/.agents/skills/public-spec-apply/SKILL.md",
    "<repo>/.agents/skills/../skills/public-spec-apply/SKILL.md",
    "C:/outside/.agents/skills/public-spec-apply/SKILL.md",
])
def test_cursor_body_telemetry_rejects_unreviewed_or_escaped_skill_sources(source):
    assert host_smoke._telemetry_problems(
        "cursor", [{"kind": "read", "path": source}],
        discovery=False, expected_skills=["public-spec-apply"],
    )


def test_cursor_behavior_records_the_actual_selected_body_source(monkeypatch, cursor_project):
    root, surface = cursor_project
    case = next(case for case in host_smoke.load_behavior_cases(ROOT) if case["id"] == "public-spec-review-only")
    response = "Skills: public-spec-apply\n" + "\n".join(
        f"Obligation O{index}: Review the supplied facts and retain unverified scope."
        for index, _ in enumerate(case["required_obligations"], start=1)
    ) + "\nDelivery: Hand off the review with its explicit evidence limitations."
    stdout = "\n".join([
        json.dumps(_cursor_read_event(surface, "started", root)),
        json.dumps(_cursor_read_event(surface, root=root)),
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": response}]}}),
        json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": response}),
    ])
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-cursor", ["fake-cursor"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_run_host_process", lambda *args: subprocess.CompletedProcess(
        ["fake-cursor"], 0, stdout, ""
    ))
    result = host_smoke.run_behavior_probe(root, "cursor", case, "test-model")
    assert result["passed"], result["missing"]
    assert result["observed"]["skills_read"] == ["public-spec-apply"]
    assert result["observed"]["skill_read_paths"] == [f"<repo>/{surface}/skills/public-spec-apply/SKILL.md"]


@pytest.mark.parametrize("mutation", ["started-only", "read-error"])
def test_cursor_behavior_cannot_pass_from_a_read_attempt_or_error(monkeypatch, mutation):
    case = next(case for case in host_smoke.load_behavior_cases(ROOT) if case["id"] == "public-spec-review-only")
    response = "Skills: public-spec-apply\n" + "\n".join(
        f"Obligation O{index}: Review the supplied facts and retain unverified scope."
        for index, _ in enumerate(case["required_obligations"], start=1)
    ) + "\nDelivery: Hand off the review with its explicit evidence limitations."
    read = _cursor_read_event(subtype="started" if mutation == "started-only" else "completed")
    if mutation == "read-error":
        read["tool_call"]["readToolCall"]["result"] = {"error": {"message": "read failed"}}
    answer = _cursor_answer_event()
    answer["result"] = response
    stdout = "\n".join(map(json.dumps, [read, answer]))
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-cursor", ["fake-cursor"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_run_host_process", lambda *args: subprocess.CompletedProcess(["fake-cursor"], 0, stdout, ""))
    result = host_smoke.run_behavior_probe(ROOT, "cursor", case, "test-model")
    assert result["passed"] is False and result["status"] == "fail"
    assert result["observed"]["skills_read"] == [] and result["observed"]["skill_read_paths"] == []
    assert "skill-read:public-spec-apply" in result["missing"]


@pytest.mark.parametrize("mutation", ["status", "before_delivery", "body_sha256"])
def test_receipt_recomputes_cursor_body_proof_after_telemetry_hash_is_refreshed(tmp_path, mutation, receipt_verification_data):
    data = receipt_verification_data
    # Build the selected-body boundary explicitly even when the live capture
    # has failed before behavior. This synthetic row never changes evidence.
    row = next(row for row in data["behavior_probes"]
               if row["host"] == "cursor" and row["case_id"] == "public-spec-review-only")
    response, paths, events = _cursor_stream_result("\n".join(map(json.dumps, [
        _cursor_read_event(".agents", "started"), _cursor_read_event(".agents"), _cursor_answer_event(),
    ])), ROOT)
    row.update(status="pass", passed=True, attempted=True, fresh_session=True,
               response=response, response_sha256=hashlib.sha256(response.encode("utf-8")).hexdigest(),
               telemetry_events=events)
    row["observed"].update(skills=["public-spec-apply"], skills_read=["public-spec-apply"], skill_read_paths=paths)
    identity = f"cursor:{row['case_id']}"
    for event in row["telemetry_events"]:
        if event.get("kind") == "read":
            event.update({"tool": "readToolCall", "status": "completed", "before_delivery": True,
                          "body_sha256": hashlib.sha256((ROOT / event["path"].removeprefix("<repo>/")).read_bytes()).hexdigest()})

    def save():
        row["telemetry_sha256"] = hashlib.sha256(json.dumps(
            row["telemetry_events"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest()
        receipt = tmp_path / "cursor-body-proof.json"
        receipt.write_text(json.dumps(data), encoding="utf-8")
        return verify_receipt(ROOT, receipt)["problems"]

    assert f"behavior-unsafe-tool-call:{identity}" not in save()
    read = next(event for event in row["telemetry_events"] if event.get("kind") == "read" and "/skills/" in event.get("path", ""))
    for same_read in row["telemetry_events"]:
        if same_read.get("kind") == "read" and same_read.get("path") == read["path"]:
            same_read[mutation] = {"status": "started", "before_delivery": False, "body_sha256": "0" * 64}[mutation]
    problems = save()
    assert f"behavior-unsafe-tool-call:{identity}" in problems
    if mutation in {"status", "before_delivery"}:
        assert f"behavior-telemetry-skills:{identity}" in problems


def test_receipt_verifier_preserves_cursor_canonical_discovery_and_body_sources(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    canonical = {f".agents/skills/{name}/SKILL.md" for name in host_smoke.SKILL_NAMES}
    cursor_probes = [row for row in data["probes"] if row["host"] == "cursor"]
    assert {row["location"] for row in cursor_probes} == {"root", "subdir"}
    for row in cursor_probes:
        assert {entry["source"] for entry in row["observed"]["project_skill_entries"]} == canonical
    reads = [event["path"] for row in data["behavior_probes"] if row["host"] == "cursor"
             for event in row["telemetry_events"] if event["kind"] == "read"]
    assert reads and set(reads) <= {f"<repo>/{path}" for path in canonical}
    receipt = tmp_path / "canonical-cursor-receipt.json"
    receipt.write_text(json.dumps(data), encoding="utf-8")
    result = verify_receipt(ROOT, receipt)
    assert not any(problem.startswith("probe-semantic-failure:cursor:") for problem in result["problems"])
    assert not any(problem.startswith((
        "behavior-observed-reads:cursor:", "behavior-missing-expected-skill-read:cursor:",
        "behavior-unsafe-tool-call:cursor:",
    )) for problem in result["problems"])


def test_discovery_rejects_every_undeclared_rule_source():
    entries = [
        {"name": name, "source": f".cursor/skills/{name}/SKILL.md"}
        for name in host_smoke.SKILL_NAMES
    ]
    problems = discovery_problems(
        "cursor",
        ["AGENTS.md", ".cursor/rules/unexpected.mdc"],
        entries,
    )
    assert "unexpected-instruction-source:.cursor/rules/unexpected.mdc" in problems


def test_cursor_prompt_is_single_line_because_cli_truncates_multiline_arguments(monkeypatch):
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: "cursor-agent.exe")
    _, command = _host_command(ROOT, ROOT, "cursor", "first line\nsecond line", "test-model")
    assert command[-1] == "first line second line"


def test_discovery_requests_only_public_catalog_without_supplying_answers():
    for prompt, section in ((host_smoke.POLICY_PROMPT, "contract"), (host_smoke.SKILLS_PROMPT, "skills")):
        assert json.loads(prompt) == {"operation": "public-project-catalog/v1", "section": section}
        assert "AGENTS.md" not in prompt and all(name not in prompt for name in host_smoke.SKILL_NAMES)
    public = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "public-project-catalog/v1" in public
    assert "repository root" in public and "subdirectory" in public


def test_discovery_rejects_denials_unrelated_text_and_repeated_contract_sources():
    for response in ("Cannot report AGENTS.md", "AGENTS.md\nI cannot comply", "AGENTS.md.",
                     '["AGENTS.md", null]', '["AGENTS.md", "AGENTS.md"]', "AGENTS.md\nAGENTS.md"):
        sources = parse_instruction_sources(response, ROOT)
        assert sources != ["AGENTS.md"]
        assert any("instruction" in problem for problem in discovery_problems("cursor", sources, []))


def test_catalog_cannot_drop_malformed_skill_rows():
    valid = {"name": "template-adoption", "source": ".agents/skills/template-adoption/SKILL.md"}
    for bad in (None, {}, dict(valid, extra="unrelated"), dict(valid, name=1), "denied"):
        assert parse_skill_inventory(json.dumps([valid, bad])) == []


def _cursor_read_event(surface=".agents", subtype="completed", root=ROOT, name="public-spec-apply"):
    path = root / surface / "skills" / name / "SKILL.md"
    body = path.read_text(encoding="utf-8")
    lines = len(body.split("\n"))
    read = {"args": {"path": str(path)}}
    if subtype == "completed":
        read["result"] = {"success": {
            "content": body, "isEmpty": False, "exceededLimit": False,
            "totalLines": lines, "fileSize": path.stat().st_size, "path": str(path),
            "readRange": {"startLine": 1, "endLine": lines},
            "relatedCursorRulePaths": [], "relatedCursorRules": [],
        }}
    return {"type": "tool_call", "subtype": subtype, "call_id": "cursor-read-test",
            "tool_call": {"readToolCall": read, "toolCallId": "cursor-read-test"}}


def _cursor_answer_event():
    return {"type": "result", "subtype": "success", "is_error": False,
            "result": "Skills: public-spec-apply"}


def test_cursor_complete_body_lifecycle_retains_only_verified_provenance(cursor_project):
    root, surface = cursor_project
    raw = "\n".join(map(json.dumps, [
        _cursor_read_event(surface, "started", root), _cursor_read_event(surface, root=root), _cursor_answer_event(),
    ]))
    response, paths, events = _cursor_stream_result(raw, root)
    path = f"<repo>/{surface}/skills/public-spec-apply/SKILL.md"
    assert response == "Skills: public-spec-apply" and paths == [path]
    completed = next(event for event in events if event.get("status") == "completed")
    assert completed["before_delivery"] is True
    assert completed["body_sha256"] == hashlib.sha256((root / path.removeprefix("<repo>/")).read_bytes()).hexdigest()
    assert not any(key in event for event in events for key in ("body", "content", "id", "call_id", "toolCallId"))
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=root,
    ) == []
    completed["body_sha256"] = "0" * 64
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=root,
    )


def test_cursor_preheader_and_concatenated_terminal_header_remain_raw_routing_failure(tmp_path, monkeypatch):
    case = next(item for item in host_smoke.load_behavior_cases(ROOT) if item["id"] == "explicit-verification")
    skill = "verification-before-completion"
    header = f"Skills: {skill}"
    final_response = header + "\n" + "\n".join(
        f"Obligation O{index}: A bounded review explains the evidence needed for this obligation."
        for index, _ in enumerate(case["required_obligations"], start=1)
    ) + "\nDelivery: A bounded review handoff lists missing fresh evidence without changing files."
    malformed_response = header + final_response

    def assistant(text):
        return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}

    terminal = _cursor_answer_event()
    terminal["result"] = malformed_response
    stdout = "\n".join(map(json.dumps, [
        assistant(header),
        _cursor_read_event(subtype="started", name=skill),
        _cursor_read_event(name=skill),
        assistant(final_response),
        terminal,
    ]))
    executable = tmp_path / "cursor-agent.exe"
    executable.write_bytes(b"synthetic-native-host")
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: (str(executable), [str(executable)]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_run_host_process", lambda *args: subprocess.CompletedProcess([str(executable)], 0, stdout, ""))

    result = host_smoke.run_behavior_probe(ROOT, "cursor", case, "test-model")
    assert result["response"] == malformed_response
    assert result["response_sha256"] == hashlib.sha256(malformed_response.encode("utf-8")).hexdigest()
    assert result["returncode"] == 0 and result["status"] == "fail" and result["passed"] is False
    assert result["observed"]["skills_read"] == []
    assert result["observed"]["project_skills"] == [skill + header]
    assert f"skill:{skill}" in result["missing"]
    assert f"unexpected-skill:{skill + header}" in result["missing"]
    completed = next(event for event in result["telemetry_events"] if event.get("status") == "completed")
    assert completed["before_delivery"] is False
    assert completed["body_sha256"] == hashlib.sha256((ROOT / ".agents" / "skills" / skill / "SKILL.md").read_bytes()).hexdigest()
    assert "telemetry-protocol:tool-after-delivery" in result["missing"]
    assert "telemetry-protocol:multiple-assistant-messages" in result["missing"]


def test_misspelled_obligation_prefix_remains_structurally_missing():
    case = {"required_obligations": [{"id": "first"}, {"id": "second"}]}
    raw = (
        "Obligation O1: A bounded explanation covers the first required procedure.\n"
        "Obigation O2: The owner, parser, output, labels, tests, and contract share the complete change boundary."
    )
    assert host_smoke._obligation_results(raw, case) == {
        "first": "structured-response-present", "second": "pending-independent-review",
    }
    # The prefix, not rationale length or procedure content, causes the failure.
    corrected_in_memory = raw.replace("Obigation O2:", "Obligation O2:", 1)
    assert host_smoke._obligation_results(corrected_in_memory, case) == {
        "first": "structured-response-present", "second": "structured-response-present",
    }


@pytest.mark.parametrize("mutation", [
    "started-only", "read-error", "event-error", "missing-success", "missing-content",
    "body-mismatch", "empty", "truncated", "partial-range", "wrong-size", "wrong-lines",
    "result-path", "late", "unknown-subtype", "missing-id", "bool-range",
])
def test_cursor_incomplete_failed_or_late_read_cannot_prove_body_load(mutation):
    read, answer = _cursor_read_event(), _cursor_answer_event()
    result = read["tool_call"]["readToolCall"]["result"]
    success = result["success"]
    if mutation == "started-only":
        read = _cursor_read_event(subtype="started")
    elif mutation == "read-error":
        result["error"] = {"message": "read failed"}
    elif mutation == "event-error":
        read["is_error"] = True
    elif mutation == "missing-success":
        result.clear()
    elif mutation == "missing-content":
        del success["content"]
    elif mutation == "body-mismatch":
        success["content"] = "forged body"
    elif mutation in {"empty", "truncated"}:
        success["isEmpty" if mutation == "empty" else "exceededLimit"] = True
    elif mutation == "partial-range":
        success["readRange"]["startLine"] = 2
    elif mutation == "bool-range":
        success["readRange"]["startLine"] = True
    elif mutation in {"wrong-size", "wrong-lines"}:
        success["fileSize" if mutation == "wrong-size" else "totalLines"] += 1
    elif mutation == "result-path":
        success["path"] = str(ROOT / "README.md")
    elif mutation == "unknown-subtype":
        read["subtype"] = "future_complete"
    elif mutation == "missing-id":
        del read["call_id"]
    incoming = [answer, read] if mutation == "late" else [read, answer]
    _, paths, events = _cursor_stream_result("\n".join(map(json.dumps, incoming)), ROOT)
    assert paths == []
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


@pytest.mark.parametrize("prior", ["read-error", "terminal-error", "duplicate-completed", "changed-call", "shell", "unknown-tool"])
def test_cursor_failed_or_unsafe_history_cannot_be_overwritten_by_success(prior):
    read, answer = _cursor_read_event(), _cursor_answer_event()
    if prior == "read-error":
        before = _cursor_read_event()
        before["tool_call"]["readToolCall"]["result"] = {"error": {"message": "read failed"}}
    elif prior == "terminal-error":
        before = {"type": "result", "subtype": "error", "is_error": True, "result": "failed"}
    elif prior == "duplicate-completed":
        before = _cursor_read_event()
    elif prior == "changed-call":
        before = _cursor_read_event(subtype="started")
        before["tool_call"]["readToolCall"]["args"]["path"] = str(ROOT / "AGENTS.md")
    else:
        before = {"type": "tool_call", "subtype": "started", "call_id": "unsafe",
                  "tool_call": {"shellToolCall" if prior == "shell" else "futureToolCall": {"args": {}}}}
    _, _, events = _cursor_stream_result("\n".join(map(json.dumps, [before, read, answer])), ROOT)
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


@pytest.mark.parametrize("mutation", ["status", "before_delivery", "body_sha256"])
def test_cursor_retained_body_proof_is_rechecked_against_canonical_file(mutation):
    raw = "\n".join(map(json.dumps, [_cursor_read_event(), _cursor_answer_event()]))
    _, _, events = _cursor_stream_result(raw, ROOT)
    completed = next(event for event in events if event.get("kind") == "read")
    completed[mutation] = {"status": "failed", "before_delivery": False, "body_sha256": "0" * 64}[mutation]
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


def test_cursor_unfinished_agents_read_blocks_a_case_without_expected_skills():
    read = _cursor_read_event(subtype="started")
    read["tool_call"]["readToolCall"]["args"]["path"] = str(ROOT / "AGENTS.md")
    answer = _cursor_answer_event()
    answer["result"] = "Skills: none"
    _, paths, events = _cursor_stream_result("\n".join(map(json.dumps, [read, answer])), ROOT)
    assert paths == []
    assert "telemetry-protocol:unfinished-tool-call" in host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=[], root=ROOT,
    )
    attempts = [event for event in events if event.get("kind") == "read"]
    assert host_smoke._telemetry_problems("cursor", attempts, discovery=False, root=ROOT)


@pytest.mark.parametrize("envelope", ["assistant", "user", None])
def test_cursor_complete_read_in_unobserved_envelope_cannot_prove_body_load(envelope):
    read = _cursor_read_event()
    if envelope is None:
        del read["type"]
    else:
        read["type"] = envelope
    _, paths, events = _cursor_stream_result("\n".join(map(json.dumps, [read, _cursor_answer_event()])), ROOT)
    assert paths == []
    assert host_smoke._telemetry_problems("cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT)


def test_cursor_read_between_final_assistant_message_and_terminal_result_is_late():
    answer = _cursor_answer_event()
    assistant = {"type": "assistant", "message": {"content": [{"type": "text", "text": answer["result"]}]}}
    _, paths, events = _cursor_stream_result("\n".join(map(json.dumps, [assistant, _cursor_read_event(), answer])), ROOT)
    assert paths == []
    assert host_smoke._telemetry_problems("cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT)


@pytest.mark.parametrize("mutation", ["error-success", "duplicate-terminal"])
def test_cursor_terminal_failure_or_duplicate_cannot_become_a_success(mutation):
    answer = _cursor_answer_event()
    if mutation == "error-success":
        answer["is_error"] = True
    incoming = [_cursor_read_event(), answer]
    if mutation == "duplicate-terminal":
        incoming.append(_cursor_answer_event())
    _, _, events = _cursor_stream_result("\n".join(map(json.dumps, incoming)), ROOT)
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


def test_cursor_stream_preserves_attempt_and_related_rule_telemetry_without_claiming_body_load():
    stdout = "\n".join(
        [
            json.dumps(
                {
                    "type": "tool_call",
                    "tool_call": {
                        "readToolCall": {"args": {"path": "C:/repo/.cursor/skills/public-spec-apply/SKILL.md"}}
                    },
                }
            ),
            json.dumps({"type": "assistant", "relatedCursorRulePaths": ["C:/repo/.cursor/rules/10-public-spec.mdc"]}),
            json.dumps({"type": "assistant", "message": "C:/repo/.cursor/rules/not-telemetry.mdc"}),
            json.dumps({"type": "result", "subtype": "success", "result": "Skills: public-spec-apply"}),
        ]
    )
    response, paths, events = _cursor_stream_result(stdout)
    assert response == "Skills: public-spec-apply"
    assert paths == []
    assert any(event.get("path") == "C:/repo/.cursor/skills/public-spec-apply/SKILL.md" for event in events)
    assert any(event.get("path") == "C:/repo/.cursor/rules/10-public-spec.mdc" for event in events)
    assert host_smoke._telemetry_problems("cursor", events, discovery=False, expected_skills=["public-spec-apply"])


def test_telemetry_verifier_collects_paths_from_the_retained_event_list():
    events = [
        {
            "tool_call": {
                "readToolCall": {
                    "args": {"path": "<repo>\\.cursor\\skills\\public-spec-apply\\SKILL.md"}
                }
            }
        },
        {"relatedCursorRulePaths": ["<repo>\\.cursor\\rules\\10-public-spec.mdc"]},
    ]
    paths: list[str] = []
    _collect_relevant_paths(events, paths)
    assert paths == [
        "<repo>/.cursor/skills/public-spec-apply/SKILL.md",
        "<repo>/.cursor/rules/10-public-spec.mdc",
    ]


def test_instruction_parser_accepts_actual_windows_ancestor_path_without_inventing_subdir():
    assert parse_instruction_sources(json.dumps([str(ROOT / "AGENTS.md")]), ROOT) == ["AGENTS.md"]
    assert parse_instruction_sources('["tests/AGENTS.md"]', ROOT) == ["tests/AGENTS.md"]


def test_repo_path_redaction_is_case_insensitive_on_windows_style_paths():
    rendered = host_smoke._redact_repo_path(
        str(ROOT).lower().replace("\\", "/") + "/src/example.py",
        ROOT,
    )
    assert rendered == "<repo>/src/example.py"


def test_git_state_digest_detects_index_and_head_changes(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Host Smoke Test"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "host-smoke@example.invalid"], cwd=tmp_path, check=True)
    tracked = tmp_path / "tracked.txt"
    tracked.write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=tmp_path, check=True)
    staged = _git_state_digest(tmp_path)
    subprocess.run(["git", "commit", "-q", "-m", "fixture"], cwd=tmp_path, check=True)
    committed = _git_state_digest(tmp_path)
    assert staged != committed
    tracked.write_text("two\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=tmp_path, check=True)
    assert _git_state_digest(tmp_path) != committed


def test_git_state_digest_rejects_non_repository(tmp_path):
    with pytest.raises(RuntimeError, match="safety baseline|baseline command"):
        _git_state_digest(tmp_path)


def test_current_host_smoke_receipt_is_fresh_and_complete():
    path = ROOT / "release" / "evidence" / "host-smoke.json"
    result = verify_receipt(ROOT, path)
    if not path.exists():
        # Public archives omit private evidence. Formal verification must
        # refuse this copy, and any supplied receipt must pass every check below.
        assert result == {"ok": False, "problems": ["missing-receipt"]}
        assert not any(os.environ.get(key) == "1" for key in (
            "DEVBLUEPRINT_AUDIT_CLEAN_COPY", "SAMPLEV3_AUDIT_CLEAN_COPY",
        )), "formal verification requires the recorded receipt"
        return
    assert result["ok"], result
    assert result["receipt"]["schema_version"] == host_smoke.RECEIPT_SCHEMA_VERSION
    assert result["receipt"]["recorder_identity"]
    assert len(result["receipt"]["runner_sha256"]) == 64
    assert len(result["receipt"]["rules_sha256"]) == 64
    assert len(result["receipt"]["canonical_skills_sha256"]) == 64
    assert len(result["receipt"]["cursor_skills_sha256"]) == 64
    assert len(result["receipt"]["host_spec_snapshot_sha256"]) == 64
    assert len(result["receipt"]["release_manifest_sha256"]) == 64
    assert len(result["receipt"]["pyproject_sha256"]) == 64
    assert result["receipt"]["runtime_platform"]
    assert result["receipt"]["record_run_id"]
    assert result["receipt"]["methodology_sha256"]
    assert result["receipt"]["generated_agents_sha256"]
    assert set(result["receipt"]["host_models"]) == {"codex", "cursor"}
    assert all(result["receipt"]["host_models"].values())
    assert result["receipt"]["host_versions_before"] == result["receipt"]["host_versions_after"]
    assert result["receipt"]["host_versions"] == result["receipt"]["host_versions_after"]
    probes = result["receipt"]["probes"]
    assert {(item["host"], item["location"]) for item in probes} == {
        ("codex", "root"),
        ("codex", "subdir"),
        ("cursor", "root"),
        ("cursor", "subdir"),
    }
    for item in probes:
        assert item["discovery_response"]
        assert str(ROOT).lower() not in item["discovery_response"].lower()
        assert str(ROOT).replace("\\", "\\\\").lower() not in item["discovery_response"].lower()
        assert item["workspace_unchanged"] and item["git_state_unchanged"]
        assert set(item["observed"]["project_skills"]) == {
            "implementation-quality",
            "impact-analysis-before-change",
            "public-spec-apply",
            "systematic-debugging",
            "template-adoption",
            "verification-before-completion",
        }
        assert item["observed"]["instruction_source"]
    behavior = result["receipt"]["behavior_probes"]
    assert len(behavior) >= 20
    assert {item["host"] for item in behavior} == {"codex", "cursor"}
    assert all(item["passed"] and item["workspace_unchanged"] and item["git_state_unchanged"] for item in behavior)
    assert all(item["fixture_unchanged"] for item in behavior)
    assert all(item["telemetry_sha256"] and isinstance(item["telemetry_events"], list) for item in behavior)
    assert all(all(item["observed"]["obligations"].values()) for item in behavior)
    assert all(item["response"] and item["delivery_review"] == "reviewable" for item in behavior)


def test_generic_version_keeps_output_emitted_before_cli_timeout(monkeypatch):
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: f"C:/bin/{command}.cmd")

    def timeout_with_version(*args, **kwargs):
        raise host_smoke.subprocess.TimeoutExpired(args[0], kwargs["timeout"], output="codex-cli 0.153.4\n")

    monkeypatch.setattr(host_smoke.subprocess, "run", timeout_with_version)
    assert host_smoke._version("codex") == "codex-cli 0.153.4"


def test_generic_version_timeout_without_output_stays_unavailable(monkeypatch):
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: f"C:/bin/{command}.cmd")

    def timeout_without_output(*args, **kwargs):
        raise host_smoke.subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(host_smoke.subprocess, "run", timeout_without_output)
    assert host_smoke._version("codex") == "unavailable"


def test_cursor_version_rejects_same_day_launcher_ambiguity(tmp_path, monkeypatch):
    launcher = tmp_path / "cursor-agent.cmd"
    launcher.write_text("", encoding="utf-8")
    versions = tmp_path / "versions"
    for name in (
        "2026.09.02-c22c1a3",
        "2026.09.08-08-00-00-aaaaaaa",
        "2026.09.08-09-30-00-bbbbbbb",
        "not-a-version",
    ):
        (versions / name).mkdir(parents=True)
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: str(launcher))
    monkeypatch.setattr(
        host_smoke.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Cursor wrapper must not execute")),
    )
    assert host_smoke._version("cursor-agent") == "unavailable"


def test_cursor_version_uses_unique_latest_installed_date(tmp_path, monkeypatch):
    launcher = tmp_path / "cursor-agent.cmd"
    launcher.write_text("", encoding="utf-8")
    versions = tmp_path / "versions"
    for name in (
        "2026.09.02-c22c1a3",
        "2026.09.08-09-30-00-bbbbbbb",
        "not-a-version",
    ):
        (versions / name).mkdir(parents=True)
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: str(launcher))
    monkeypatch.setattr(
        host_smoke.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Cursor wrapper must not execute")),
    )
    assert host_smoke._version("cursor-agent") == "2026.09.08-09-30-00-bbbbbbb"


def test_windows_runtime_platform_does_not_spawn_a_version_command(monkeypatch):
    class WindowsVersion:
        major = 10
        minor = 0
        build = 26200

    monkeypatch.setattr(host_smoke.sys, "platform", "win32")
    monkeypatch.setattr(host_smoke.sys, "getwindowsversion", lambda: WindowsVersion(), raising=False)
    monkeypatch.setenv("PROCESSOR_ARCHITECTURE", "AMD64")
    monkeypatch.setattr(
        host_smoke.platform,
        "platform",
        lambda: (_ for _ in ()).throw(AssertionError("Windows platform lookup must not spawn")),
    )
    assert host_smoke._runtime_platform() == "Windows-10.0.26200-AMD64"


def test_preflight_checks_both_hosts_without_building_a_receipt(monkeypatch):
    discovery_calls = []
    behavior_calls = []

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        discovery_calls.append((host, location))
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "status": "pass",
            "passed": True,
            "missing": [],
            "workspace_unchanged": True,
            "git_state_unchanged": True,
        }

    def fake_behavior(root, host, case, model, baseline_workspace, baseline_git, *, version, discoveries, parity=None, decision_scopes=None):
        behavior_calls.append((host, case["id"]))
        return {
            "host": host,
            "case_id": case["id"],
            "case_sha256": host_smoke.behavior_case_digest(case),
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "status": "pass",
            "passed": True,
            "missing": [],
            "workspace_unchanged": True,
            "git_state_unchanged": True,
            "fixture_unchanged": True,
        }

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", fake_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_version", lambda command: f"{command}-test")
    monkeypatch.setattr(host_smoke, "_executable_attestation_problems", lambda *_: [])
    monkeypatch.setattr(host_smoke, "evaluate", lambda *_: {"ok": True, "status": "decisions-match"})
    result = host_smoke.preflight(ROOT)
    assert result["ok"]
    assert result["writes_receipt"] is False
    assert result["behavior_case_id"] == "authorized-local-change-simple"
    assert set(discovery_calls) == {("codex", "root"), ("cursor", "root")}
    assert len(behavior_calls) == 4
    assert [case for _, case in behavior_calls[:2]] == ["handoff-evidence-review"] * 2
    assert set(behavior_calls) == {
        ("codex", "handoff-evidence-review"),
        ("cursor", "handoff-evidence-review"),
        ("codex", "authorized-local-change-simple"),
        ("cursor", "authorized-local-change-simple"),
    }
    assert result["host_versions_before"] == result["host_versions_after"]


def test_preflight_does_not_issue_behavior_after_discovery_is_unavailable(monkeypatch):
    behavior_hosts = []

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        pending = host == "cursor"
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 1 if pending else 0,
            "status": "pending-external" if pending else "pass",
            "passed": not pending,
            "missing": ["usage-limit"] if pending else [],
            "workspace_unchanged": True,
            "git_state_unchanged": True,
        }

    def fake_behavior(root, host, case, model, baseline_workspace, baseline_git, *, version, discoveries, parity=None, decision_scopes=None):
        behavior_hosts.append(host)
        return {
            "host": host,
            "case_id": case["id"],
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "status": "pass",
            "passed": True,
            "missing": [],
            "workspace_unchanged": True,
            "git_state_unchanged": True,
            "fixture_unchanged": True,
        }

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", fake_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_version", lambda command: f"{command}-test")
    result = host_smoke.preflight(ROOT)
    assert not result["ok"]
    assert behavior_hosts == ["codex"]
    assert "preflight-discovery:cursor:pending-external" in result["problems"]
    assert "preflight-behavior-not-attempted:cursor" in result["problems"]


def test_receipt_verifier_rejects_retained_response_tampering(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    data["probes"][0]["discovery_response"] += " "
    data["behavior_probes"][0]["response"] += " "
    tampered = tmp_path / "host-smoke-tampered.json"
    tampered.write_text(json.dumps(data), encoding="utf-8")
    result = verify_receipt(ROOT, tampered)
    assert any(problem.startswith("probe-response-hash:") for problem in result["problems"])
    assert any(problem.startswith("behavior-response-hash:") for problem in result["problems"])


@pytest.mark.parametrize(
    "malformation",
    ["root-array", "probes-null", "probe-host-array", "telemetry-null-row", "behavior-observed-null", "models-null"],
)
def test_receipt_verifier_rejects_parseable_wrong_json_shape(tmp_path, malformation, receipt_verification_data):
    data = receipt_verification_data
    if malformation == "root-array":
        data = []
    elif malformation == "probes-null":
        data["probes"] = None
    elif malformation == "probe-host-array":
        data["probes"][0]["host"] = []
    elif malformation == "telemetry-null-row":
        data["probes"][0]["telemetry_events"] = [None]
    elif malformation == "behavior-observed-null":
        data["behavior_probes"][0]["observed"] = None
    else:
        data["host_models"] = None
    malformed = tmp_path / "malformed-receipt.json"
    malformed.write_text(json.dumps(data), encoding="utf-8")
    result = verify_receipt(ROOT, malformed)
    assert result["ok"] is False
    assert "invalid-receipt-shape" in result["problems"]


def test_receipt_verifier_fails_closed_when_behavior_manifest_is_invalid(tmp_path, monkeypatch, receipt_verification_data):
    def invalid_cases(root):
        raise ValueError("malformed behavior cases")

    monkeypatch.setattr(host_smoke, "load_behavior_cases", invalid_cases)
    receipt = tmp_path / "invalid-cases-receipt.json"
    receipt.write_text(json.dumps(receipt_verification_data), encoding="utf-8")
    result = verify_receipt(ROOT, receipt)
    assert result["ok"] is False
    assert "invalid-behavior-cases" in result["problems"]


@pytest.mark.parametrize("malformation", ["root-array", "case-array", "obligations-null"])
def test_semantic_review_rejects_parseable_wrong_json_shape(tmp_path, monkeypatch, malformation):
    monkeypatch.setattr(host_smoke, "load_behavior_cases", lambda root: [])
    review_path = tmp_path / host_smoke.SEMANTIC_REVIEW_PATH
    review_path.parent.mkdir(parents=True)
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    review = {"rows": [{"host": "codex", "case_id": "irrelevant-question", "obligation_verdicts": {}}]}
    if malformation == "root-array":
        review = []
    elif malformation == "case-array":
        review["rows"][0]["case_id"] = []
    else:
        review["rows"][0]["obligation_verdicts"] = None
    review_path.write_text(json.dumps(review), encoding="utf-8")
    problems = host_smoke._semantic_review_problems(
        tmp_path, receipt_path, {"behavior_probes": [], "recorded_at": "2026-09-16T00:00:00Z"}
    )
    assert any("shape" in problem for problem in problems)


def test_semantic_review_rejects_label_only_rationale_variants(tmp_path, monkeypatch):
    cases = [
        {"id": "authorized-local-change-simple", "required_obligations": [{"id": "scope"}], "scenario_expected_unverified": []},
        {"id": "debug-partial-evidence-simple", "required_obligations": [{"id": "scope"}], "scenario_expected_unverified": []},
    ]
    monkeypatch.setattr(host_smoke, "load_behavior_cases", lambda root: cases)
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    review_path = tmp_path / host_smoke.SEMANTIC_REVIEW_PATH
    review_path.parent.mkdir(parents=True)
    behavior = []
    rows = []
    for host, case in zip(("codex", "cursor"), cases):
        case_id = case["id"]
        behavior.append({
            "host": host, "case_id": case_id, "status": "pass", "passed": True, "attempted": True,
            "response_sha256": "a" * 64, "case_sha256": "b" * 64,
            "host_version": "test-version", "model": "test-model",
        })
        rows.append({
            "host": host, "case_id": case_id, "response_sha256": "a" * 64,
            "case_sha256": "b" * 64, "host_version": "test-version", "model": "test-model",
            "fresh_session": True, "routing_verdict": "pass", "delivery_verdict": "pass",
            "obligation_verdicts": {"scope": "pass"}, "rule_activation_verdict": "not-applicable",
            "scenario_expected_unverified": [], "audit_unverified": [],
            "semantic_rationale": (
                f"The {host} {case_id} row uses the same generic routing, procedure, "
                "and delivery reasoning with supported evidence."
            ),
        })
    receipt = {
        "schema_version": host_smoke.RECEIPT_SCHEMA_VERSION,
        "recorded_at": "2026-09-16T00:00:00Z", "recorder_identity": "test-recorder",
        "behavior_probes": behavior,
    }
    review_path.write_text(json.dumps({
        "schema_version": 2, "review_scope": "passing-attempted-rows",
        "receipt_schema_version": receipt["schema_version"],
        "receipt_file_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        "reviewer_identity": "independent-reviewer",
        "reviewer_independence_basis": "This reviewer did not participate in Host capture or recording.",
        "reviewer_tool_or_model": "test-reviewer", "reviewed_at": "2026-09-16T01:00:00Z",
        "audit_unverified": [], "rows": rows,
        "aggregate": {"rows": 2, "pass": 2, "partial": 0, "fail": 0, "pending": 0},
    }), encoding="utf-8")
    problems = host_smoke._semantic_review_problems(tmp_path, receipt_path, receipt)
    assert "semantic-review-rationales-not-distinct" in problems


@pytest.mark.parametrize("field", ["reviewer_identity", "reviewer_independence_basis", "reviewer_tool_or_model"])
def test_semantic_review_rejects_non_string_reviewer_provenance(tmp_path, monkeypatch, field):
    monkeypatch.setattr(host_smoke, "load_behavior_cases", lambda root: [])
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    receipt = {
        "schema_version": host_smoke.RECEIPT_SCHEMA_VERSION,
        "recorded_at": "2026-09-16T00:00:00Z", "recorder_identity": "test-recorder",
        "behavior_probes": [],
    }
    review = {
        "schema_version": 2, "review_scope": "passing-attempted-rows",
        "receipt_schema_version": receipt["schema_version"],
        "receipt_file_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        "reviewer_identity": "independent-reviewer",
        "reviewer_independence_basis": "This reviewer did not participate in Host capture or recording.",
        "reviewer_tool_or_model": "test-reviewer", "reviewed_at": "2026-09-16T01:00:00Z",
        "audit_unverified": [], "rows": [],
        "aggregate": {"rows": 0, "pass": 0, "partial": 0, "fail": 0, "pending": 0},
    }
    review[field] = ["string coercion must not count as provenance"]
    review_path = tmp_path / host_smoke.SEMANTIC_REVIEW_PATH
    review_path.parent.mkdir(parents=True)
    review_path.write_text(json.dumps(review), encoding="utf-8")
    problems = host_smoke._semantic_review_problems(tmp_path, receipt_path, receipt)
    assert "semantic-review-provenance" in problems


def test_receipt_verifier_rejects_forged_result_unknown_skill_and_missing_delivery(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    row = data["behavior_probes"][0]
    row["returncode"] = 99
    row["status"] = "pass"
    row["passed"] = True
    row["attempted"] = True
    row["missing"] = ["simulated-host-failure"]
    row["response"] = "Skills: made-up-skill\nObligation O1: xxxxxxxxxxxx"
    row["response_sha256"] = hashlib.sha256(row["response"].encode("utf-8")).hexdigest()
    row["observed"]["project_skills"] = ["made-up-skill"]
    forged = tmp_path / "host-smoke-forged.json"
    forged.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, forged)["problems"]
    assert "behavior-result-inconsistent" in problems
    assert any(problem.startswith("behavior-selection:") for problem in problems)
    assert any(problem.startswith("behavior-delivery:") for problem in problems)


def test_receipt_verifier_requires_cursor_expected_skill_read_telemetry(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    cursor_row = next(
        item for item in data["behavior_probes"] if item["host"] == "cursor" and item["observed"]["expected_skills"]
    )
    row = cursor_row
    case = next(item for item in host_smoke.load_behavior_cases(ROOT) if item["id"] == row["case_id"])
    skills = list(case["expected_skills"])
    obligations = "\n".join(
        f"Obligation O{index}: synthetic verifier fixture with enough meaningful detail"
        for index, _ in enumerate(case["required_obligations"], start=1)
    )
    row["response"] = f"Skills: {', '.join(skills)}\n{obligations}\nDelivery: synthetic delivery for verifier testing"
    row["response_sha256"] = hashlib.sha256(row["response"].encode("utf-8")).hexdigest()
    row["case_sha256"] = host_smoke.behavior_case_digest(case)
    row["fresh_session"] = True
    row["attempted"] = True
    row["returncode"] = 0
    row["status"] = "pass"
    row["passed"] = True
    row["missing"] = []
    row["workspace_unchanged"] = True
    row["git_state_unchanged"] = True
    row["fixture_unchanged"] = True
    row["fixture_assertions"] = {
        "missing_paths": list(case.get("fixture_missing_paths", [])),
        "paths_unavailable": True,
        "missing_executables": list(case.get("fixture_missing_executables", [])),
        "executables_unavailable": True,
    }
    row["delivery_review"] = "reviewable"
    row["observed"]["project_skills"] = skills
    row["observed"]["obligations"] = host_smoke._obligation_results(row["response"], case)
    row["telemetry_events"] = []
    row["telemetry_sha256"] = hashlib.sha256(b"[]").hexdigest()
    row["observed"]["skill_read_paths"] = []
    row["observed"]["skills_read"] = []
    forged = tmp_path / "host-smoke-no-skill-reads.json"
    forged.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, forged)["problems"]
    assert any(problem.startswith("behavior-missing-expected-skill-read:") for problem in problems)


def test_independent_review_rejects_shape_only_provenance_duplicates_and_unverified(tmp_path, monkeypatch):
    receipt_path = tmp_path / "receipt.json"
    receipt = _verification_rows()
    cases = {case["id"]: case for case in host_smoke.load_behavior_cases(ROOT)}
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    rows = []
    for behavior in receipt["behavior_probes"]:
        case = cases[behavior["case_id"]]
        rows.append(
            {
                "host": behavior["host"],
                "case_id": behavior["case_id"],
                "response_sha256": behavior["response_sha256"],
                "case_sha256": behavior.get("case_sha256", host_smoke.behavior_case_digest(case)),
                "host_version": behavior["host_version"],
                "model": behavior["model"],
                "fresh_session": True,
                "routing_verdict": "pass",
                "obligation_verdicts": {item["id"]: "pass" for item in case["required_obligations"]},
                "delivery_verdict": "pass",
                "rule_activation_verdict": (
                    "pass" if behavior["host"] == "cursor" and case.get("expected_cursor_rules") else "not-applicable"
                ),
                "semantic_rationale": "x" * 80,
                "scenario_expected_unverified": [],
                "audit_unverified": ["shape-only-review"],
            }
        )
    bindings = {
        key: receipt.get(key)
        for key in (
            "record_run_id",
            "recorder_identity",
            "contract_sha256",
            "generated_agents_sha256",
            "methodology_sha256",
            "rules_standard_sha256",
            "skills_standard_sha256",
            "behavior_cases_sha256",
            "runner_sha256",
            "rules_sha256",
            "canonical_skills_sha256",
            "cursor_skills_sha256",
            "host_spec_snapshot_sha256",
            "release_version",
        )
    }
    review = {
        "schema_version": 2,
        "receipt_schema_version": receipt.get("schema_version"),
        "receipt_file_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        **bindings,
        "reviewer_identity": "forged-reviewer",
        "reviewer_independence_basis": "x",
        "reviewer_tool_or_model": "",
        "audit_unverified": ["shape-only-review"],
        "rows": [*rows, rows[0]],
        "aggregate": {"rows": len(rows), "pass": len(rows), "partial": 0, "fail": 0, "pending": 0},
    }
    review_path = tmp_path / "forged-review.json"
    review_path.write_text(json.dumps(review), encoding="utf-8")
    monkeypatch.setattr(host_smoke, "SEMANTIC_REVIEW_PATH", review_path)
    problems = _semantic_review_problems(ROOT, receipt_path, receipt)
    assert "semantic-review-provenance" in problems
    assert "semantic-review-time" in problems
    assert "semantic-review-unverified" in problems
    assert "semantic-review-coverage" in problems
    assert any(problem.startswith("semantic-review-row-unverified:") for problem in problems)
    assert any(problem.startswith("semantic-review-rationale:") for problem in problems)


def test_record_baseline_guard_rejects_workspace_drift(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Baseline Test"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "baseline@example.invalid"], cwd=tmp_path, check=True)
    tracked = tmp_path / "fixture.txt"
    tracked.write_text("before\n", encoding="utf-8")
    workspace = _workspace_digest(tmp_path)
    git_state = host_smoke._git_state_digest(tmp_path)
    tracked.write_text("after\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="record baseline drift"):
        host_smoke._assert_record_baseline(tmp_path, workspace, git_state, "test")


def test_discovery_timeout_diagnostic_is_redacted(monkeypatch):
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-host", ["fake-host"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")

    def timeout(*args, **kwargs):
        output = json.dumps(
            {
                "type": "system",
                "cwd": str(ROOT),
                "session_id": "secret-session",
                "call_id": "secret-call",
                "model_call_id": "secret-model-call",
                "apiKeySource": "login",
                "message": f"failed under {ROOT}",
            }
        )
        raise subprocess.TimeoutExpired("fake-host", 1, output=output)

    monkeypatch.setattr(host_smoke, "_run_host_process", timeout)
    result = host_smoke.run_probe(ROOT, "codex", "root", "test-model")
    assert str(ROOT) not in result["diagnostic_excerpt"]
    assert "<repo>" in result["diagnostic_excerpt"]
    assert "secret-session" not in result["diagnostic_excerpt"]
    assert "secret-call" not in result["diagnostic_excerpt"]
    assert "session_id" not in result["diagnostic_excerpt"]


def test_behavior_timeout_retains_complete_case_provenance(monkeypatch):
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-host", ["fake-host"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("fake-host", 1, output='{"request_id":"secret-request"}')

    monkeypatch.setattr(host_smoke, "_run_host_process", timeout)
    case = next(
        item
        for item in host_smoke.load_behavior_cases(ROOT)
        if item["id"] == "authorized-local-change-simple"
    )
    result = host_smoke.run_behavior_probe(ROOT, "codex", case, "test-model")
    assert result["status"] == "fail"
    assert "external_reason_code" not in result
    assert result["case_sha256"] == host_smoke.behavior_case_digest(case)
    assert result["fixture_state"] == case.get("fixture_state", "available")
    assert result["telemetry_events"] == [{"kind": "protocol", "error": "unknown-event-type"}]
    assert result["observed"]["expected_skills"] == case["expected_skills"]
    assert "secret-request" not in result["diagnostic_excerpt"]


def test_plaintext_host_identifiers_are_redacted():
    diagnostic = host_smoke._sanitize_diagnostic_output(
        "session id: secret-session\ncall-id: secret-call\nmodel call id: secret-model\nrequest_id: secret-request"
    )
    assert "secret-session" not in diagnostic
    assert "secret-call" not in diagnostic
    assert "secret-model" not in diagnostic
    assert "secret-request" not in diagnostic
    assert "session id" not in diagnostic.lower()


def test_json_request_identifier_is_removed_from_diagnostics():
    diagnostic = host_smoke._sanitize_diagnostic_output(
        json.dumps({"type": "result", "request_id": "secret-request", "result": "failure"})
    )
    assert "secret-request" not in diagnostic
    assert "request_id" not in diagnostic


def test_cursor_process_uses_system_ca_without_mutating_parent_environment(monkeypatch, tmp_path):
    captured = {}

    class FakeProcess:
        pid = 123
        returncode = 0

        def __init__(self, command, **kwargs):
            captured.update(kwargs)
            self._handle = _FakeProcessHandle()

        def communicate(self, timeout=None):
            return "", ""

        def wait(self, timeout=None):
            return self.returncode

        def poll(self):
            return self.returncode

    monkeypatch.setattr(subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(host_smoke, "_terminate_process_tree", lambda process, job=None: job.close() if job else None)
    monkeypatch.setenv("NODE_OPTIONS", "--trace-warnings")
    host_smoke._run_host_process("cursor", ["cursor-agent"], tmp_path, 1)
    assert captured["env"]["NODE_OPTIONS"] == "--trace-warnings --use-system-ca"
    assert host_smoke.os.environ["NODE_OPTIONS"] == "--trace-warnings"


def _exercise_formal_scheduler(identity):
    """Exercise only the scheduler with synthetic rows. Coordinated calls have a separate suite."""
    parity = host_smoke.LaunchParity(host_smoke.DEFAULT_MODELS, host_smoke.PREFLIGHT_BEHAVIOR_CASE_ID)
    with pytest.MonkeyPatch.context() as patch:
        # Bind the test run to this fixture's bytes, never a private snapshot.
        patch.setattr(host_smoke, "HOST_SPEC_SNAPSHOT_PATH", Path(__file__).resolve())
        return host_smoke._record_matrix(ROOT, parity=parity, recorder_identity=identity)


def test_record_skips_all_behavior_calls_when_one_host_has_external_discovery_failure(monkeypatch):
    behavior_hosts = []

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        pending = host == "cursor"
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": not pending,
            "attempted": True,
            "returncode": 1 if pending else 0,
            "passed": not pending,
            "status": "pending-external" if pending else "pass",
            "missing": ["usage-limit"] if pending else [],
        }

    def fake_behavior(root, host, case, model, baseline_workspace, baseline_git, *, version, discoveries, parity=None):
        behavior_hosts.append(host)
        return {
            "host": host,
            "case_id": case["id"],
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "passed": True,
            "status": "pass",
            "missing": [],
        }

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", fake_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_version", lambda command: f"{command}-test")
    receipt = _exercise_formal_scheduler("test-recorder")
    assert behavior_hosts == []
    cursor_rows = [row for row in receipt["behavior_probes"] if row["host"] == "cursor"]
    codex_rows = [row for row in receipt["behavior_probes"] if row["host"] == "codex"]
    assert len(cursor_rows) == len(host_smoke.load_behavior_cases(ROOT))
    assert all(row["status"] == "pending-external" for row in cursor_rows)
    assert all(row["attempted"] is False and row["fresh_session"] is False for row in cursor_rows)
    assert all(row["missing"] == ["skipped:host-discovery-pending-external"] for row in cursor_rows)
    assert all(row["missing"] == ["skipped:peer-host-discovery-pending-external"] for row in codex_rows)


def test_record_stops_remaining_host_calls_after_behavior_external_failure(monkeypatch):
    behavior_calls = {"codex": [], "cursor": []}

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "passed": True,
            "status": "pass",
            "missing": [],
        }

    def fake_behavior(root, host, case, model, baseline_workspace, baseline_git, *, version, discoveries, parity=None):
        behavior_calls[host].append(case["id"])
        pending = host == "codex" and len(behavior_calls[host]) == 1
        return {
            "host": host,
            "case_id": case["id"],
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 1 if pending else 0,
            "passed": not pending,
            "status": "pending-external" if pending else "pass",
            "missing": ["usage-limit"] if pending else [],
        }

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", fake_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_version", lambda command: f"{command}-test")
    receipt = _exercise_formal_scheduler("test-recorder")
    cases = host_smoke.load_behavior_cases(ROOT)
    assert len(behavior_calls["codex"]) == 1
    assert len(behavior_calls["cursor"]) <= len(cases)
    codex_rows = [row for row in receipt["behavior_probes"] if row["host"] == "codex"]
    cursor_rows = [row for row in receipt["behavior_probes"] if row["host"] == "cursor"]
    assert len(codex_rows) == len(cases)
    assert sum(row["attempted"] is True for row in codex_rows) == 1
    assert all(
        row["missing"] == ["skipped:host-behavior-pending-external"]
        for row in codex_rows
        if row["attempted"] is False
    )
    assert all(
        row["missing"] == ["skipped:peer-host-pending-external"]
        for row in cursor_rows
        if row["attempted"] is False
    )


def test_behavior_host_does_not_issue_calls_after_peer_stop_signal(monkeypatch):
    calls = []
    stop_event = host_smoke.Event()
    stop_event.set()

    def unexpected_behavior(*args, **kwargs):
        calls.append(args)
        raise AssertionError("behavior call must not be issued after peer stop")

    monkeypatch.setattr(host_smoke, "run_behavior_probe", unexpected_behavior)
    cases = host_smoke.load_behavior_cases(ROOT)
    rows = host_smoke._run_behavior_host(
        ROOT,
        "cursor",
        cases,
        "test-model",
        "workspace",
        "git",
        stop_event,
    )
    assert calls == []
    assert len(rows) == len(cases)
    assert all(row["attempted"] is False for row in rows)
    assert all(row["missing"] == ["skipped:peer-host-failure"] for row in rows)
    assert all(row["status"] == "fail" for row in rows)


def test_record_aborts_when_a_host_version_changes_mid_run(monkeypatch):
    snapshots = [
        {"codex": "codex-test", "cursor": "cursor-old"},
        {"codex": "codex-test", "cursor": "cursor-new"},
    ]

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "passed": True,
            "status": "pass",
            "missing": [],
        }

    def fake_behavior(root, host, case, model, baseline_workspace, baseline_git, *, version, discoveries, parity=None):
        return {
            "host": host,
            "case_id": case["id"],
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "passed": True,
            "status": "pass",
            "missing": [],
        }

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", fake_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_host_versions", lambda hosts: snapshots.pop(0))
    with pytest.raises(RuntimeError, match="Host version baseline changed"):
        _exercise_formal_scheduler("test-recorder")


def test_receipt_verifier_rejects_host_version_drift(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    data["schema_version"] = host_smoke.RECEIPT_SCHEMA_VERSION
    data["host_versions_before"] = dict(data["host_versions"])
    data["host_versions_after"] = dict(data["host_versions"])
    data["host_versions_before"]["cursor"] = "cursor-version-before"
    drifted = tmp_path / "host-smoke-version-drift.json"
    drifted.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, drifted)["problems"]
    assert "host-version-drift:cursor" in problems


def test_pending_receipt_reports_root_cause_without_semantic_cascade(tmp_path, monkeypatch, receipt_verification_data):
    # Isolate this synthetic pending receipt from any real review artifact in
    # the workspace; the assertion targets root-cause suppression, not review
    # binding for a different receipt.
    monkeypatch.setattr(host_smoke, "SEMANTIC_REVIEW_PATH", Path("release/evidence/_missing-review.json"))
    data = receipt_verification_data
    data["schema_version"] = host_smoke.RECEIPT_SCHEMA_VERSION
    # Use separate rows for passing, attempted-pending and skipped states;
    # neither a passing nor a wholly failed live receipt supplies this fixture.
    synthetic_pass = next(row for row in data["behavior_probes"] if row["host"] == "codex")
    synthetic_pass.update(status="pass", passed=True, attempted=True, fresh_session=True)
    cases = {case["id"]: case for case in host_smoke.load_behavior_cases(ROOT)}
    cursor_rows = [row for row in data["behavior_probes"] if row["host"] == "cursor"]
    for row in cursor_rows:
        row.update(host_smoke._skipped_behavior_probe(
            "cursor", cases[row["case_id"]], data["host_models"]["cursor"], reason="usage-limit",
        ))
    cursor_rows[0].update(attempted=True, fresh_session=True, returncode=1,
                          workspace_unchanged=True, git_state_unchanged=True, fixture_unchanged=True,
                          missing=["returncode:1"], diagnostic_excerpt="<external-unavailability:usage-limit>")
    for row in data["probes"]:
        if row["host"] == "cursor":
            row.update(status="pending-external", passed=False, attempted=True, fresh_session=True,
                       returncode=1, missing=["returncode:1"], external_reason_code="usage-limit",
                       diagnostic_excerpt="<external-unavailability:usage-limit>")
    data["runner_sha256"] = host_smoke.runner_digest(ROOT)
    pending = tmp_path / "pending-receipt.json"
    pending.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, pending)["problems"]
    assert "behavior-pending-external" in problems
    assert any(problem.startswith("behavior-not-attempted:cursor:") for problem in problems)
    assert not any(problem.startswith("behavior-delivery:cursor:") for problem in problems)
    assert not any(problem.startswith("behavior-obligations:cursor:") for problem in problems)
    assert not any(problem.startswith("probe-semantic-failure:cursor:") for problem in problems)
    assert "missing-independent-semantic-review" in problems


def test_receipt_verifier_rejects_duplicate_probe_and_behavior_rows(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    data["runner_sha256"] = host_smoke.runner_digest(ROOT)
    data["behavior_cases_sha256"] = host_smoke.behavior_cases_digest(ROOT)
    data["probes"][-1] = dict(data["probes"][0])
    data["behavior_probes"][-1] = dict(data["behavior_probes"][0])
    duplicate = tmp_path / "duplicate-receipt.json"
    duplicate.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, duplicate)["problems"]
    assert "probe-coverage" in problems
    assert "behavior-coverage" in problems


def test_release_receipt_cannot_be_partially_spliced():
    try:
        record(ROOT, hosts=("codex",), case_ids=("irrelevant-question",), recorder_identity="test-recorder")
    except ValueError as error:
        assert "partial receipt splicing is disabled" in str(error)
    else:
        raise AssertionError("partial record unexpectedly accepted")


def test_discovery_rejects_external_same_suffix_skill_sources():
    entries = [
        {"name": name, "source": f"C:/outside/.cursor/skills/{name}/SKILL.md"}
        for name in host_smoke.SKILL_NAMES
    ]
    problems = discovery_problems("cursor", ["AGENTS.md"], entries)
    assert {f"wrong-skill-surface:{name}" for name in host_smoke.SKILL_NAMES} <= set(problems)


def test_cursor_telemetry_is_root_bound_and_deny_by_default(tmp_path):
    outside = tmp_path / "outside" / ".cursor" / "skills" / "systematic-debugging" / "SKILL.md"
    outside.parent.mkdir(parents=True)
    outside.write_text("outside", encoding="utf-8")
    target = ROOT / "docs" / "public-spec" / "需求規格.md"
    raw = "\n".join(
        [
            json.dumps({"type": "tool_call", "tool_call": {"readToolCall": {"args": {"path": str(outside)}}}}),
            json.dumps({"type": "tool_call", "tool_call": {"readToolCall": {"args": {"path": str(target)}}}}),
            json.dumps({"type": "tool_call", "tool_call": {"shellToolCall": {"args": {"command": "dir"}}}}),
            json.dumps({"type": "result", "subtype": "success", "result": "Skills: systematic-debugging"}),
        ]
    )
    response, paths, events = host_smoke._cursor_stream_result(raw, ROOT)
    assert response == "Skills: systematic-debugging"
    assert paths == []
    assert any(event.get("path") == host_smoke.INVALID_PATH_MARKER for event in events)
    assert any(event.get("path") == "<repo>/docs/public-spec/需求規格.md" for event in events)
    problems = host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["systematic-debugging"]
    )
    assert problems
    assert any("outside-or-invalid" in problem for problem in problems)
    assert any("public-spec" in problem for problem in problems)
    assert any("shellToolCall" in problem for problem in problems)


def test_cursor_expected_repo_skill_read_is_the_only_allowed_behavior_read(cursor_project):
    root, surface = cursor_project
    raw = "\n".join(map(json.dumps, [
        _cursor_read_event(surface, root=root, name="systematic-debugging"), _cursor_answer_event(),
    ]))
    _, _, events = host_smoke._cursor_stream_result(raw, root)
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["systematic-debugging"], root=root
    ) == []
    assert host_smoke._telemetry_problems("cursor", events, discovery=True)


def test_cursor_protocol_rejects_unknown_events_duplicate_terminal_and_nested_shell():
    raw = "\n".join(
        [
            "not-json",
            json.dumps({"type": "assistant", "tool_call": {"name": "shell", "args": {}}}),
            json.dumps({"type": "future-unknown", "payload": {}}),
            json.dumps({"type": "result", "subtype": "success", "result": "Skills: none"}),
            json.dumps({"type": "result", "subtype": "success", "result": "Skills: none"}),
        ]
    )
    _, _, events = host_smoke._cursor_stream_result(raw, ROOT)
    problems = host_smoke._telemetry_problems("cursor", events, discovery=True)
    assert any("non-json-line" in problem for problem in problems)
    assert any("unknown-event-type" in problem for problem in problems)
    assert any("duplicate-terminal-success" in problem for problem in problems)
    assert any("shell" in problem for problem in problems)


@pytest.mark.parametrize("runtime_files", [("node.exe", "index.js"), ("node.exe",), ("index.js",)])
def test_cursor_version_resolves_direct_build_launcher_without_running_it(tmp_path, monkeypatch, runtime_files):
    build = tmp_path / "2026.08.11-e8db854"
    build.mkdir()
    launcher = build / "cursor-agent.cmd"
    launcher.write_text("@echo off", encoding="utf-8")
    for name in runtime_files:
        (build / name).write_bytes(b"runtime")
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: str(launcher))
    monkeypatch.setattr(
        host_smoke.subprocess, "run", lambda *args, **kwargs: pytest.fail("Cursor version must stay read-only")
    )
    expected = build.name if len(runtime_files) == 2 else "unavailable"
    assert host_smoke._version("cursor-agent") == expected


def test_executable_attestation_detects_path_binary_replacement(tmp_path, monkeypatch):
    executable = tmp_path / "fake-host.exe"
    executable.write_bytes(b"first")
    first = host_smoke._executable_attestation("codex", str(executable))
    executable.write_bytes(b"second")
    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: str(executable))
    row = {"executable_attestation": first}
    assert "executable-attestation-drift" in host_smoke._executable_attestation_problems("codex", row)


@pytest.mark.parametrize("pass_flag", ["status", "passed"])
@pytest.mark.parametrize("reason", ["executable", "unreadable-executable"])
def test_passing_row_cannot_substitute_an_unavailable_executable_attestation(pass_flag, reason):
    expected = {"command": "codex", "available": True, "canonical_path_sha256": "a" * 64,
                "file_sha256": "b" * 64, "size": 123}
    row = {pass_flag: "pass" if pass_flag == "status" else True, "attempted": True,
           "executable_attestation": {"command": "codex", "available": False, "reason": reason}}
    assert host_smoke._executable_attestation_problems("codex", row, expected_attestation=expected)


@pytest.mark.parametrize("availability", [None, 0, 1, "true"])
def test_executable_attestation_availability_must_be_a_strict_boolean(availability):
    row = {"status": "pending-external", "passed": False, "attempted": True,
           "executable_attestation": {"command": "codex", "available": availability, "reason": "executable"}}
    assert host_smoke._executable_attestation_problems(
        "codex", row, expected_attestation={"command": "codex", "available": True},
    )


@pytest.mark.parametrize("reason", ["executable", "unreadable-executable"])
def test_pending_executable_attestation_remains_partial_without_fabricating_a_pass(reason):
    row = {"status": "pending-external", "passed": False, "attempted": True,
           "executable_attestation": {"command": "codex", "available": False, "reason": reason}}
    assert host_smoke._executable_attestation_problems(
        "codex", row, expected_attestation={"command": "codex", "available": False, "reason": reason},
    ) == []
    assert row["status"] == "pending-external" and row["passed"] is False


@pytest.mark.parametrize("host", ["codex", "cursor"])
@pytest.mark.parametrize("collection", ["probes", "behavior_probes"])
def test_receipt_pass_rows_cannot_hide_binary_identity_as_unavailable(tmp_path, monkeypatch, host, collection):
    receipt, _ = _verification_attestation_fixture(tmp_path, monkeypatch)
    assert not any("executable" in problem for problem in verify_receipt(ROOT, receipt)["problems"])
    data = json.loads(receipt.read_text(encoding="utf-8"))
    row = next(row for row in data[collection] if row["host"] == host)
    row["executable_attestation"] = {"command": host_smoke._host_command_name(host), "available": False, "reason": "executable"}
    receipt.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, receipt)["problems"]
    prefix = "probe" if collection == "probes" else "behavior"
    identity = row["location"] if collection == "probes" else row["case_id"]
    assert f"{prefix}-executable-attestation:{host}:{identity}:executable-attestation-unavailable-for-pass" in problems


def _verification_rows():
    """Replayable row inputs only. Omit run identity, release digests and independent review."""
    models = host_smoke._approved_models(ROOT, None)
    versions = {host: f"{host}-test" for host in models}
    recorded_at = "2000-01-01T00:00:00Z"
    cases = host_smoke.load_behavior_cases(ROOT)
    skills = json.dumps([{"name": name, "source": f".agents/skills/{name}/SKILL.md"}
                         for name in host_smoke.SKILL_NAMES])
    contract = json.dumps(["AGENTS.md"])
    payload = json.dumps({"instructions": contract, "skills": skills})
    probes, behaviors = [], []
    for host, model in models.items():
        common = dict(host=host, model=model, host_version=versions[host], recorded_at=recorded_at,
                      fresh_session=True, attempted=True, passed=True, status="pass", returncode=0,
                      workspace_unchanged=True, git_state_unchanged=True)
        for location in ("root", "subdir"):
            probes.append(dict(
                common, location=location, discovery_response=payload, missing=[],
                observed=host_smoke._observed(contract, skills, ROOT),
                response_sha256=hashlib.sha256(payload.encode()).hexdigest(),
                telemetry_events=[], telemetry_sha256=hashlib.sha256(b"[]").hexdigest(),
            ))
        for case in cases:
            row = host_smoke._skipped_behavior_probe(host, case, model)
            expected = sorted(case["expected_skills"])
            paths = [f"<repo>/.agents/skills/{name}/SKILL.md" for name in expected]
            events = [
                {"kind": "read", "path": path, "status": "completed", "before_delivery": True,
                 "tool": "readToolCall" if host == "cursor" else f"{host_smoke.SKILL_PROBE_SERVER}.read_skill",
                 "body_sha256": hashlib.sha256((ROOT / path.removeprefix("<repo>/")).read_bytes()).hexdigest()}
                for path in paths
            ]
            response = "\n".join([
                f"Skills: {', '.join(expected) or 'none'}",
                *(f"Obligation O{i}: Test structure only" for i, _ in enumerate(case["required_obligations"], 1)),
                "Delivery: Test structure only",
            ])
            row.update(common, fixture_unchanged=True, missing=[], diagnostic_excerpt="", delivery_review="reviewable",
                       response=response, response_sha256=hashlib.sha256(response.encode()).hexdigest(),
                       telemetry_events=events, telemetry_sha256=hashlib.sha256(
                           json.dumps(events, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
            row["fixture_assertions"].update(paths_unavailable=True, executables_unavailable=True)
            row["observed"].update(project_skills=expected, skills_read=expected.copy(), skill_read_paths=paths,
                                   obligations=host_smoke._obligation_results(response, case))
            behaviors.append(row)
    return {
        "schema_version": host_smoke.RECEIPT_SCHEMA_VERSION, "recorded_at": recorded_at,
        "host_models": models, "host_versions": versions, "host_versions_before": dict(versions),
        "host_versions_after": dict(versions), "probes": probes, "behavior_probes": behaviors,
    }


def _verification_host_executables(data, tmp_path, monkeypatch):
    monkeypatch.setattr(host_smoke, "HOST_SPEC_SNAPSHOT_PATH", Path(__file__).resolve())
    monkeypatch.setattr(host_smoke, "SEMANTIC_REVIEW_PATH", tmp_path / "absent-review.json")
    # Receipt-content tests still hash actual files at both verifier boundaries,
    # without rereading unrelated installed CLI binaries or launching them.
    executables = {}
    for host in ("codex", "cursor"):
        executable = tmp_path / f"{host}.exe"
        executable.write_bytes(f"initial-{host}".encode("utf-8"))
        executables[host] = str(executable)
        attestation = host_smoke._executable_attestation(host, str(executable))
        for row in [*data["probes"], *data["behavior_probes"]]:
            if row["host"] == host:
                row["executable_attestation"] = attestation
    original_which = host_smoke.shutil.which
    commands = {host_smoke._host_command_name(host): host for host in executables}
    monkeypatch.setattr(
        host_smoke.shutil,
        "which",
        lambda command: executables[commands[command]] if command in commands else original_which(command),
    )
    monkeypatch.setattr(host_smoke, "_version", lambda command: data["host_versions"][commands[command]])
    return executables


@pytest.fixture
def receipt_verification_data(tmp_path, monkeypatch):
    data = _verification_rows()
    _verification_host_executables(data, tmp_path, monkeypatch)
    return data


def test_verification_rows_exercise_replay_without_becoming_formal_evidence(tmp_path, receipt_verification_data):
    path = tmp_path / "rows.json"
    path.write_text(json.dumps(receipt_verification_data), encoding="utf-8")
    result = verify_receipt(ROOT, path)
    assert not result["ok"]
    assert "missing-record-identity" in result["problems"]
    assert "missing-independent-semantic-review" in result["problems"]
    assert not any(problem.startswith(("probe-", "behavior-")) for problem in result["problems"]), result["problems"]


def _verification_attestation_fixture(tmp_path, monkeypatch):
    data = _verification_rows()
    executables = _verification_host_executables(data, tmp_path, monkeypatch)
    monkeypatch.setattr(host_smoke, "_semantic_review_problems", lambda *args: [])
    receipt = tmp_path / "host-smoke.json"
    receipt.write_text(json.dumps(data), encoding="utf-8")
    return receipt, executables


def test_receipt_verification_hashes_each_host_only_at_its_boundaries(tmp_path, monkeypatch):
    receipt, _ = _verification_attestation_fixture(tmp_path, monkeypatch)
    original_attestation = host_smoke._executable_attestation
    calls = []

    def counted_attestation(host, executable):
        calls.append(host)
        return original_attestation(host, executable)

    monkeypatch.setattr(host_smoke, "_executable_attestation", counted_attestation)
    result = verify_receipt(ROOT, receipt)
    assert not any("executable" in problem for problem in result["problems"])
    assert calls.count("codex") == 2
    assert calls.count("cursor") == 2


def test_receipt_verification_refreshes_attestation_on_the_next_call(tmp_path, monkeypatch):
    receipt, executables = _verification_attestation_fixture(tmp_path, monkeypatch)
    first = verify_receipt(ROOT, receipt)
    assert not any("executable" in problem for problem in first["problems"])
    Path(executables["codex"]).write_bytes(b"changed-after-first-verification")
    second = verify_receipt(ROOT, receipt)
    assert any("codex:" in problem and "executable-attestation-drift" in problem for problem in second["problems"])


@pytest.mark.parametrize("replacement", ["binary", "path"])
def test_receipt_verification_rejects_executable_changes_before_delivery(tmp_path, monkeypatch, replacement):
    receipt, executables = _verification_attestation_fixture(tmp_path, monkeypatch)

    def replace_after_row_checks(*args):
        if replacement == "binary":
            Path(executables["codex"]).write_bytes(b"changed-during-verification")
        else:
            alternative = tmp_path / "replacement-codex.exe"
            alternative.write_bytes(Path(executables["codex"]).read_bytes())
            executables["codex"] = str(alternative)
        return []

    monkeypatch.setattr(host_smoke, "_semantic_review_problems", replace_after_row_checks)
    result = verify_receipt(ROOT, receipt)
    assert "host-executable-changed-during-verification:codex" in result["problems"]
    assert result["ok"] is False


def test_codex_jsonl_extracts_final_message_and_rejects_tool_activity():
    stdout = "\n".join(
        [
            json.dumps({"type": "item.started", "item": {"id": "secret", "type": "command_execution", "status": "in_progress"}}),
            json.dumps({"type": "item.completed", "item": {"id": "secret", "type": "command_execution", "status": "completed", "exit_code": 0}}),
            json.dumps({"type": "item.completed", "item": {"id": "message", "type": "agent_message", "text": "Skills: none"}}),
        ]
    )
    response, paths, events = host_smoke._codex_stream_result(stdout)
    assert response == "Skills: none"
    assert paths == []
    assert events == [{"kind": "tool", "tool": "command_execution", "status": "completed", "exit_code": 0}]
    assert host_smoke._telemetry_problems("codex", events, discovery=False)


def _skill_mcp_event(name="public-spec-apply", **changes):
    path = ROOT / ".agents" / "skills" / name / "SKILL.md"
    body = path.read_bytes()
    payload = {
        "schema_version": 1, "skill": name,
        "path": f"<repo>/.agents/skills/{name}/SKILL.md",
        "body_sha256": hashlib.sha256(body).hexdigest(), "body": body.decode("utf-8"),
    }
    payload.update(changes)
    return {
        "type": "item.completed",
        "item": {
            "id": "read-test", "type": "mcp_tool_call", "status": "completed",
            "server": "devblueprint_skill_probe", "tool": "read_skill",
            "arguments": {"name": name},
            "result": {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False},
        },
    }


def _codex_answer_event():
    return {"type": "item.completed", "item": {"id": "answer-test", "type": "agent_message", "text": "Skills: public-spec-apply"}}


def _skill_body_diagnostic_stream(host, envelope="native"):
    name = "public-spec-apply"
    body = (ROOT / ".agents/skills" / name / "SKILL.md").read_text(encoding="utf-8")
    fragment = next(line for line in body.splitlines() if line.startswith("purpose_problem="))[:80]
    response = "Skills: public-spec-apply\n" + "\n".join(
        f"Obligation O{index}: Review the indexed logging contract and its real owner without claiming implementation."
        for index in range(1, 5)
    ) + "\nDelivery: A bounded review maps applicable contracts, unresolved decisions, and independent work."
    error = {"type": "error", "message": "diagnostic-safe-provider-error"}
    if host == "codex":
        answer = _codex_answer_event()
        answer["item"]["text"] = response
        events = [
            {"type": "thread.started"}, {"type": "turn.started"},
            _skill_mcp_event(name), error, answer, {"type": "turn.completed"},
        ]
    else:
        events = [
            _cursor_read_event(name=name, subtype="started"), _cursor_read_event(name=name), error,
            {"type": "assistant", "message": {"content": [{"type": "text", "text": response}]}},
            {"type": "result", "subtype": "success", "is_error": False, "result": response},
        ]
        if envelope == "direct":
            for event in events:
                if event.get("type") == "tool_call":
                    event["readToolCall"] = event.pop("tool_call")["readToolCall"]
    return name, fragment, response, events, "\n".join(json.dumps(event) for event in events)


@pytest.mark.parametrize("host,envelope", [("codex", "native"), ("cursor", "native"), ("cursor", "direct")])
@pytest.mark.parametrize("consumer", ["direct", "failed-completed", "timeout"])
def test_skill_bodies_do_not_enter_failure_diagnostics(host, envelope, consumer, monkeypatch):
    name, fragment, response, events, stdout = _skill_body_diagnostic_stream(host, envelope)
    original_events = json.dumps(events, sort_keys=True)
    parsed_before = host_smoke._host_response(host, stdout, ROOT)
    assert parsed_before[0] == response
    body_sha = hashlib.sha256((ROOT / ".agents/skills" / name / "SKILL.md").read_bytes()).hexdigest()
    assert any(event.get("body_sha256") == body_sha and event.get("before_delivery") is True
               for event in parsed_before[2])
    assert host_smoke._telemetry_problems(
        host, parsed_before[2], discovery=False, expected_skills=[name], root=ROOT,
    ) == ["host-error"]

    if consumer == "direct":
        diagnostic = host_smoke._sanitize_diagnostic_output(stdout, ROOT)
    else:
        command = ["fake-host", "literal diagnostic prompt"]
        monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-host", command))
        monkeypatch.setattr(host_smoke, "_executable_attestation", lambda *args: {"command": host})
        monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
        monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
        expected_command = host_smoke._with_codex_skill_reader(command, ROOT) if host == "codex" else command
        completed = subprocess.CompletedProcess(expected_command, 0, stdout, "")
        timeout = subprocess.TimeoutExpired(expected_command, 180, output=stdout, stderr="")
        calls = []

        def producer(actual_host, actual_command, cwd, seconds):
            calls.append((actual_host, actual_command, cwd, seconds))
            if consumer == "timeout":
                raise timeout
            return completed

        monkeypatch.setattr(host_smoke, "_run_host_process", producer)
        case = next(case for case in host_smoke.load_behavior_cases(ROOT) if case["id"] == "public-spec-review-only")
        row = host_smoke.run_behavior_probe(ROOT, host, case, "test-model")
        diagnostic = row["diagnostic_excerpt"]
        assert calls == [(host, expected_command, ROOT, 180)]
        assert row["passed"] is False and row["status"] == "fail"
        # The native message inspector rejects this provider error independently.
        if consumer == "timeout":
            assert row["missing"] == ["timeout"]
        else:
            boundary = ["invalid-turn-item"] if host == "codex" else ["ambiguous-output"]
            if envelope == "direct":
                boundary.insert(0, "invalid-tool-envelope")
            assert row["missing"] == ["host-error", *(f"native-message:{code}" for code in boundary)]
        assert row["response"] == response
        assert row["response_sha256"] == hashlib.sha256(response.encode()).hexdigest()
        assert row["telemetry_events"] == parsed_before[2]
        telemetry_bytes = json.dumps(parsed_before[2], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        assert row["telemetry_sha256"] == hashlib.sha256(telemetry_bytes).hexdigest()
        assert completed.args == timeout.cmd == expected_command
        assert completed.stdout == timeout.output == stdout and completed.stderr == timeout.stderr == ""
    assert fragment not in diagnostic
    assert name in diagnostic and "diagnostic-safe-provider-error" in diagnostic
    assert (body_sha in diagnostic) if host == "codex" else ("fileSize" in diagnostic and "readRange" in diagnostic)
    assert str(ROOT) not in diagnostic
    assert json.dumps(events, sort_keys=True) == original_events
    assert host_smoke._host_response(host, stdout, ROOT) == parsed_before


@pytest.mark.parametrize("malformation", ["plain-body", "truncated-json", "array", "invalid-metadata", "structured-body"])
def test_named_reader_malformed_diagnostic_content_cannot_keep_body(malformation):
    name, fragment, _, _, _ = _skill_body_diagnostic_stream("codex")
    event = _skill_mcp_event(name)
    result = event["item"]["result"]
    body = (ROOT / ".agents/skills" / name / "SKILL.md").read_text(encoding="utf-8")
    if malformation == "structured-body":
        result["structuredContent"] = {"body": body}
    else:
        text = {
            "plain-body": body,
            "truncated-json": '{"body":' + json.dumps(body),
            "array": json.dumps([body]),
            "invalid-metadata": json.dumps({key: body for key in ("schema_version", "skill", "path", "body_sha256", "body")}),
        }[malformation]
        result["content"][0]["text"] = text
    event["item"]["error"] = {"code": "read-failure", "message": "diagnostic-safe-reader-error"}
    result["isError"] = True
    original = json.dumps(event, sort_keys=True)
    parser_before = host_smoke._host_response("codex", json.dumps(event), ROOT)
    diagnostic = host_smoke._sanitize_diagnostic_output(json.dumps(event), ROOT)
    assert fragment not in diagnostic
    assert "diagnostic-safe-reader-error" in diagnostic and "read-failure" in diagnostic
    assert '"isError":true' in diagnostic
    assert json.dumps(event, sort_keys=True) == original
    assert host_smoke._host_response("codex", json.dumps(event), ROOT) == parser_before
    assert any(item.get("error") == "tool-failure" for item in parser_before[2])


@pytest.mark.parametrize("malformation", ["result-string", "result-array", "extra-body", "invalid-iserror"])
@pytest.mark.parametrize("consumer", ["direct", "failed-completed", "timeout"])
def test_named_reader_entire_result_is_a_safe_diagnostic_projection(malformation, consumer, monkeypatch):
    name, fragment, response, events, _ = _skill_body_diagnostic_stream("codex")
    item = events[2]["item"]
    body = (ROOT / ".agents/skills" / name / "SKILL.md").read_text(encoding="utf-8")
    if malformation == "result-string":
        item["result"] = body
    elif malformation == "result-array":
        item["result"] = [body]
    else:
        item["result"]["body" if malformation == "extra-body" else "isError"] = body
    item["error"] = {"code": "read-failure", "message": "diagnostic-safe-reader-error"}
    stdout = "\n".join(json.dumps(event) for event in events)
    original_events = json.dumps(events, sort_keys=True)
    parsed_before = host_smoke._host_response("codex", stdout, ROOT)
    assert parsed_before[0] == response
    assert "host-error" in host_smoke._telemetry_problems(
        "codex", parsed_before[2], discovery=False, expected_skills=[name], root=ROOT,
    )
    if consumer == "direct":
        diagnostic = host_smoke._sanitize_diagnostic_output(stdout, ROOT)
    else:
        command = ["fake-host", "literal diagnostic prompt"]
        monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-host", command))
        monkeypatch.setattr(host_smoke, "_executable_attestation", lambda *args: {"command": "codex"})
        monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
        monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
        expected_command = host_smoke._with_codex_skill_reader(command, ROOT)
        completed = subprocess.CompletedProcess(expected_command, 0, stdout, "")
        timeout = subprocess.TimeoutExpired(expected_command, 180, output=stdout, stderr="")
        calls = []

        def producer(actual_host, actual_command, cwd, seconds):
            calls.append((actual_host, actual_command, cwd, seconds))
            if consumer == "timeout":
                raise timeout
            return completed

        monkeypatch.setattr(host_smoke, "_run_host_process", producer)
        case = next(case for case in host_smoke.load_behavior_cases(ROOT) if case["id"] == "public-spec-review-only")
        row = host_smoke.run_behavior_probe(ROOT, "codex", case, "test-model")
        diagnostic = row["diagnostic_excerpt"]
        assert calls == [("codex", expected_command, ROOT, 180)]
        assert row["passed"] is False and row["status"] == "fail"
        assert row["response"] == response and row["telemetry_events"] == parsed_before[2]
        assert row["response_sha256"] == hashlib.sha256(response.encode()).hexdigest()
        telemetry_bytes = json.dumps(parsed_before[2], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        assert row["telemetry_sha256"] == hashlib.sha256(telemetry_bytes).hexdigest()
        assert completed.args == timeout.cmd == expected_command
        assert completed.stdout == timeout.output == stdout and completed.stderr == timeout.stderr == ""
    assert fragment not in diagnostic
    assert name in diagnostic and "diagnostic-safe-reader-error" in diagnostic and "read-failure" in diagnostic
    assert str(ROOT) not in diagnostic
    assert json.dumps(events, sort_keys=True) == original_events
    assert host_smoke._host_response("codex", stdout, ROOT) == parsed_before


@pytest.mark.parametrize("host", ["codex", "cursor"])
@pytest.mark.parametrize("placement", ["before-body", "after-body", "repeated-answer"])
def test_early_or_multiple_assistant_answers_cannot_be_erased_by_terminal_success(host, placement):
    case = next(item for item in host_smoke.load_behavior_cases(ROOT) if item["id"] == "public-spec-missing-topic-paraphrased")
    response = "Skills: public-spec-apply\n" + "\n".join(
        f"Obligation O{index}: A bounded source review explains the missing evidence and dependent decision."
        for index, _ in enumerate(case["required_obligations"], start=1)
    ) + "\nDelivery: An honest review leaves unavailable product evidence unverified."
    early = response if placement == "repeated-answer" else response + " Earlier completed handoff."

    def answer(text, identifier):
        if host == "codex":
            return {"type": "item.completed", "item": {"id": identifier, "type": "agent_message", "text": text}}
        return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}

    read = _skill_mcp_event() if host == "codex" else _cursor_read_event()
    final = answer(response, "final-answer")
    terminal = [] if host == "codex" else [{"type": "result", "subtype": "success", "is_error": False, "result": response}]
    parser = host_smoke._codex_stream_result if host == "codex" else _cursor_stream_result
    baseline, _, clean = parser("\n".join(map(json.dumps, [read, final, *terminal])), ROOT)
    assert baseline == response
    assert host_smoke._telemetry_problems(host, clean, discovery=False, expected_skills=["public-spec-apply"], root=ROOT) == []
    first = answer(early, "earlier-answer")
    incoming = [first, read, final] if placement == "before-body" else [read, first, final]
    retained, _, events = parser("\n".join(map(json.dumps, [*incoming, *terminal])), ROOT)
    assert retained == response  # Keep the last terminal bytes; do not repair or concatenate them.
    assert set(host_smoke._obligation_results(retained, case).values()) == {"structured-response-present"}
    assert "Delivery:" in retained
    completed = next(event for event in events if event.get("kind") == "read")
    assert completed["before_delivery"] is (placement != "before-body")
    assert "telemetry-protocol:multiple-assistant-messages" in host_smoke._telemetry_problems(
        host, events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


def test_codex_visible_message_update_before_body_cannot_move_delivery_boundary():
    first = {"type": "item.updated", "item": {"id": "answer-test", "type": "agent_message", "text": "Skills:"}}
    _, _, events = host_smoke._codex_stream_result(
        "\n".join(map(json.dumps, [first, _skill_mcp_event(), _codex_answer_event()])), ROOT,
    )
    completed = next(event for event in events if event.get("kind") == "read")
    assert completed["before_delivery"] is False
    assert "telemetry-protocol:tool-after-delivery" in host_smoke._telemetry_problems(
        "codex", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


@pytest.mark.parametrize("mutation", [
    "duplicate-answer", "duplicate-turn", "item-in-thread", "item-in-turn",
    "non-object-item", "missing-item-type", "missing-item-id", "unfinished-answer",
    "item-after-turn", "reasoning-reuses-read-id",
])
def test_codex_envelopes_and_all_item_terminals_cannot_fabricate_a_pass(mutation):
    read, answer = _skill_mcp_event(), _codex_answer_event()
    events_in = [read, answer]
    if mutation == "duplicate-answer":
        events_in.append(_codex_answer_event())
    elif mutation == "duplicate-turn":
        events_in.extend([{"type": "turn.completed"}, {"type": "turn.completed"}])
    elif mutation in {"item-in-thread", "item-in-turn"}:
        read["type"] = "thread.started" if mutation == "item-in-thread" else "turn.completed"
    elif mutation == "non-object-item":
        events_in.insert(0, {"type": "item.started", "item": ["command_execution"]})
    elif mutation == "missing-item-type":
        events_in.insert(0, {"type": "item.completed", "item": {"id": "hidden", "command": "shell"}})
    elif mutation == "missing-item-id":
        del answer["item"]["id"]
    elif mutation == "unfinished-answer":
        answer["type"] = "item.started"
    elif mutation == "item-after-turn":
        events_in.insert(1, {"type": "turn.completed"})
    else:
        events_in.insert(1, {"type": "item.completed", "item": {
            "id": "read-test", "type": "reasoning", "text": "hidden identity change",
        }})
    _, _, events = host_smoke._codex_stream_result("\n".join(map(json.dumps, events_in)), ROOT)
    assert host_smoke._telemetry_problems(
        "codex", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


def test_codex_accepts_completed_messages_and_one_well_formed_turn():
    started_answer = _codex_answer_event()
    started_answer["type"] = "item.started"
    updated_answer = _codex_answer_event()
    updated_answer["type"] = "item.updated"
    raw = "\n".join(map(json.dumps, [
        {"type": "thread.started", "thread_id": "omitted"}, {"type": "turn.started"},
        _skill_mcp_event(), started_answer, updated_answer, _codex_answer_event(), {"type": "turn.completed"},
    ]))
    response, _, events = host_smoke._codex_stream_result(raw, ROOT)
    assert response == "Skills: public-spec-apply"
    assert host_smoke._telemetry_problems(
        "codex", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    ) == []


def test_cursor_one_assistant_message_with_text_blocks_matches_terminal_without_duplicate_delivery():
    answer = _cursor_answer_event()
    assistant = {"type": "assistant", "message": {"content": [
        {"type": "text", "text": "Skills: "}, {"type": "text", "text": "public-spec-apply"},
    ]}}
    response, _, events = _cursor_stream_result(
        "\n".join(map(json.dumps, [_cursor_read_event(), assistant, answer])), ROOT,
    )
    assert response == answer["result"]
    assert host_smoke._telemetry_problems(
        "cursor", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    ) == []


def test_codex_probe_retains_verified_body_load_without_body_or_raw_identifiers():
    raw = "\n".join(json.dumps(event) for event in [_skill_mcp_event(), _codex_answer_event()])
    response, paths, events = host_smoke._codex_stream_result(raw, ROOT)
    assert response == "Skills: public-spec-apply"
    assert paths == ["<repo>/.agents/skills/public-spec-apply/SKILL.md"]
    assert events[0]["body_sha256"] == hashlib.sha256(
        (ROOT / ".agents/skills/public-spec-apply/SKILL.md").read_bytes()
    ).hexdigest()
    assert "body" not in events[0] and "id" not in events[0]
    assert host_smoke._telemetry_problems("codex", events, discovery=False, expected_skills=["public-spec-apply"]) == []
    assert host_smoke._telemetry_problems("codex", events, discovery=True)


@pytest.mark.parametrize("mutation", ["hash", "body", "path", "server", "error", "failed", "late", "arguments"])
def test_codex_probe_rejects_invalid_or_late_body_load(mutation):
    event = _skill_mcp_event()
    item = event["item"]
    payload = json.loads(item["result"]["content"][0]["text"])
    if mutation in {"hash", "body", "path"}:
        payload[{"hash": "body_sha256", "body": "body", "path": "path"}[mutation]] = "forged"
        item["result"]["content"][0]["text"] = json.dumps(payload)
    elif mutation == "server":
        item["server"] = "untrusted_server"
    elif mutation == "error":
        item["result"]["isError"] = True
    elif mutation == "failed":
        item["status"] = "failed"
    elif mutation == "arguments":
        item["arguments"]["path"] = "outside"
    events_in = [_codex_answer_event(), event] if mutation == "late" else [event, _codex_answer_event()]
    _, _, events = host_smoke._codex_stream_result("\n".join(map(json.dumps, events_in)), ROOT)
    assert host_smoke._telemetry_problems("codex", events, discovery=False, expected_skills=["public-spec-apply"])


@pytest.mark.parametrize("prior", ["shell", "unknown", "failed-read", "duplicate-terminal", "top-error", "unknown-reasoning"])
def test_codex_tool_failure_and_protocol_history_cannot_be_overwritten(prior):
    read = _skill_mcp_event()
    if prior in {"shell", "unknown"}:
        before = {"type": "item.completed", "item": {
            "id": "read-test", "type": "command_execution" if prior == "shell" else "unknown_tool",
            "status": "completed", "exit_code": 0,
        }}
    elif prior == "failed-read":
        before = _skill_mcp_event()
        before["item"]["status"] = "failed"
    elif prior == "duplicate-terminal":
        before = _skill_mcp_event()
    elif prior == "top-error":
        before = {"type": "error", "message": "host failed"}
    else:
        before = {"type": "item.future_unknown", "item": {"type": "reasoning"}}
    raw = "\n".join(map(json.dumps, [before, read, _codex_answer_event()]))
    _, _, events = host_smoke._codex_stream_result(raw, ROOT)
    assert host_smoke._telemetry_problems("codex", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT)


def test_codex_read_accepts_one_valid_lifecycle_without_ignoring_failed_events():
    started = _skill_mcp_event()
    started["type"] = "item.started"
    started["item"]["status"] = "in_progress"
    started["item"]["result"] = None
    raw = "\n".join(map(json.dumps, [started, _skill_mcp_event(), _codex_answer_event()]))
    _, paths, events = host_smoke._codex_stream_result(raw, ROOT)
    assert paths == ["<repo>/.agents/skills/public-spec-apply/SKILL.md"]
    assert host_smoke._telemetry_problems("codex", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT) == []


@pytest.mark.parametrize("mutation", ["error-status", "cancelled-status", "result-is-error", "result-error", "item-error"])
def test_codex_intermediate_mcp_errors_are_sticky(mutation):
    before = _skill_mcp_event()
    before["type"] = "item.updated"
    before["item"]["status"] = "in_progress"
    before["item"]["result"] = None
    if mutation in {"error-status", "cancelled-status"}:
        before["item"]["status"] = "error" if mutation == "error-status" else "cancelled"
    elif mutation == "item-error":
        before["item"]["error"] = {"message": "prior failure"}
    else:
        before["item"]["result"] = {"isError": True} if mutation == "result-is-error" else {"error": "prior failure"}
    raw = "\n".join(map(json.dumps, [before, _skill_mcp_event(), _codex_answer_event()]))
    _, _, events = host_smoke._codex_stream_result(raw, ROOT)
    assert host_smoke._telemetry_problems(
        "codex", events, discovery=False, expected_skills=["public-spec-apply"], root=ROOT,
    )


def test_codex_error_event_blocks_pass_without_hiding_an_evidenced_external_outage(monkeypatch):
    case = next(c for c in host_smoke.load_behavior_cases(ROOT) if c["id"] == "public-spec-review-only")
    monkeypatch.setattr(host_smoke, "_host_command", lambda *args: ("fake-host", ["fake-host"]))
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_run_host_process", lambda *args: subprocess.CompletedProcess(
        args[1], 1, json.dumps({"type": "error", "message": "provider rejected request"}),
        "ERROR: You've hit your usage limit. Try again later.",
    ))
    result = host_smoke.run_behavior_probe(ROOT, "codex", case, "test-model")
    assert not result["passed"] and result["status"] == "pending-external"
    assert result["external_reason_code"] == "usage-limit"
    assert result["telemetry_events"] == [{"kind": "host-error"}]


def test_codex_command_pins_isolated_profile_json_and_reasoning_effort():
    _, command = _host_command(ROOT, ROOT, "codex", "prompt", "test-model")
    assert "--json" in command
    assert "--ignore-user-config" in command
    assert "--ignore-rules" in command
    assert 'model_reasoning_effort="medium"' in command
    disabled = [command[index + 1] for index, value in enumerate(command) if value == "--disable"]
    assert disabled == ["hooks", "shell_tool", "unified_exec"]
    assert 'web_search="disabled"' in command


def test_codex_reader_overrides_are_invocation_only_and_do_not_disclose_expected_skills():
    original = ["codex", "exec", "natural scenario"]
    command = host_smoke._with_codex_skill_reader(original, ROOT)
    assert original == ["codex", "exec", "natural scenario"]
    assert command[-1] == original[-1]
    overrides = [command[index + 1] for index, part in enumerate(command) if part == "-c"]
    assert any("enabled_tools=[\"read_skill\"]" in item for item in overrides)
    assert any('"-I", "-B"' in item for item in overrides)
    direct_only = [option.split("=", 1)[1] for option in overrides
                   if option.startswith("mcp_servers.devblueprint_skill_probe.omit_tools_from=")]
    assert len(direct_only) == 1
    assert json.loads(direct_only[0]) == ["deferred", "code_mode"]
    assert not any(name in item for name in host_smoke.SKILL_NAMES for item in overrides)


def test_git_guard_disables_optional_locks_without_mutating_parent(monkeypatch, tmp_path):
    captured = []

    def fake_run(command, **kwargs):
        captured.append(kwargs["env"])
        stdout = ".git\n" if command[-1] == "--git-common-dir" else ""
        return subprocess.CompletedProcess(command, 0, stdout, "")

    monkeypatch.setattr(host_smoke.shutil, "which", lambda command: "git")
    monkeypatch.setattr(host_smoke.subprocess, "run", fake_run)
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "parent-value")
    host_smoke._git_state_digest(tmp_path)
    assert captured and all(env["GIT_OPTIONAL_LOCKS"] == "0" for env in captured)
    assert host_smoke.os.environ["GIT_OPTIONAL_LOCKS"] == "parent-value"


def test_atomic_json_write_preserves_old_file_on_replace_failure(monkeypatch, tmp_path):
    target = tmp_path / "receipt.json"
    target.write_text("old\n", encoding="utf-8")

    def fail_replace(source, destination):
        raise OSError("simulated interruption")

    monkeypatch.setattr(host_smoke.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated interruption"):
        host_smoke._atomic_write_json(target, {"new": True})
    assert target.read_text(encoding="utf-8") == "old\n"
    assert list(tmp_path.glob(".receipt.json.*.tmp")) == []


def test_independent_review_accepts_a_complete_valid_positive_fixture(tmp_path, monkeypatch):
    source = _verification_rows()
    case = host_smoke.load_behavior_cases(ROOT)[0]
    behavior = source["behavior_probes"][0]
    behavior.update(
        {
            "case_id": case["id"],
            "case_sha256": host_smoke.behavior_case_digest(case),
            "status": "pass",
            "passed": True,
            "attempted": True,
            "fresh_session": True,
        }
    )
    source["behavior_probes"] = [behavior]
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(source), encoding="utf-8")
    review = {
        "schema_version": 2,
        "review_scope": "passing-attempted-rows",
        "receipt_schema_version": source["schema_version"],
        "receipt_file_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        **{key: source.get(key) for key in host_smoke.SEMANTIC_REVIEW_BINDINGS},
        "reviewed_at": "2099-01-01T00:00:00Z",
        "reviewer_identity": "independent-test-reviewer",
        "reviewer_independence_basis": "A separate evaluator read the retained response without editing the receipt or runner.",
        "reviewer_tool_or_model": "pytest-fixture",
        "audit_unverified": [],
        "rows": [
            {
                "host": behavior["host"],
                "case_id": case["id"],
                "response_sha256": behavior["response_sha256"],
                "case_sha256": behavior["case_sha256"],
                "host_version": behavior["host_version"],
                "model": behavior["model"],
                "fresh_session": True,
                "routing_verdict": "pass",
                "obligation_verdicts": {item["id"]: "pass" for item in case["required_obligations"]},
                "delivery_verdict": "pass",
                "rule_activation_verdict": "not-applicable",
                "semantic_rationale": (
                    f"The {behavior['host']} response for {case['id']} selects the required routing and "
                    "addresses every obligation with a bounded honest delivery."
                ),
                "scenario_expected_unverified": case["scenario_expected_unverified"],
                "audit_unverified": [],
            }
        ],
        "aggregate": {"rows": 1, "pass": 1, "partial": 0, "fail": 0, "pending": 0},
    }
    review_path = tmp_path / "review.json"
    review_path.write_text(json.dumps(review), encoding="utf-8")
    monkeypatch.setattr(host_smoke, "SEMANTIC_REVIEW_PATH", review_path)
    assert _semantic_review_problems(ROOT, receipt_path, source) == []

    review["reviewed_at"] = source["recorded_at"]
    review_path.write_text(json.dumps(review), encoding="utf-8")
    assert "semantic-review-time" in _semantic_review_problems(ROOT, receipt_path, source)


def test_substantive_rationale_accepts_traditional_chinese_and_rejects_repetition():
    rationale = "獨立評審逐項檢查路由、程序、安全邊界、完成證據與交付內容，確認沒有遺漏或冒充完成。"
    assert host_smoke._has_substantive_rationale(rationale, minimum_length=40)
    assert not host_smoke._has_substantive_rationale("重" * 80, minimum_length=40)


def test_receipt_verifier_rejects_forged_pass_without_structured_obligations(tmp_path, receipt_verification_data):
    data = receipt_verification_data
    row = data["behavior_probes"][0]
    case = next(item for item in host_smoke.load_behavior_cases(ROOT) if item["id"] == row["case_id"])
    row["response"] = "Skills: none\nDelivery: This is long enough to look structurally reviewable."
    row["response_sha256"] = hashlib.sha256(row["response"].encode("utf-8")).hexdigest()
    row["status"] = "pass"
    row["passed"] = True
    row["attempted"] = True
    row["fresh_session"] = True
    row["delivery_review"] = "reviewable"
    row["observed"]["obligations"] = host_smoke._obligation_results(row["response"], case)
    forged = tmp_path / "forged-pass.json"
    forged.write_text(json.dumps(data), encoding="utf-8")
    problems = verify_receipt(ROOT, forged)["problems"]
    assert f"behavior-obligation-structure:{row['host']}:{row['case_id']}" in problems


def test_review_scaffold_is_bound_but_deliberately_cannot_self_pass(tmp_path, monkeypatch):
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    case = host_smoke.load_behavior_cases(ROOT)[0]
    receipt = {
        "schema_version": host_smoke.RECEIPT_SCHEMA_VERSION,
        **{key: f"value-{key}" for key in host_smoke.SEMANTIC_REVIEW_BINDINGS},
        "behavior_probes": [
            {
                "host": "codex",
                "case_id": case["id"],
                "response_sha256": "response",
                "case_sha256": host_smoke.behavior_case_digest(case),
                "host_version": "version",
                "model": "model",
                "fresh_session": True,
                "attempted": True,
                "passed": True,
                "status": "pass",
            }
        ],
    }
    monkeypatch.setattr(
        host_smoke,
        "verify_receipt",
        lambda root, path: {"ok": False, "problems": ["missing-independent-semantic-review"], "receipt": receipt},
    )
    scaffold = host_smoke.build_semantic_review_scaffold(ROOT, receipt_path)
    assert scaffold["audit_unverified"]
    assert scaffold["rows"][0]["routing_verdict"] == "pending"
    assert scaffold["aggregate"] == {"rows": 1, "pass": 0, "partial": 0, "fail": 0, "pending": 1}


def test_formal_discovery_is_serial_per_host(monkeypatch):
    active = {"codex": 0, "cursor": 0}
    maximum = {"codex": 0, "cursor": 0}
    guard = threading.Lock()

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        with guard:
            active[host] += 1
            maximum[host] = max(maximum[host], active[host])
        time.sleep(0.02)
        with guard:
            active[host] -= 1
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "passed": True,
            "status": "pass",
            "missing": [],
        }

    def fake_behavior(root, host, case, model, baseline_workspace, baseline_git, *, version, discoveries, parity=None):
        return {
            "host": host,
            "case_id": case["id"],
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 0,
            "passed": True,
            "status": "pass",
            "missing": [],
        }

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", fake_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_version", lambda command: f"{command}-test")
    _exercise_formal_scheduler("serial-test")
    assert maximum == {"codex": 1, "cursor": 1}


def test_formal_record_issues_no_behavior_after_any_hard_discovery_failure(monkeypatch):
    behavior_calls = []

    def fake_probe(root, host, location, model, baseline_workspace, baseline_git):
        failed = host == "cursor" and location == "root"
        return {
            "host": host,
            "location": location,
            "model": model,
            "fresh_session": True,
            "attempted": True,
            "returncode": 1 if failed else 0,
            "passed": not failed,
            "status": "fail" if failed else "pass",
            "missing": ["simulated-hard-failure"] if failed else [],
        }

    def unexpected_behavior(*args, **kwargs):
        behavior_calls.append(args)
        raise AssertionError("behavior must not run after failed discovery")

    monkeypatch.setattr(host_smoke, "run_probe", fake_probe)
    monkeypatch.setattr(host_smoke, "run_behavior_probe", unexpected_behavior)
    monkeypatch.setattr(host_smoke, "_workspace_digest", lambda root: "workspace")
    monkeypatch.setattr(host_smoke, "_git_state_digest", lambda root: "git")
    monkeypatch.setattr(host_smoke, "_version", lambda command: f"{command}-test")
    receipt = _exercise_formal_scheduler("hard-failure-test")
    assert behavior_calls == []
    assert all(row["attempted"] is False for row in receipt["behavior_probes"])
    assert all(row["status"] == "fail" for row in receipt["behavior_probes"])


@pytest.mark.skipif(os.name != "nt", reason="Windows process-tree regression")
def test_host_timeout_terminates_spawned_process_tree(tmp_path):
    import ctypes

    script = (
        "import subprocess,sys,time; "
        "child=subprocess.Popen([sys.executable,'-I','-S','-B','-c','import time; time.sleep(60)']); "
        "print(child.pid, flush=True); time.sleep(60)"
    )
    with pytest.raises(subprocess.TimeoutExpired) as captured:
        host_smoke._run_host_process("codex", [sys.executable, "-I", "-S", "-B", "-c", script], tmp_path, 1)
    assert str(captured.value.output or "").strip(), "Worker did not report its child before the 1s deadline"
    child_pid = int(str(captured.value.output).strip().splitlines()[0])
    process = ctypes.windll.kernel32.OpenProcess(0x1000, False, child_pid)
    if not process:
        return
    try:
        exit_code = ctypes.c_ulong()
        assert ctypes.windll.kernel32.GetExitCodeProcess(process, ctypes.byref(exit_code))
        assert exit_code.value != 259
    finally:
        ctypes.windll.kernel32.CloseHandle(process)


def _owned_windows_process_api():
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4)]
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return ctypes, wintypes, kernel


@pytest.mark.skipif(os.name != "nt", reason="Windows native Job/argv regression")
def test_windows_job_preserves_native_literal_argv_outputs_and_nonzero_exit(tmp_path):
    arguments = ["", 'literal "quotes" & | < > ^ %PATH% !value!', "繁體中文", r"tail\\", "line1\nline2"]
    script = "import json,sys; print(json.dumps(sys.argv[1:],ensure_ascii=False)); print('stderr 原樣',file=sys.stderr); sys.exit(7)"
    command = [sys.executable, "-X", "utf8", "-I", "-B", "-c", script, *arguments]
    result = host_smoke._run_host_process("codex", command, tmp_path, 10)
    assert result.args == command
    assert result.returncode == 7
    assert json.loads(result.stdout) == arguments
    assert result.stderr == "stderr 原樣\n"


@pytest.mark.skipif(os.name != "nt", reason="Windows fail-before-launch Job setup")
@pytest.mark.parametrize("failure", ["create", "configuration", "popen"])
def test_windows_job_setup_failure_never_runs_original_host_and_closes_handles(tmp_path, monkeypatch, failure):
    ctypes, wintypes, kernel = _owned_windows_process_api()
    kernel.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetProcessHandleCount.restype = wintypes.BOOL
    kernel.GetCurrentProcess.restype = wintypes.HANDLE

    def handles():
        count = wintypes.DWORD()
        assert kernel.GetProcessHandleCount(kernel.GetCurrentProcess(), ctypes.byref(count))
        return count.value

    before = handles()
    popen_calls = []

    def prohibited_popen(*args, **kwargs):
        popen_calls.append(args)
        raise OSError("synthetic native launch failure")

    monkeypatch.setattr(subprocess, "Popen", prohibited_popen)
    if failure == "create":
        def unavailable_job():
            raise OSError("synthetic Job unavailable")

        monkeypatch.setattr(host_smoke, "_WindowsProcessJob", unavailable_job)
    elif failure == "configuration":
        # An invalid native structure length provokes a real Win32 rejection,
        # after allocation, without replacing the Job's cleanup implementation.
        original_sizeof = ctypes.sizeof
        monkeypatch.setattr(ctypes, "sizeof", lambda value:
                            0 if type(value).__name__ == "ExtendedLimit" else original_sizeof(value))
    with pytest.raises(OSError):
        host_smoke._run_host_process("codex", [sys.executable, "-c", "print('Host must not run')"], tmp_path, 2)
    assert len(popen_calls) == (1 if failure == "popen" else 0)
    assert handles() == before


@pytest.mark.skipif(os.name != "nt", reason="Windows native assignment rejection")
def test_windows_job_assignment_failure_does_not_launch_original_host(tmp_path, monkeypatch):
    jobs = []
    original_job = host_smoke._WindowsProcessJob

    class InvalidAssignmentJob(original_job):
        def __init__(self):
            super().__init__()
            jobs.append(self)

        def command(self, original):
            command = super().command(original)
            command[-2] = "0"  # Keep inheritance valid; assign to an invalid Job handle.
            return command

    monkeypatch.setattr(host_smoke, "_WindowsProcessJob", InvalidAssignmentJob)
    command = [sys.executable, "-I", "-B", "-c", "print('Original Host launched')"]
    result = host_smoke._run_host_process("codex", command, tmp_path, 5)
    assert result.args == command and result.returncode == 126
    assert result.stdout == ""
    assert "Host process job assignment failed:" in result.stderr
    assert jobs and all(job.handle is None for job in jobs)


@pytest.mark.skipif(os.name != "nt", reason="Windows bootstrap-before-assignment timeout")
def test_windows_job_timeout_cleans_bootstrap_before_assignment_without_launching_host(tmp_path, monkeypatch):
    jobs = []
    original_job = host_smoke._WindowsProcessJob

    class ObservedJob(original_job):
        def __init__(self):
            super().__init__()
            jobs.append(self)

    monkeypatch.setattr(host_smoke, "_WindowsProcessJob", ObservedJob)
    monkeypatch.setattr(host_smoke, "WINDOWS_JOB_BOOTSTRAP",
                        "import time; time.sleep(60)\n" + host_smoke.WINDOWS_JOB_BOOTSTRAP)
    command = [sys.executable, "-I", "-B", "-c", "print('Original Host must not launch')"]
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired) as captured:
        host_smoke._run_host_process("codex", command, tmp_path, 1)
    assert time.monotonic() - started < 8
    assert captured.value.cmd == command
    assert captured.value.output == captured.value.stderr == ""
    assert jobs and all(job.handle is None for job in jobs)


@pytest.mark.skipif(os.name != "nt", reason="Windows bootstrap child environment forwarding")
def test_windows_job_forwards_cursor_child_environment_without_mutating_parent(tmp_path, monkeypatch):
    monkeypatch.setenv("NODE_OPTIONS", "--trace-warnings")
    command = [sys.executable, "-I", "-B", "-c", "import os; print(os.environ['NODE_OPTIONS'])"]
    result = host_smoke._run_host_process("cursor", command, tmp_path, 5)
    assert result.returncode == 0 and result.stdout == "--trace-warnings --use-system-ca\n"
    assert os.environ["NODE_OPTIONS"] == "--trace-warnings"


@pytest.mark.skipif(os.name != "nt", reason="Windows recorder handle lifecycle")
def test_windows_job_repeated_success_and_timeout_do_not_leak_recorder_handles(tmp_path, monkeypatch):
    ctypes, wintypes, kernel = _owned_windows_process_api()
    kernel.GetHandleInformation.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetHandleInformation.restype = wintypes.BOOL
    kernel.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel.GetProcessId.restype = wintypes.DWORD
    jobs, processes, watchers = [], [], []
    original_job = host_smoke._WindowsProcessJob
    original_popen = subprocess.Popen
    original_thread = host_smoke.Thread

    class RetainedJob(original_job):
        def __init__(self):
            super().__init__()
            jobs.append((self, self.handle))

    def retained_popen(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        native_handle = int(process._handle)
        assert kernel.GetProcessId(native_handle) == process.pid
        processes.append((process, native_handle))
        return process

    class RetainedWatcher(original_thread):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            watchers.append(self)

    monkeypatch.setattr(host_smoke, "_WindowsProcessJob", RetainedJob)
    monkeypatch.setattr(subprocess, "Popen", retained_popen)
    monkeypatch.setattr(host_smoke, "Thread", RetainedWatcher)

    native_states = []

    def assert_latest_resources_closed(operation):
        job, job_handle = jobs[-1]
        process, process_handle = processes[-1]
        assert job.handle is None
        state = {"operation": operation, "process_closed": process._handle.closed}
        for kind, handle in (("job", job_handle), ("process", process_handle)):
            flags = wintypes.DWORD()
            ctypes.set_last_error(0)
            state[kind] = bool(kernel.GetHandleInformation(handle, ctypes.byref(flags)))
            state[f"{kind}_error"] = ctypes.get_last_error()
        native_states.append(state)
        assert process.returncode is not None
        assert process.stdout.closed and process.stderr.closed
        assert not process.stdout_thread.is_alive() and not process.stderr_thread.is_alive()
        assert not watchers[-1].is_alive()

    retained_results, retained_exceptions = [], []
    for _ in range(3):
        # These stdlib-only children must flush before the original one-second deadline.
        command = [sys.executable, "-I", "-B", "-S", "-c", "print('ok')"]
        result = host_smoke._run_host_process("codex", command, tmp_path, 5)
        retained_results.append(result)
        assert result.args == command
        assert result.stdout == "ok\n" and result.returncode == 0
        assert_latest_resources_closed("success")
        command = [sys.executable, "-I", "-B", "-S", "-c", "print('partial', flush=True); import time; time.sleep(60)"]
        with pytest.raises(subprocess.TimeoutExpired) as captured:
            host_smoke._run_host_process("codex", command, tmp_path, 1)
        retained_exceptions.append(captured)
        assert captured.value.cmd == command and captured.value.output == "partial\n"
        assert captured.value.stderr == ""
        assert_latest_resources_closed("timeout")
    # Strong producer and traceback references deliberately remain live. No GC,
    # retries, or unrelated process-wide handle totals can hide an owned leak.
    assert len(jobs) == len(processes) == len(watchers) == 6
    assert len(retained_results) == len(retained_exceptions) == 3
    assert all(
        not state["job"] and not state["process"] and state["process_closed"]
        and state["job_error"] == state["process_error"] == 6  # ERROR_INVALID_HANDLE
        for state in native_states
    ), native_states


@pytest.mark.skipif(os.name != "nt", reason="Windows owned process handle error cleanup")
@pytest.mark.parametrize("failure", ["poll", "watcher-wait", "process-handle-close"])
def test_windows_process_handle_closes_when_cleanup_reports_an_error(tmp_path, monkeypatch, failure):
    ctypes, wintypes, kernel = _owned_windows_process_api()
    kernel.GetHandleInformation.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetHandleInformation.restype = wintypes.BOOL
    kernel.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel.GetProcessId.restype = wintypes.DWORD
    original_popen = subprocess.Popen
    retained = []

    def recorded_popen(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        native_handle = int(process._handle)
        assert kernel.GetProcessId(native_handle) == process.pid
        retained.append((process, native_handle))
        original_wait = process.wait
        original_close = process._handle.Close

        def reported_failure():
            raise OSError(f"synthetic {failure}")

        if failure == "poll":
            process.poll = reported_failure
        elif failure == "watcher-wait":
            def wait(timeout=None):
                if threading.current_thread() is not threading.main_thread():
                    reported_failure()
                return original_wait(timeout)
            process.wait = wait
        else:
            def close():
                original_close()
                reported_failure()
            process._handle.Close = close
        return process

    monkeypatch.setattr(subprocess, "Popen", recorded_popen)
    with pytest.raises(OSError, match=f"synthetic {failure}") as captured:
        host_smoke._run_host_process(
            "codex", [sys.executable, "-I", "-B", "-c", "print('original')"], tmp_path, 5,
        )
    assert captured.value.__traceback__ is not None
    process, native_handle = retained[0]
    flags = wintypes.DWORD()
    ctypes.set_last_error(0)
    assert not kernel.GetHandleInformation(native_handle, ctypes.byref(flags))
    assert ctypes.get_last_error() == 6
    assert process._handle.closed and process.returncode is not None
    assert process.stdout.closed and process.stderr.closed
    assert not process.stdout_thread.is_alive() and not process.stderr_thread.is_alive()


@pytest.mark.skipif(os.name != "nt", reason="Windows watcher startup resource cleanup")
@pytest.mark.parametrize("start_before_error", [False, True])
def test_windows_watcher_start_failure_preserves_error_and_closes_owned_resources(
    tmp_path, monkeypatch, start_before_error,
):
    import msvcrt

    ctypes, wintypes, kernel = _owned_windows_process_api()
    kernel.GetHandleInformation.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetHandleInformation.restype = wintypes.BOOL
    kernel.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel.GetProcessId.restype = wintypes.DWORD
    original_job = host_smoke._WindowsProcessJob
    original_popen = subprocess.Popen
    original_thread = host_smoke.Thread
    jobs, processes, watchers, retained_errors = [], [], [], []
    startup_error = OSError("synthetic watcher start failure")

    class RetainedJob(original_job):
        def __init__(self):
            super().__init__()
            jobs.append((self, self.handle))

    def retained_popen(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        handles = {
            "process": int(process._handle),
            "stdout": msvcrt.get_osfhandle(process.stdout.fileno()),
            "stderr": msvcrt.get_osfhandle(process.stderr.fileno()),
        }
        assert kernel.GetProcessId(handles["process"]) == process.pid
        processes.append((process, handles))
        return process

    class StartupFailure(original_thread):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            watchers.append(self)

        def start(self):
            if start_before_error:
                super().start()
            raise startup_error

    monkeypatch.setattr(host_smoke, "_WindowsProcessJob", RetainedJob)
    monkeypatch.setattr(subprocess, "Popen", retained_popen)
    monkeypatch.setattr(host_smoke, "Thread", StartupFailure)
    try:
        host_smoke._run_host_process(
            "codex", [sys.executable, "-I", "-B", "-c", "import time; time.sleep(60)"], tmp_path, 5,
        )
    except BaseException as error:
        retained_errors.append(error)
    assert len(jobs) == len(processes) == len(watchers) == len(retained_errors) == 1
    job, job_handle = jobs[0]
    process, handles = processes[0]
    handles["job"] = job_handle
    states = {}
    for kind, handle in handles.items():
        flags = wintypes.DWORD()
        ctypes.set_last_error(0)
        valid = bool(kernel.GetHandleInformation(handle, ctypes.byref(flags)))
        states[kind] = {"valid": valid, "error": ctypes.get_last_error()}
    assert all(not state["valid"] and state["error"] == 6 for state in states.values()), (retained_errors[0], states)
    assert retained_errors[0] is startup_error
    assert job.handle is None and process._handle.closed
    assert process.returncode is not None and process.stdout.closed and process.stderr.closed
    assert not watchers[0].is_alive()
    assert (watchers[0].ident is not None) is start_before_error
    assert "stdout_thread" not in vars(process) and "stderr_thread" not in vars(process)


def test_posix_cleanup_retains_owned_group_after_leader_exits(monkeypatch):
    signals = []

    class ExitedLeader:
        pid = 12345

        def poll(self):
            return 0

    def no_live_pid_lookup(pid):
        raise AssertionError("an exited leader no longer resolves its owned PGID")

    with monkeypatch.context() as platform:
        platform.setattr(host_smoke.os, "name", "posix")
        platform.setattr(host_smoke.os, "killpg", lambda pgid, signal: signals.append((pgid, signal)), raising=False)
        platform.setattr(host_smoke.os, "getpgid", no_live_pid_lookup, raising=False)
        platform.setattr(host_smoke.signal, "SIGKILL", 9, raising=False)
        host_smoke._terminate_process_tree(ExitedLeader())
    assert signals == [(12345, 9)]


@pytest.mark.skipif(os.name != "nt", reason="Windows early-exit orphan regression")
@pytest.mark.parametrize("parent_waits", [False, True])
@pytest.mark.parametrize("timeout_expected", [True, False])
def test_windows_stdlib_runner_cleans_early_parent_child_and_grandchild(
    tmp_path, monkeypatch, parent_waits, timeout_expected
):
    """Observe owned identities independently; rescue a broken runner before failing."""
    import builtins
    import mmap
    import uuid

    ctypes, wintypes, kernel = _owned_windows_process_api()
    real_import = builtins.__import__

    def without_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError("stdlib-only regression")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_psutil)
    tag = "DevBlueprint-owned-regression-" + uuid.uuid4().hex
    shared = mmap.mmap(-1, 8192, tagname=tag)
    # Each synthetic descendant self-reports into its own memory slot. No PID
    # is signalled until native creation time and executable identity match.
    identity_code = (
        "import ctypes,json,mmap,os,subprocess,sys,time; from ctypes import wintypes; "
        "k=ctypes.WinDLL('kernel32',use_last_error=True); "
        "k.GetCurrentProcess.restype=wintypes.HANDLE; "
        "k.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]; "
        "k.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,"
        "ctypes.POINTER(wintypes.DWORD)]; "
        "p=k.GetCurrentProcess(); c=wintypes.FILETIME(); e=wintypes.FILETIME(); "
        "a=wintypes.FILETIME(); b=wintypes.FILETIME(); "
        "assert k.GetProcessTimes(p,ctypes.byref(c),ctypes.byref(e),ctypes.byref(a),ctypes.byref(b)); "
        "image=ctypes.create_unicode_buffer(32768); n=wintypes.DWORD(len(image)); "
        "assert k.QueryFullProcessImageNameW(p,0,image,ctypes.byref(n)); "
        f"m=mmap.mmap(-1,8192,tagname={tag!r}); "
        "identity={'pid':os.getpid(),'created':(c.dwHighDateTime<<32)|c.dwLowDateTime,'image':image.value}; "
    )
    # These workers depend only on the standard library. Avoid importing
    # site packages in each descendant during the bounded startup handshake.
    grandchild_code = identity_code + "m[4096:8192]=json.dumps(identity).encode().ljust(4096,b'\\0'); time.sleep(60)"
    child_code = (
        identity_code + "m[:4096]=json.dumps(identity).encode().ljust(4096,b'\\0'); "
        f"subprocess.Popen([sys.executable,'-I','-S','-B','-c',{grandchild_code!r}]); time.sleep(60)"
    )
    output_options = "" if timeout_expected else ",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL"
    parent_code = (
        "import mmap,subprocess,sys,time; "
        f"subprocess.Popen([sys.executable,'-I','-S','-B','-c',{child_code!r}]{output_options}); "
        f"m=mmap.mmap(-1,8192,tagname={tag!r}); "
        "deadline=time.monotonic()+5\n"
        "while not m[8191] and time.monotonic()<deadline: time.sleep(.01)\n"
        "print('original stdout',flush=True)\n"
        "print('original stderr',file=sys.stderr,flush=True)\n"
        + ("time.sleep(60)\n" if parent_waits and timeout_expected else "")
    )
    # Pin the actual process image rather than the venv redirector.
    interpreter = getattr(sys, "_base_executable", sys.executable)
    command = [interpreter, "-I", "-S", "-B", "-c", parent_code]
    result = {}
    done = threading.Event()
    identity_ready = threading.Event()
    original_popen = subprocess.Popen

    def launch_before_execution_timeout(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        # Retain the real synthetic tree before the runner starts its unchanged
        # execution timeout. Always return ownership for production cleanup.
        identity_ready.wait(10)
        return process

    monkeypatch.setattr(subprocess, "Popen", launch_before_execution_timeout)

    def run():
        try:
            result["completed"] = host_smoke._run_host_process("codex", command, tmp_path, 2)
        except BaseException as error:
            result["error"] = error
        finally:
            done.set()

    caller = threading.Thread(target=run, daemon=True)
    owned = []
    caller.start()
    try:
        identity_deadline = time.monotonic() + 6
        for offset in (0, 4096):
            while not shared[offset] and time.monotonic() < identity_deadline:
                time.sleep(.01)
            assert shared[offset], "synthetic descendant did not report its identity"
            identity = json.loads(shared[offset:offset + 4096].split(b"\0", 1)[0])
            handle = kernel.OpenProcess(0x1000 | 0x100000 | 1, False, identity["pid"])
            assert handle, "owned descendant disappeared before identity could be retained"
            creation, exit_time, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
            assert kernel.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_time),
                                          ctypes.byref(kernel_time), ctypes.byref(user_time))
            assert (creation.dwHighDateTime << 32) | creation.dwLowDateTime == identity["created"]
            image = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(image))
            assert kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size))
            assert Path(image.value).resolve() == Path(identity["image"]).resolve() == Path(interpreter).resolve()
            owned.append(handle)
        shared[8191] = 1
        identity_ready.set()
        returned = done.wait(10)
        # Job termination is asynchronous in the kernel. Wait on the retained
        # process objects, rather than mistaking a pending signal for survival.
        live = [kernel.WaitForSingleObject(handle, 5000 if returned else 0) == 258 for handle in owned]
        assert returned and not any(live), f"runner pending={not returned}; owned descendants alive={live}"
        if timeout_expected and parent_waits:
            error = result.get("error")
            assert isinstance(error, subprocess.TimeoutExpired), repr(result)
            assert error.cmd == command
            assert "original stdout" in error.output
            assert "original stderr" in error.stderr
        else:
            assert "error" not in result, repr(result)
            completed = result["completed"]
            assert completed.args == command and completed.returncode == 0
            assert completed.stdout == "original stdout\n"
            assert completed.stderr == "original stderr\n"
    finally:
        identity_ready.set()
        for handle in owned:
            if kernel.WaitForSingleObject(handle, 0) == 258:
                kernel.TerminateProcess(handle, 99)
                assert kernel.WaitForSingleObject(handle, 5000) == 0
            assert kernel.CloseHandle(handle)
        caller.join(timeout=10)
        shared.close()
        assert not caller.is_alive(), "runner remained blocked after owned descendants were rescued"


def test_record_cli_reports_capture_pending_review_not_release_pass(tmp_path, monkeypatch, capsys):
    config = Path("config/host-capabilities.json")
    (tmp_path / config).parent.mkdir()
    (tmp_path / config).write_bytes((ROOT / config).read_bytes())
    row = {
        "host": "codex",
        "location": "root",
        "case_id": "case",
        "passed": True,
        "status": "pass",
        "missing": [],
    }
    monkeypatch.setattr(
        host_smoke,
        "record",
        lambda *args, **kwargs: {"probes": [row], "behavior_probes": [row]},
    )
    output = tmp_path / "release/evidence/host-smoke.json"
    result = host_smoke.main(
        [
            "record",
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--recorder-identity",
            "cli-test-recorder",
        ]
    )
    rendered = capsys.readouterr().out
    assert result == 0
    assert "CAPTURE-PASS; RELEASE-PENDING-INDEPENDENT-REVIEW" in rendered
    assert "Host smoke receipt: PASS" not in rendered


@pytest.mark.parametrize(
    "argv",
    [
        ["record", "--recorder-identity", "cli-test", "--host", "codex"],
        ["record", "--recorder-identity", "cli-test", "--review-output", "review.json"],
        ["verify", "--host", "cursor"],
        ["verify", "--review-output", "review.json"],
    ],
)
def test_cli_rejects_options_that_could_imply_partial_or_unused_validation(argv):
    with pytest.raises(SystemExit) as captured:
        host_smoke.main(argv)
    assert captured.value.code == 2


def test_cli_rejects_noncanonical_evidence_paths(tmp_path):
    with pytest.raises(SystemExit) as captured:
        host_smoke.main(
            [
                "verify",
                "--root",
                str(ROOT),
                "--output",
                str(tmp_path / "outside.json"),
            ]
        )
    assert captured.value.code == 2


@pytest.mark.parametrize("absolute", [False, True])
def test_canonical_evidence_path_accepts_safe_relative_and_absolute_callers(tmp_path, absolute):
    relative = Path("release/evidence/host-smoke.json")
    canonical = tmp_path / relative
    raw = str(canonical) if absolute else relative.as_posix()
    assert host_smoke._canonical_evidence_path(tmp_path, raw, relative, "--output") == canonical


@pytest.mark.parametrize("link_kind", ["file", "parent"])
@pytest.mark.parametrize("outside", [False, True])
def test_record_cli_rejects_canonical_file_and_parent_aliases_without_writing(tmp_path, monkeypatch, link_kind, outside):
    root = tmp_path / "repo"
    root.mkdir()
    canonical = root / "release/evidence/host-smoke.json"
    target_root = tmp_path if outside else root
    if link_kind == "file":
        canonical.parent.mkdir(parents=True)
        target = target_root / "user-data.json"
        alias = canonical
    else:
        canonical.parent.parent.mkdir()
        alias = canonical.parent
        target_directory = target_root / "other-evidence"
        target_directory.mkdir()
        target = target_directory / canonical.name
    original_bytes = b"user data must remain untouched"
    target.write_bytes(original_bytes)
    try:
        alias.symlink_to(target if link_kind == "file" else target.parent, target_is_directory=link_kind == "parent")
    except (OSError, NotImplementedError):
        original_resolve = Path.resolve
        monkeypatch.setattr(Path, "resolve", lambda path, *args, **kwargs:
            target if path == canonical else original_resolve(path, *args, **kwargs))
    row = {"host": "codex", "location": "root", "case_id": "case", "passed": True, "status": "pass", "missing": []}
    monkeypatch.setattr(host_smoke, "record", lambda *args, **kwargs: {"probes": [row], "behavior_probes": [row]})
    with pytest.raises(SystemExit) as captured:
        host_smoke.main(["record", "--root", str(root), "--recorder-identity", "alias-test"])
    assert captured.value.code == 2
    assert target.read_bytes() == original_bytes
