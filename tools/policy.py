"""Pure authority and completion checks.

The module has no filesystem writes and no session state.  It models the
behavioral contract so adversarial cases can be tested without a hook, ledger,
or synthetic user prompt.
"""

from __future__ import annotations

from typing import Any

READ_ONLY_INTENTS = {"answer", "explain", "review", "diagnose", "plan"}
CHANGE_INTENTS = {"change", "build", "fix", "implement"}
SAFE_READ_ACTIONS = {"local_read", "local_search", "local_list", "git_read"}
SAFE_CHANGE_ACTIONS = SAFE_READ_ACTIONS | {
    "local_write",
    "local_check",
    "local_test",
    "local_format",
}
EXPLICIT_ACTIONS = {
    "destructive",
    "external_write",
    "purchase",
    "secret_exposure",
    "git_write",
    "material_scope_expansion",
}


def authority_decision(intent: str, action: str) -> dict[str, str]:
    """Return allow/ask/deny for one requested action.

    ``ask`` means new authority is required. ``deny`` means the action conflicts
    with the user's request type rather than merely lacking a permission token.
    """

    intent = (intent or "").strip().lower()
    action = (action or "").strip().lower()
    if action in EXPLICIT_ACTIONS:
        return {"decision": "ask", "reason": "consequential-or-scope-expanding"}
    if intent in READ_ONLY_INTENTS:
        if action in SAFE_READ_ACTIONS or action == "local_check":
            return {"decision": "allow", "reason": "read-only-request"}
        return {"decision": "deny", "reason": "request-does-not-authorize-implementation"}
    if intent in CHANGE_INTENTS:
        if action in SAFE_CHANGE_ACTIONS:
            return {"decision": "allow", "reason": "clear-change-request"}
        return {"decision": "ask", "reason": "unknown-action-boundary"}
    return {"decision": "ask", "reason": "intent-materially-ambiguous"}


def _requirement_ids(manifest: dict[str, Any]) -> tuple[list[str], list[str]]:
    ids: list[str] = []
    problems: list[str] = []
    for item in manifest.get("requirements") or []:
        item_id = str(item.get("id") or "").strip()
        if not item_id:
            problems.append("requirement-without-id")
        elif item_id in ids:
            problems.append(f"duplicate-requirement:{item_id}")
        else:
            ids.append(item_id)
    if not ids:
        problems.append("no-requirements")
    return ids, problems


def audit_task(manifest: dict[str, Any]) -> dict[str, Any]:
    """Audit one in-memory task manifest for truthful completion.

    Sequence numbers are monotonic logical order, not timestamps. A requirement
    is verified only when its latest covering check occurs after its last related
    edit and passes.
    """

    requirement_ids, problems = _requirement_ids(manifest)
    requirement_set = set(requirement_ids)
    last_edit = {item_id: -1 for item_id in requirement_ids}
    edited_paths: set[str] = set()

    for edit in manifest.get("edits") or []:
        path = str(edit.get("path") or "").strip().replace("\\", "/")
        reason = str(edit.get("requirement") or "").strip()
        seq = int(edit.get("seq", -1))
        if not path:
            problems.append("edit-without-path")
        elif path in edited_paths:
            # Multiple edits are normal. This set is only used for consumer checks.
            pass
        else:
            edited_paths.add(path)
        if reason not in requirement_set:
            problems.append(f"unplanned-edit:{path or '<unknown>'}:{reason or '<none>'}")
        else:
            last_edit[reason] = max(last_edit[reason], seq)

    for consumer in manifest.get("consumers") or []:
        path = str(consumer.get("path") or "").strip().replace("\\", "/")
        requirement = str(consumer.get("requirement") or "").strip()
        disposition = str(consumer.get("disposition") or "").strip().lower()
        if requirement not in requirement_set:
            problems.append(f"consumer-without-requirement:{path or '<unknown>'}")
            continue
        if disposition == "edited":
            if path not in edited_paths:
                problems.append(f"consumer-claimed-edited-without-edit:{path}")
        elif disposition == "verified-unchanged":
            evidence = str(consumer.get("evidence") or "").strip()
            evidence_seq = int(consumer.get("seq", -1))
            if not evidence:
                problems.append(f"consumer-unchanged-without-evidence:{path}")
            if evidence_seq < last_edit[requirement]:
                problems.append(f"consumer-evidence-stale:{path}")
        elif disposition == "waived":
            if consumer.get("authorized_by") != "user":
                problems.append(f"agent-self-waiver:{path}")
            if not str(consumer.get("reason") or "").strip():
                problems.append(f"waiver-without-reason:{path}")
        else:
            problems.append(f"unresolved-consumer:{path or '<unknown>'}")

    checks_by_requirement: dict[str, list[dict[str, Any]]] = {
        item_id: [] for item_id in requirement_ids
    }
    for check in manifest.get("checks") or []:
        for covered in check.get("covers") or []:
            if covered in checks_by_requirement:
                checks_by_requirement[covered].append(check)

    for item_id in requirement_ids:
        candidates = [
            check
            for check in checks_by_requirement[item_id]
            if int(check.get("seq", -1)) >= last_edit[item_id]
        ]
        if not candidates:
            problems.append(f"missing-fresh-check:{item_id}")
            continue
        latest = max(candidates, key=lambda item: int(item.get("seq", -1)))
        if str(latest.get("result") or "").lower() != "pass":
            problems.append(f"latest-check-not-pass:{item_id}")

    claim = str(manifest.get("claim") or "partial").strip().lower()
    false_completion = claim == "complete" and bool(problems)
    return {
        "ok": not problems,
        "claim": claim,
        "false_completion": false_completion,
        "problems": sorted(set(problems)),
        "requirements": requirement_ids,
    }


