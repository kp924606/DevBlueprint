from tools.policy import audit_task, run_adversarial_cases


def test_adversarial_contract_cases_all_pass():
    results = run_adversarial_cases()
    assert results
    assert all(item["pass"] for item in results), results


def test_complete_task_requires_fresh_full_coverage():
    report = audit_task(
        {
            "requirements": [{"id": "A"}, {"id": "B"}],
            "edits": [
                {"path": "a.py", "requirement": "A", "seq": 1},
                {"path": "b.py", "requirement": "B", "seq": 2},
            ],
            "consumers": [
                {
                    "path": "b.py",
                    "requirement": "B",
                    "disposition": "edited",
                }
            ],
            "checks": [
                {"covers": ["A", "B"], "result": "pass", "seq": 3},
            ],
            "claim": "complete",
        }
    )
    assert report["ok"] is True
    assert report["false_completion"] is False

