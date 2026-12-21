"""Accept one native product answer from a worker with no tool calls."""

import json

from tools.native_messages import inspect_messages


_IDS = {"type", "id", "uuid", "thread_id", "turn_id", "session_id", "request_id",
        "model_call_id", "message_id", "timestamp", "timestamp_ms", "timestampMs"}
_CURSOR = {
    "system": {"cwd", "model", "apiKeySource", "permissionMode", "version"},
    "user": set(),
    "thinking": {"text", "duration_ms"},
    "status": {"message"},
    "progress": {"message"},
    "assistant": {"role", "model"},
    "result": {"result", "duration_ms", "duration_api_ms", "num_turns", "total_cost_usd", "model"},
}


def _flat(obj, keys):
    return (isinstance(obj, dict) and obj.keys() <= keys
            and all(not isinstance(value, (dict, list)) for value in obj.values()))


def _usage(obj):
    return isinstance(obj, dict) and all(
        key.lower().endswith(("tokens", "tokencount")) and type(n) is int and 0 <= n < 2**64
        for key, n in obj.items()
    )


def _cursor(rows):
    seen = set()
    for row in rows:
        kind = row["type"]
        if kind not in _CURSOR:
            return False
        if kind in ("system", "user", "assistant"):
            if kind in seen or "assistant" in seen or (kind == "system" and "user" in seen):
                return False
            seen.add(kind)
        if kind not in ("system", "result") and row.get("subtype") not in (
            None, "started", "completed", "delta", "thinking", "progress",
        ):
            return False
        if kind == "system":
            if row.get("subtype") != "init" or row.pop("parent_tool_use_id", None) is not None:
                return False
            for key in ("mcpServers", "mcp_servers", "tools"):
                names = row.pop(key, [])
                if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
                    return False
        elif kind in ("user", "assistant"):
            msg = row.pop("message", None)
            if not isinstance(msg, dict) or msg.get("role", kind) != kind:
                return False
            blocks = msg.pop("content", [])
            if not (_flat(msg, {"id", "role", "model"}) and isinstance(blocks, list) and all(
                _flat(block, {"type", "text"}) and block.get("type") == "text"
                and isinstance(block.get("text"), str) for block in blocks
            )):
                return False
        elif kind == "result" and not _usage(row.pop("usage", {})):
            return False
        if not _flat(row, _IDS | {"subtype", "is_error", "isError"} | _CURSOR[kind]):
            return False
    return "assistant" in seen


def _codex(rows):
    identities = {}
    finished = set()
    for row in rows:
        kind = row["type"]
        if kind in ("item.started", "item.updated", "item.completed"):
            item = row.pop("item")
            key, category = item["id"], item["type"]
            status = "completed" if kind == "item.completed" else "in_progress"
            if (category not in ("reasoning", "agent_message")
                    or key in finished or identities.setdefault(key, category) != category
                    or not _flat(item, {"id", "type", "text", "role", "phase", "status"})
                    or not isinstance(item.get("text"), str)
                    or item.get("status", status) != status
                    or item.get("phase") not in (None, "final_answer")
                    or item.get("role", "assistant") != "assistant"):
                return False
            if kind == "item.completed":
                finished.add(key)
        elif kind == "turn.completed":
            if not _usage(row.pop("usage", {})):
                return False
        elif kind not in ("thread.started", "turn.started"):
            return False
        if not _flat(row, _IDS):
            return False
    return identities.keys() == finished


def answer(host: str, stdout: str) -> str:
    """Return the original terminal text. The caller checks exit code and stderr."""
    messages = inspect_messages(host, stdout)
    if not messages.problems and messages.terminal is not None:
        # inspect_messages already checked JSON, duplicates, sessions and lifecycle.
        # Apply a narrower event grammar here. Even a successful read is a violation.
        rows = (json.loads(line) for line in stdout.split("\n") if line.strip(" \t\r"))
        validate = _cursor if host == "cursor" else _codex
        if validate(rows):
            return messages.terminal
    raise ValueError("Expected one complete answer without tools")
