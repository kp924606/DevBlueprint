"""Probe-only stdlib STDIO MCP server exposing one bounded Skill-body reader.

No configuration installation, shell, network, logs, or persistent state. The
operator binds --root when starting the disposable probe, not in model input.
Protocol: modelcontextprotocol.io/specification/2025-11-25/{basic,server/tools}.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from typing import Any, BinaryIO


SKILL_NAMES = (
    "impact-analysis-before-change",
    "implementation-quality",
    "public-spec-apply",
    "systematic-debugging",
    "template-adoption",
    "verification-before-completion",
)
MAX_LINE_BYTES = 64 * 1024
MAX_BODY_BYTES = 64 * 1024
MAX_TOOL_CALLS = 64
PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")


class SkillReadDenied(ValueError):
    """A safe, path-redacted denial that may be returned to the MCP client."""


def _checked_stat(path: Path, *, directory: bool) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise SkillReadDenied("symlink or reparse point denied")
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise SkillReadDenied("expected directory or regular Skill file")
    if not directory and (info.st_nlink != 1 or info.st_size > MAX_BODY_BYTES):
        raise SkillReadDenied("linked or oversized Skill file denied")
    return info


def _validated_root(root: Path) -> Path:
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise SkillReadDenied("absolute, non-traversing repository root required")
    if os.name == "nt" and root.drive.startswith("\\\\"):
        raise SkillReadDenied("network or device repository root denied")
    current = Path(root.anchor)
    _checked_stat(current, directory=True)
    for component in root.parts[1:]:
        current /= component
        _checked_stat(current, directory=True)
    if os.path.normcase(str(root.resolve(strict=True))) != os.path.normcase(str(root)):
        raise SkillReadDenied("repository root alias denied")
    return root


def _identity(info: os.stat_result) -> tuple[int, ...]:
    # Windows lstat's deprecated ctime means creation time, while the CRT
    # opened-handle fstat may report change time. It is not a comparable field.
    identity = (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                info.st_size, info.st_mtime_ns)
    return identity if os.name == "nt" else (*identity, info.st_ctime_ns)


def _windows_opened_path(descriptor: int) -> str:
    """Check the opened handle before reading, including raced junction escapes."""
    import ctypes
    from ctypes import wintypes
    import msvcrt

    function = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
    function.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
    function.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = function(msvcrt.get_osfhandle(descriptor), buffer, len(buffer), 0)
    if not length or length >= len(buffer):
        raise SkillReadDenied("opened Skill path unavailable")
    value = buffer.value
    if value.startswith("\\\\?\\"):
        value = value[4:]
    return os.path.normcase(os.path.normpath(value))


def _open_skill(root: Path, name: str, target: Path) -> int:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    if os.name == "nt":
        descriptor = os.open(target, flags)
        try:
            if _windows_opened_path(descriptor) != os.path.normcase(os.path.normpath(str(target))):
                raise SkillReadDenied("opened Skill escaped exact allowed path")
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor
    # Pin every directory, then use no-follow relative opens. The root handle
    # must match the previously validated root, even if an ancestor raced.
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root_info = _checked_stat(root, directory=True)
    descriptor = os.open(root, directory_flags)
    try:
        if _identity(os.fstat(descriptor)) != _identity(root_info):
            raise SkillReadDenied("repository root changed before open")
        for component in (".agents", "skills", name):
            child = os.open(component, directory_flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        return os.open("SKILL.md", flags | os.O_NOFOLLOW, dir_fd=descriptor)
    finally:
        os.close(descriptor)


def _validate_route(root: Path, name: str) -> tuple[Path, os.stat_result]:
    _validated_root(root)
    directory = root
    for component in (".agents", "skills", name):
        directory /= component
        _checked_stat(directory, directory=True)
    target = directory / "SKILL.md"
    return target, _checked_stat(target, directory=False)


def read_skill(root: Path, name: Any) -> dict[str, Any]:
    """Read only a declared canonical Skill, never a model-supplied path."""
    if not isinstance(name, str) or name not in SKILL_NAMES:
        raise SkillReadDenied("unknown Skill name")
    try:
        root = _validated_root(root)
        target, expected = _validate_route(root, name)
        descriptor = _open_skill(root, name, target)
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or _identity(opened) != _identity(expected):
                raise SkillReadDenied("Skill file changed before read")
            # Revalidate the entire route before consuming any body bytes.
            if _identity(_validate_route(root, name)[1]) != _identity(opened):
                raise SkillReadDenied("Skill route changed before read")
            data = stream.read(MAX_BODY_BYTES + 1)
            after = os.fstat(stream.fileno())
            if len(data) > MAX_BODY_BYTES or _identity(after) != _identity(opened):
                raise SkillReadDenied("Skill file changed during read")
            if _identity(_validate_route(root, name)[1]) != _identity(after):
                raise SkillReadDenied("Skill route changed during read")
        body = data.decode("utf-8", errors="strict")
    except SkillReadDenied:
        raise
    except (OSError, ValueError, UnicodeError):
        raise SkillReadDenied("Skill file unavailable or invalid UTF-8") from None
    return {
        "schema_version": 1,
        "skill": name,
        "path": f"<repo>/.agents/skills/{name}/SKILL.md",
        "body_sha256": hashlib.sha256(data).hexdigest(),
        "body": body,
    }


def _error(identifier: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _invalid_constant(value: str) -> Any:
    raise ValueError("non-finite JSON value")


def _params(value: Any, keys: set[str], required: set[str] | None = None) -> bool:
    return (isinstance(value, dict) and set(value) <= keys | {"_meta"}
            and (required or set()) <= set(value)
            and ("_meta" not in value or isinstance(value["_meta"], dict)))


def _tool_list() -> dict[str, Any]:
    return {"tools": [{
        "name": "read_skill",
        "description": "Read one declared repository Skill body by exact name. No other files or actions.",
        "inputSchema": {
            "type": "object", "properties": {"name": {"type": "string", "enum": list(SKILL_NAMES)}},
            "required": ["name"], "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    }]}


def serve(root: Path, source: BinaryIO, destination: BinaryIO) -> int:
    """Process bounded newline JSON-RPC until EOF; never produce diagnostic logs."""
    initialized = False
    ready = False
    tool_calls = 0

    def send(message: dict[str, Any]) -> None:
        destination.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
        destination.flush()

    while True:
        line = source.readline(MAX_LINE_BYTES + 1)
        if not line:
            return 0
        if len(line) > MAX_LINE_BYTES:
            send(_error(None, -32700, "message size limit exceeded"))
            return 1
        if not line.endswith(b"\n"):
            send(_error(None, -32700, "unterminated message"))
            return 1
        try:
            message = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_object,
                                 parse_constant=_invalid_constant)
            # JSON permits escaped lone surrogates; MCP UTF-8 does not.
            json.dumps(message, ensure_ascii=False).encode("utf-8", errors="strict")
        except (ValueError, UnicodeError, RecursionError):
            send(_error(None, -32700, "invalid JSON message"))
            continue
        if (not isinstance(message, dict) or message.get("jsonrpc") != "2.0"
                or not isinstance(message.get("method"), str)
                or set(message) - {"jsonrpc", "id", "method", "params"}):
            send(_error(None, -32600, "invalid request"))
            continue
        method = message["method"]
        params = message.get("params", {})
        if "id" not in message:
            # Notifications never emit responses and cannot execute read tools.
            if method == "notifications/initialized" and initialized and _params(params, set()):
                ready = True
            continue
        identifier = message["id"]
        if not isinstance(identifier, (str, int)) or isinstance(identifier, bool):
            send(_error(None, -32600, "invalid request id"))
            continue
        result: dict[str, Any] | None = None
        if method == "initialize":
            valid = (_params(params, {"protocolVersion", "capabilities", "clientInfo"},
                             {"protocolVersion", "capabilities", "clientInfo"})
                     and isinstance(params.get("protocolVersion"), str)
                     and isinstance(params.get("capabilities"), dict)
                     and isinstance(params.get("clientInfo"), dict)
                     and all(isinstance(params["clientInfo"].get(key), str) for key in ("name", "version")))
            if initialized or not valid:
                send(_error(identifier, -32602, "invalid initialization"))
                continue
            version = params["protocolVersion"]
            result = {
                "protocolVersion": version if version in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[-1],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "devblueprint-skill-probe-reader", "version": "1.0.0"},
            }
            initialized = True
        elif method == "ping" and _params(params, set()):
            result = {}
        elif not ready:
            send(_error(identifier, -32000, "session not initialized"))
            continue
        elif method == "tools/list" and _params(params, set()):
            result = _tool_list()
        elif method == "tools/call":
            if not _params(params, {"name", "arguments"}, {"name", "arguments"}):
                send(_error(identifier, -32602, "invalid tool call"))
                continue
            if params["name"] != "read_skill":
                send(_error(identifier, -32602, "unknown tool"))
                continue
            arguments = params["arguments"]
            if not isinstance(arguments, dict) or set(arguments) != {"name"}:
                send(_error(identifier, -32602, "invalid tool arguments"))
                continue
            try:
                tool_calls += 1
                if tool_calls > MAX_TOOL_CALLS:
                    raise SkillReadDenied("probe tool call limit exceeded")
                payload = read_skill(root, arguments["name"])
                result = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                          "isError": False}
            except SkillReadDenied as error:
                result = {"content": [{"type": "text", "text": str(error)}], "isError": True}
        else:
            send(_error(identifier, -32602 if method in {"ping", "tools/list"} else -32601,
                        "invalid params" if method in {"ping", "tools/list"} else "unknown method"))
            continue
        send({"jsonrpc": "2.0", "id": identifier, "result": result})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="absolute operator-selected repository root")
    args = parser.parse_args(argv)
    try:
        root = _validated_root(Path(args.root))
    except (SkillReadDenied, OSError, ValueError):
        # No diagnostics on stdout/stderr: invalid authority simply exits.
        return 2
    try:
        return serve(root, sys.stdin.buffer, sys.stdout.buffer)
    except (BrokenPipeError, OSError):
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
