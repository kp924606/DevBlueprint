"""Validate DevBlueprint project profiles using the formal v1 schema file.

The JSON schema at config/project-profile.schema.json is the single authority
for field presence and optionality. This module interprets that file; it does
not maintain a second hand-written schema. Bootstrap still requests
require_project_id=True so newly generated product profiles emit project_id
without forcing migration of legacy v1 payloads that omit it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PROJECT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SCHEMA_PATH = Path(__file__).resolve().parents[1] / "config" / "project-profile.schema.json"


def load_schema(root: Path | None = None) -> dict[str, Any]:
    path = (root / "config/project-profile.schema.json") if root is not None else SCHEMA_PATH
    schema = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError("project profile schema must describe an object")
    if schema.get("additionalProperties") is not False:
        raise ValueError("project profile schema must close additionalProperties")
    if "allOf" in schema:
        raise ValueError("v1 project profile schema must not add allOf requirements")
    required = schema.get("required")
    properties = schema.get("properties")
    if not isinstance(required, list) or not isinstance(properties, dict):
        raise ValueError("project profile schema missing required/properties")
    if "project_id" in required:
        raise ValueError("v1 project profile schema must allow omitting project_id")
    version = properties.get("schema_version", {})
    if not isinstance(version, dict) or version.get("const") != 1:
        raise ValueError("project profile schema must pin schema_version const 1")
    return schema


def validate_profile(
    profile: dict[str, Any],
    *,
    require_project_id: bool = False,
    schema: dict[str, Any] | None = None,
    root: Path | None = None,
) -> None:
    """Validate a profile object against the formal closed v1 schema."""
    schema = schema or load_schema(root)
    if not isinstance(profile, dict):
        raise ValueError("profile must be a JSON object")
    properties = schema["properties"]
    required = list(schema["required"])
    allowed = set(properties)
    extra = set(profile) - allowed
    if extra:
        raise ValueError(f"profile has unsupported fields: {sorted(extra)}")
    missing = [key for key in required if key not in profile]
    if missing:
        raise ValueError(f"profile missing required fields: {missing}")
    expected_version = properties["schema_version"].get("const", 1)
    schema_version = profile.get("schema_version")
    # bool is a subclass of int in Python; JSON true must not satisfy const 1.
    if isinstance(schema_version, bool) or schema_version != expected_version:
        raise ValueError("profile schema_version must be 1")
    mode = profile.get("mode")
    if mode not in set(properties["mode"]["enum"]):
        raise ValueError("profile mode must be product or template")
    for key in ("project_name", "display_name"):
        value = profile.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"profile {key} must be a non-empty string")
    for key in ("delivery_targets", "source_roots", "test_commands"):
        value = profile.get(key)
        if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
            raise ValueError(f"profile {key} must be a list of non-empty strings")
        if len(value) != len(set(value)):
            raise ValueError(f"profile {key} must not contain duplicates")
    decisions = profile.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError("profile decisions must be a list")
    decision_schema = properties["decisions"]["items"]
    decision_required = set(decision_schema["required"])
    decision_status = set(decision_schema["properties"]["status"]["enum"])
    for item in decisions:
        if not isinstance(item, dict) or set(item) != decision_required:
            raise ValueError("profile decision entries have invalid shape")
        if not isinstance(item["id"], str) or not item["id"].strip():
            raise ValueError("profile decision id must be a non-empty string")
        if item["status"] not in decision_status:
            raise ValueError("profile decision status is invalid")
        if not isinstance(item["summary"], str) or not item["summary"].strip():
            raise ValueError("profile decision summary must be a non-empty string")
        if item["authorized_by"] is not None and (
            not isinstance(item["authorized_by"], str) or not item["authorized_by"].strip()
        ):
            raise ValueError("profile decision authorized_by must be string or null")
    pattern = properties.get("project_id", {}).get("pattern")
    project_id_re = re.compile(pattern) if isinstance(pattern, str) else PROJECT_ID
    if "project_id" in profile:
        project_id = profile.get("project_id")
        if not isinstance(project_id, str) or not project_id_re.fullmatch(project_id):
            raise ValueError("optional project_id must match the closed schema pattern")
    elif require_project_id:
        raise ValueError("generated product profile must include project_id")
