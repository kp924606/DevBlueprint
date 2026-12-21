"""The release suite always uses the complete inventory and one wall-clock budget."""

import os
import sys

import pytest

from tools import clean_suite


@pytest.mark.parametrize("workers", [1, 2, 4])
def test_every_execution_mode_keeps_the_full_suite_and_one_deadline(workers, tmp_path):
    command = clean_suite.command(tmp_path / "all.xml", workers)
    assert command[:3] == [sys.executable, "-m", "pytest"]
    assert command[-1] == "tests"
    assert not set(command).intersection({"-k", "--deselect", "--lf", "-x", "--ignore"})
    assert clean_suite.TIMEOUT_SECONDS == 180
    if workers == 1:
        assert "-n" not in command
    else:
        assert command[command.index("-n") + 1] == str(workers)
        assert "--dist=loadfile" in command
        assert "--max-worker-restart=0" in command


@pytest.mark.parametrize("invalid", ["0", "-1", "all", "1 --lf", "5"])
def test_invalid_test_budget_rejected_before_launch(invalid):
    with pytest.raises(ValueError):
        clean_suite.worker_count(invalid, cpus=8, parallel=True)


def test_clean_worker_budget_respects_cpu_and_installed_tools():
    assert clean_suite.worker_count("", cpus=16, parallel=True) == 3
    assert clean_suite.worker_count("", cpus=1, parallel=True) == 1
    assert clean_suite.worker_count("", cpus=8, parallel=False) == 1
    assert clean_suite.worker_count("2", cpus=8, parallel=True) == 2
    with pytest.raises(ValueError):
        clean_suite.worker_count("2", cpus=8, parallel=False)


def test_external_selection_cannot_narrow_the_release_suite(monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k one_case --lf")
    environment = clean_suite.environment()
    assert "PYTEST_ADDOPTS" not in environment
    assert os.environ["PYTEST_ADDOPTS"] == "-k one_case --lf"
    assert environment["DEVBLUEPRINT_AUDIT_CLEAN_COPY"] == "1"
    assert environment["SAMPLEV3_AUDIT_CLEAN_COPY"] == "1"
