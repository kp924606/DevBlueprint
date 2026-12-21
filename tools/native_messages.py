"""Check native answer boundaries independently of tool and Skill validation."""

from dataclasses import dataclass, field
import json


@dataclass(frozen=True)
class Messages:
    """Raw text is private. Only the problem codes are safe for diagnostics."""

    texts: tuple[str, ...] = field(repr=False)
    terminal: str | None = field(repr=False)
    problems: tuple[str, ...]


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate-key")
    return obj


def _invalid_constant(_):
    raise ValueError("non-json-constant")


def _failed(obj):
    failures = ("error", "failed", "failure", "cancelled", "canceled")
    return (obj.get("error") is not None or obj.get("is_error", False) is not False
            or obj.get("isError", False) is not False
            or obj.get("status") in failures or obj.get("subtype") in failures)


def _partial(obj):
    return (obj.get("subtype") in ("partial", "delta") or obj.get("status") in ("partial", "delta")
            or any(obj.get(key, False) is not False for key in ("partial", "is_partial", "isPartial")))


def _events(stdout, problems):
    # JSONL uses LF. Unicode line separators inside literal text are data.
    identities = {}
    for line in stdout.split("\n"):
        if not line.strip(" \t\r"):
            continue
        try:
            row = json.loads(line, object_pairs_hook=_unique, parse_constant=_invalid_constant)
        except (ValueError, RecursionError):
            problems.append("invalid-json")
            continue
        if not isinstance(row, dict) or not isinstance(row.get("type"), str):
            problems.append("invalid-event")
            continue
        if _failed(row):
            problems.append("host-error")
        for field_name in ("session_id", "thread_id", "turn_id"):
            if field_name in row:
                key = row[field_name]
                if not isinstance(key, str) or not key.strip() or identities.setdefault(field_name, key) != key:
                    problems.append("invalid-session-identity")
        yield row


def _cursor_envelope(row):
    """Only native tool_call.readToolCall may supply a read. Reject shadow calls."""
    call = row.get("tool_call")
    if row["type"] == "tool_call":
        identifier = row.get("call_id")
        if (not isinstance(identifier, str) or not identifier.strip()
                or row.get("subtype") not in ("started", "completed")
                or not isinstance(call, dict) or call.get("toolCallId", identifier) != identifier
                or not isinstance(call.get("readToolCall"), dict) or _failed(call)):
            return False
        read = call["readToolCall"]
        if _failed(read) or not isinstance(read.get("args"), dict):
            return False
    elif "tool_call" in row or row["type"] == "tool_result":
        return False
    stack = [row]
    while stack:
        value = stack.pop()
        if isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, dict):
            for key, child in value.items():
                if key.casefold().replace("_", "").replace("-", "").endswith("toolcall"):
                    if not ((value is row and key == "tool_call") or (value is call and key == "readToolCall")):
                        return False
                stack.append(child)
    return True


def _cursor(events, texts, problems):
    terminal = None
    ended = False
    for row in events:
        kind = row["type"]
        msg = row.get("message")
        if ended:
            problems.append("after-terminal")
        if not _cursor_envelope(row):
            problems.append("invalid-tool-envelope")
        if kind == "assistant":
            content = msg.get("content") if isinstance(msg, dict) else None
            if (not isinstance(content, list) or not content
                    or _partial(row) or _partial(msg) or _failed(msg)
                    or msg.get("role", "assistant") != "assistant"
                    or row.get("role", "assistant") != "assistant"
                    or "text" in row or "text" in msg
                    or not all(isinstance(b, dict) and b.get("type") == "text"
                               and isinstance(b.get("text"), str)
                               and not _failed(b) and not _partial(b) for b in content)):
                problems.append("invalid-assistant")
                continue
            text = "".join(block["text"] for block in content)
            if text.strip():
                texts.append(text)
        elif kind == "result":
            ended = True
            result = row.get("result")
            if row.get("subtype") != "success" or _partial(row) or not isinstance(result, str) or not result.strip():
                problems.append("invalid-terminal")
            elif terminal is None:
                terminal = result
                if not texts:
                    problems.append("terminal-before-assistant")
        elif kind not in {"user", "system", "tool_call", "thinking", "status", "progress"}:
            problems.append("ambiguous-output")
        if kind != "assistant" and (
            row.get("role") == "assistant"
            or isinstance(msg, dict) and (msg.get("role") == "assistant"
                                          or kind != "user" and ("content" in msg or "text" in msg))
        ):
            problems.append("misplaced-assistant")
    return terminal


def _codex(events, texts, problems):
    phase = "thread.started"
    identity = None
    prefix = ""
    seen_items = set()
    for row in events:
        kind = row["type"]
        if kind in {"thread.started", "turn.started", "turn.completed"}:
            if kind != phase or "item" in row:
                problems.append("invalid-turn")
                continue
            if kind == "turn.completed" and not texts:
                problems.append("terminal-before-assistant")
            phase = {"thread.started": "turn.started", "turn.started": "turn.completed",
                     "turn.completed": "ended"}[kind]
            continue
        item = row.get("item")
        if (phase != "turn.completed" or kind not in {"item.started", "item.updated", "item.completed"}
                or not isinstance(item, dict) or not isinstance(item.get("type"), str)):
            problems.append("invalid-turn-item")
            continue
        key = item.get("id")
        if not isinstance(key, str) or not key.strip():
            problems.append("invalid-item-identity")
            continue
        if kind == "item.started" and key in seen_items:
            problems.append("duplicate-item-start")
        seen_items.add(key)
        if _failed(item):
            problems.append("item-error")
        if item["type"] != "agent_message":
            if item["type"] not in {"mcp_tool_call", "reasoning"}:
                problems.append("ambiguous-output")
            continue
        text = item.get("text")
        if (not isinstance(text, str) or kind == "item.completed" and _partial(item)
                or item.get("role", "assistant") != "assistant"):
            problems.append("invalid-assistant")
            continue
        if identity is not None and (key != identity or kind == "item.started" or texts):
            problems.append("invalid-message-lifecycle")
        identity = key
        if not text.startswith(prefix):
            problems.append("replaced-visible-text")
        prefix = text
        if kind == "item.completed":
            if text.strip():
                texts.append(text)
            else:
                problems.append("empty-assistant")
    return texts[0] if phase == "ended" and len(texts) == 1 else None


def inspect_messages(host: str, stdout: str) -> Messages:
    """Require one complete, byte-faithful answer. Check tool timing separately."""
    if host not in ("codex", "cursor") or not isinstance(stdout, str):
        return Messages((), None, ("unsupported-stream",))
    texts: list[str] = []
    problems: list[str] = []
    read = _cursor if host == "cursor" else _codex
    terminal = read(_events(stdout, problems), texts, problems)
    if len(texts) != 1:
        problems.append("assistant-count")
    if terminal is None:
        problems.append("missing-terminal")
    elif any(text != terminal for text in texts):
        problems.append("assistant-terminal-mismatch")
    try:
        for text in (*texts, terminal or ""):
            text.encode("utf-8")
    except UnicodeEncodeError:
        problems.append("non-utf8-text")
    return Messages(tuple(texts), terminal, tuple(dict.fromkeys(problems)))
