"""Prepare a product operation from independently approved inputs before starting a worker.

The coordinator owns these reads. They cannot establish native host routing or reads.
"""

from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path

from tools.agent_exchange import Run
from tools.skill_probe_reader import (
    SKILL_NAMES, _checked_stat, _identity, _invalid_constant, _unique_object, _validated_root,
    _windows_opened_path, read_skill,
)


@dataclass(frozen=True)
class Source:
    name: str
    digest: str
    body: str = field(repr=False)


@dataclass(frozen=True)
class Prepared:
    operation: str
    task: str = field(repr=False)
    sources: tuple[Source, ...]
    run: Run
    requires_scope: bool
    routing: str | None = field(default=None, repr=False)
    change_kind: str | None = None


def _document(path: Path, pin: str) -> dict:
    """Verify and parse the same bytes, refusing aliases and changed handles."""
    _validated_root(path.parent)
    info = _checked_stat(path, directory=False)
    expected = _identity(info)
    with path.open("rb") as stream:
        if os.name == "nt" and _windows_opened_path(stream.fileno()) != os.path.normcase(str(path)):
            raise ValueError("Unexpected document location")
        if _identity(os.fstat(stream.fileno())) != expected:
            raise ValueError("Document changed before read")
        raw = stream.read(info.st_size + 1)
        if _identity(os.fstat(stream.fileno())) != expected:
            raise ValueError("Document changed during read")
    _validated_root(path.parent)
    if (_identity(_checked_stat(path, directory=False)) != expected
            or type(pin) is not str or sha256(raw).hexdigest() != pin):
        raise ValueError("Unapproved configuration or lock")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    if type(data) is not dict or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Unsupported document version")
    return data


def _selection(config: dict, operation: str) -> list[str]:
    routes = config.get("operations")
    keys = {"schema_version", "operations", "decision_operations", "routing", "change_kinds"}
    if set(config) - keys or type(routes) is not dict:
        raise ValueError("Expected an operation mapping")
    for key, names in routes.items():
        if (not key or not key.isprintable() or key != key.strip()
                or type(names) is not list or not names
                or any(name not in SKILL_NAMES for name in names) or len(names) != len(set(names))):
            raise ValueError("Expected named operations with distinct canonical Skills")
    protected = config.get("decision_operations", [])
    if (type(protected) is not list or any(type(name) is not str or name not in routes for name in protected)
            or len(set(protected)) != len(protected)):
        raise ValueError("Require distinct configured decision operations")
    if type(operation) is not str or operation not in routes:
        raise ValueError("Unknown operation")
    routing = config.get("routing", {})
    if type(routing) is not dict or any(
        key not in routes or type(intent) is not str or not intent.strip()
        for key, intent in routing.items()
    ):
        raise ValueError("Expected one nonempty routing intent per opted-in operation")
    kinds = config.get("change_kinds", {})
    if type(kinds) is not dict or any(
        key not in routes or value not in ("local", "shared", "published") for key, value in kinds.items()
    ):
        raise ValueError("Unknown change operation or scope")
    return routes[operation]


def _source(root: Path, name: str, files: dict) -> Source:
    path = f".agents/skills/{name}/SKILL.md"
    row = read_skill(root, name)
    body = row.get("body")
    if type(body) is not str or not body.strip():
        raise ValueError("Missing instruction content")
    digest = sha256(body.encode("utf-8")).hexdigest()
    if (row.get("skill") != name or row.get("path") != f"<repo>/{path}"
            or row.get("body_sha256") != digest or files.get(path) != digest):
        raise ValueError("Unapproved instruction source")
    return Source(name, digest, body)


def _sources(root: Path, names, lock_sha256: str) -> tuple[Source, ...]:
    try:
        root = _validated_root(root)
        release = _validated_root(root / "release")
        path = release / "base-lock.json"
        try:
            path.lstat()
        except FileNotFoundError:
            path = release / "lock.json"
        lock = _document(path, lock_sha256)
        if lock.get("algorithm") != "sha256" or type(lock.get("files")) is not dict:
            raise ValueError("Invalid release lock")
        return tuple(_source(root, name, lock["files"]) for name in names)
    except (OSError, UnicodeError, RecursionError):
        raise ValueError("Invalid or unavailable instruction inventory") from None


def metadata(root: Path, lock_sha256: str) -> dict[str, bytes]:
    """Project only reviewed front matter. Never synthesize or edit a description."""
    catalog = {}
    for source in _sources(root, SKILL_NAMES, lock_sha256):
        lines = source.body.encode().splitlines(keepends=True)
        if not lines or lines[0].rstrip(b"\r\n") != b"---":
            raise ValueError("Missing metadata")
        # The public contract permits exactly name and description, one line each.
        if (len(lines) < 4 or lines[3].rstrip(b"\r\n") != b"---"
                or not any(s.strip() == b"name: " + source.name.encode() for s in lines[1:3])
                or not any(s.startswith(b"description: ") and s.removeprefix(b"description: ").strip() for s in lines[1:3])):
            raise ValueError("Invalid Skill metadata")
        catalog[f".agents/skills/{source.name}/SKILL.md"] = b"".join(lines[:4])
    return catalog


def prepare(root: Path, *, operation: str, task: str, lock_sha256: str, config_sha256: str) -> Prepared:
    """Call with trusted pins from outside the checkout. Never derive them from unreviewed files."""
    if type(task) is not str or not task.strip():
        raise ValueError("Expected a task")
    try:
        root = _validated_root(root)
        config = _document(root / "config/prepared-operations.json", config_sha256)
        names = _selection(config, operation)
        sources = _sources(root, names, lock_sha256)
        identity = [operation, task, config_sha256, lock_sha256, [(s.name, s.digest) for s in sources]]
        pin = sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    except (OSError, UnicodeError, RecursionError):
        raise ValueError("Invalid or unavailable preparation input") from None
    required = "verification-before-completion" in names or operation in config.get("decision_operations", ())
    return Prepared(operation, task, sources, Run.new(pin, lock_sha256), required,
                    config.get("routing", {}).get(operation), config.get("change_kinds", {}).get(operation))
