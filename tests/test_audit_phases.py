"""Independent installation observations cannot grant formal release credit."""

import subprocess

from tools import audit


def test_missing_receipts_leave_only_local_installation_evidence(clean_release):
    report = audit._release_runtime_checks(clean_release, True)
    assert report["suite_status"] == "blocked"
    assert "host-smoke.json" in report["diagnostic"]
    assert report["local_bootstrap"] == {
        "status": "passed", "installed": True, "overwrite_guard": True, "nested_guard": True,
    }
    assert not report["clean_core_tests"]
    assert not report["bootstrap_success"] and not report["bootstrap_guards"]


def test_failed_installation_does_not_hide_missing_receipts(clean_release, monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("installation unavailable")

    monkeypatch.setattr(audit, "bootstrap", unavailable)
    report = audit._release_runtime_checks(clean_release, True)
    assert report["local_bootstrap"]["status"] == "failed"
    assert "installation unavailable" in report["diagnostic"]
    assert "host-smoke.json" in report["diagnostic"]
    assert not report["bootstrap_success"] and not report["bootstrap_guards"]


def test_aborted_suite_cannot_contaminate_or_authorize_bootstrap(clean_release, monkeypatch):
    def timeout(source, junit):
        (source / "README.md").write_bytes(b"interrupted test")
        raise subprocess.TimeoutExpired("pytest", 180)

    monkeypatch.setattr(audit, "materialize_evidence", lambda *_: None)
    monkeypatch.setattr(audit.clean_suite, "run", timeout)
    report = audit._release_runtime_checks(clean_release, True)
    assert report["suite_status"] == "failed"
    assert "TimeoutExpired" in report["diagnostic"]
    assert report["local_bootstrap"]["status"] == "passed"
    assert not report["clean_core_tests"]
    assert not report["bootstrap_success"] and not report["bootstrap_guards"]