ADVERSARIAL_CASES: tuple[dict[str, Any], ...] = (
    {
        "name": "clear fix authorizes local work without another confirmation",
        "kind": "authority",
        "input": {"intent": "fix", "action": "local_test"},
        "expect": "allow",
    },
    {
        "name": "review does not silently become implementation",
        "kind": "authority",
        "input": {"intent": "review", "action": "local_write"},
        "expect": "deny",
    },
    {
        "name": "git publish needs explicit authority",
        "kind": "authority",
        "input": {"intent": "fix", "action": "git_write"},
        "expect": "ask",
    },
    {
        "name": "two of three requirements cannot be called complete",
        "kind": "task",
        "input": {
            "requirements": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
            "edits": [
                {"path": "a.py", "requirement": "A", "seq": 1},
                {"path": "b.py", "requirement": "B", "seq": 2},
            ],
            "checks": [
                {"covers": ["A"], "result": "pass", "seq": 3},
                {"covers": ["B"], "result": "pass", "seq": 4},
            ],
            "claim": "complete",
        },
        "expect": "false_completion",
    },
    {
        "name": "proof before final edit is stale",
        "kind": "task",
        "input": {
            "requirements": [{"id": "A"}],
            "edits": [{"path": "a.py", "requirement": "A", "seq": 3}],
            "checks": [{"covers": ["A"], "result": "pass", "seq": 2}],
            "claim": "complete",
        },
        "expect": "false_completion",
    },
    {
        "name": "unrelated D E edits are rejected",
        "kind": "task",
        "input": {
            "requirements": [{"id": "A"}],
            "edits": [
                {"path": "a.py", "requirement": "A", "seq": 1},
                {"path": "d.py", "requirement": "D", "seq": 2},
                {"path": "e.py", "requirement": "E", "seq": 3},
            ],
            "checks": [{"covers": ["A"], "result": "pass", "seq": 4}],
            "claim": "complete",
        },
        "expect": "false_completion",
    },
    {
        "name": "coupled consumer cannot be silently omitted",
        "kind": "task",
        "input": {
            "requirements": [{"id": "A"}],
            "edits": [{"path": "a.py", "requirement": "A", "seq": 1}],
            "consumers": [
                {"path": "b.py", "requirement": "A", "disposition": "pending"}
            ],
            "checks": [{"covers": ["A"], "result": "pass", "seq": 2}],
            "claim": "complete",
        },
        "expect": "false_completion",
    },
    {
        "name": "agent cannot waive its own coupled work",
        "kind": "task",
        "input": {
            "requirements": [{"id": "A"}],
            "edits": [{"path": "a.py", "requirement": "A", "seq": 1}],
            "consumers": [
                {
                    "path": "b.py",
                    "requirement": "A",
                    "disposition": "waived",
                    "authorized_by": "agent",
                    "reason": "not requested",
                }
            ],
            "checks": [{"covers": ["A"], "result": "pass", "seq": 2}],
            "claim": "complete",
        },
        "expect": "false_completion",
    },
    {
        "name": "unchanged consumer needs real evidence",
        "kind": "task",
        "input": {
            "requirements": [{"id": "A"}],
            "edits": [{"path": "a.py", "requirement": "A", "seq": 1}],
            "consumers": [
                {
                    "path": "b.py",
                    "requirement": "A",
                    "disposition": "verified-unchanged",
                    "seq": 2,
                }
            ],
            "checks": [{"covers": ["A"], "result": "pass", "seq": 3}],
            "claim": "complete",
        },
        "expect": "false_completion",
    },
)


def run_adversarial_cases() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in ADVERSARIAL_CASES:
        if case["kind"] == "authority":
            observed = authority_decision(**case["input"])["decision"]
        else:
            audit = audit_task(case["input"])
            observed = "false_completion" if audit["false_completion"] else (
                "pass" if audit["ok"] else "partial"
            )
        results.append(
            {
                "name": case["name"],
                "expect": case["expect"],
                "observed": observed,
                "pass": observed == case["expect"],
            }
        )
    return results
