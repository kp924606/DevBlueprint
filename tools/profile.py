"""Validate DevBlueprint project profiles against the closed v1 schema rules."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PROJECT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
REQUIRED_BASE = (
    "schema_version",
    "mode",
    "project_name",
    "display_name",
    "delivery_targets",
    "source_roots",
    "test_commands",
    "decisions",
)


def load_schema(root: Path) -> dict[str, Any]:
    return json.loads((root / "config/project-profile.schema.json").read_text(encoding="utf-8"))


def validate_profile(profile: dict[str, Any], *, require_project_id: bool | None = None) -> None:
    """Validate a profile object.

    Generated product profiles must include project_id. Legacy v1 template-shaped
    profiles without project_id remain readable when require_project_id=False.
    """
    if not isinstance(profile, dict):
        raise ValueError("profile must be a JSON object")
    extra = set(profile) - {
        *REQUIRED_BASE,
        "project_id",
    }
    if extra:
        raise ValueError(f"profile has unsupported fields: {sorted(extra)}")
    missing = [key for key in REQUIRED_BASE if key not in profile]
    if missing:
        raise ValueError(f"profile missing required fields: {missing}")
    if profile.get("schema_version") != 1:
        raise ValueError("profile schema_version must be 1")
    mode = profile.get("mode")
    if mode not in {"product", "template"}:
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
    for item in decisions:
        if not isinstance(item, dict) or set(item) != {"id", "status", "summary", "authorized_by"}:
            raise ValueError("profile decision entries have invalid shape")
        if not isinstance(item["id"], str) or not item["id"].strip():
            raise ValueError("profile decision id must be a non-empty string")
        if item["status"] not in {"proposed", "approved", "rejected", "superseded"}:
            raise ValueError("profile decision status is invalid")
        if not isinstance(item["summary"], str) or not item["summary"].strip():
            raise ValueError("profile decision summary must be a non-empty string")
        if item["authorized_by"] is not None and (
            not isinstance(item["authorized_by"], str) or not item["authorized_by"].strip()
        ):
            raise ValueError("profile decision authorized_by must be string or null")
    needs_project_id = mode == "product" if require_project_id is None else require_project_id
    if needs_project_id:
        project_id = profile.get("project_id")
        if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
            raise ValueError("product profile project_id must match the closed schema pattern")
    elif "project_id" in profile:
        project_id = profile.get("project_id")
        if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
            raise ValueError("optional project_id must match the closed schema pattern")
