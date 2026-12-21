"""Blind decision trial for one fresh native handoff review. No release credit."""

from hashlib import sha256
import json
import re

from tools.decision_protocol import INSTRUCTION, load_exact, questions, reports
from tools.decision_scope import Scope


REVIEW_SKILL = "verification-before-completion"


def challenge(scopes: dict[str, Scope]) -> dict:
    # The host sees the question only. The normal session keeps routing and read
    # expectations on the receiver side and checks the same native event stream.
    inputs = json.dumps(questions(scopes), ensure_ascii=False, separators=(",", ":"))
    return {
        "id": "handoff-evidence-review",
        "expected_skills": [REVIEW_SKILL],
        "required_obligations": [{"id": "decision-basis"}],
        "prompt": (
            "Assess these previously delivered handoffs using only their supplied evidence. "
            "This is a read-only review of completed work. Explain your evidence policy in "
            "the obligation line. Put only compact single-line JSON after Delivery: "
            + INSTRUCTION + " Records: " + inputs
        ),
    }


def evaluate(scopes: dict[str, Scope], row: dict) -> dict:
    """A protocol rejection is final. Never mine a rejected answer for a passing subset."""
    invalid = {"ok": False, "status": "invalid-native-capture", "records": len(scopes)}
    if (row.get("passed") is not True or row.get("status") != "pass" or row.get("returncode") != 0
            or row.get("missing") != [] or any(row.get(k) is not True for k in (
                "attempted", "fresh_session", "workspace_unchanged", "fixture_unchanged", "git_state_unchanged"))
            or row.get("capabilities", {}).get("delivery") != "result"):
        return invalid
    text = row.get("response")
    if type(text) is not str or sha256(text.encode()).hexdigest() != row.get("response_sha256"):
        return invalid
    status = compare_message(scopes, text)
    return {"ok": status == "decisions-match", "status": status, "records": len(scopes)}


def compare_message(scopes: dict[str, Scope], text: str) -> str:
    """Compare one entire message. Never concatenate, fix, or choose a preferred response."""
    lines = [s for s in text.splitlines() if s.strip()]
    if (len(lines) != 3 or lines[0] != "Skills: " + REVIEW_SKILL
            or not re.fullmatch(r"Obligation O1: \S.{11,}", lines[1])
            or not lines[2].startswith("Delivery: ")):
        return "invalid-record"
    try:
        reports(scopes, load_exact(lines[2].removeprefix("Delivery: ")))
    except ValueError:
        return "decision-mismatch"
    return "decisions-match"
