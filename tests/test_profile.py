import json
from pathlib import Path

import pytest

from tools.bootstrap import bootstrap
from tools.profile import load_schema, validate_profile
from tools.release import verify_lock

ROOT = Path(__file__).resolve().parents[1]


def _legacy_product_without_project_id() -> dict:
    return {
        "schema_version": 1,
        "mode": "product",
        "project_name": "LegacyApp",
        "display_name": "Legacy App",
        "delivery_targets": [],
        "source_roots": [],
        "test_commands": ["python -m pytest -q"],
        "decisions": [],
    }


def test_v1_schema_allows_product_profile_without_project_id():
    schema = load_schema(ROOT)
    assert "allOf" not in schema
    assert "project_id" in schema["properties"]
    assert "project_id" not in schema["required"]
    profile = _legacy_product_without_project_id()
    validate_profile(profile)
    validate_profile(profile, require_project_id=False)


def test_v1_schema_rejects_invalid_optional_project_id_when_present():
    profile = _legacy_product_without_project_id()
    profile["project_id"] = "../evil"
    with pytest.raises(ValueError, match="project_id"):
        validate_profile(profile)


def test_schema_version_bool_true_is_not_accepted_as_const_one():
    profile = _legacy_product_without_project_id()
    profile["schema_version"] = True
    with pytest.raises(ValueError, match="schema_version"):
        validate_profile(profile)


def test_generated_require_project_id_still_enforced_for_bootstrap(tmp_path):
    assert verify_lock(ROOT)["ok"]
    destination = tmp_path / "generated-product"
    bootstrap(
        ROOT,
        destination,
        project_id="generated-product",
        project_name="GeneratedProduct",
        display_name="Generated Product",
    )
    profile = json.loads((destination / ".project-profile.json").read_text(encoding="utf-8"))
    validate_profile(profile, require_project_id=True)
    assert profile["project_id"] == "generated-product"
    with pytest.raises(ValueError, match="must include project_id"):
        validate_profile(_legacy_product_without_project_id(), require_project_id=True)
