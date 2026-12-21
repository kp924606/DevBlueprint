"""Observe a real subprocess, retained bytes and a database across restarts."""

from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

import pytest

from tools.delivery import Check, Task, Observation, assess, resume
from tools.product_acceptance import Journey, Step, journey_issues


@pytest.mark.parametrize("project,role", [("orchard", "grower"), ("採購", "auditor")])
def test_cross_process_delivery_and_retained_proof(project, role, tmp_path):
    check = Check("export", role, "runtime", project, role)
    task = Task(project, "ticket", 2, "Export a named record", (check,))
    since = datetime.now(timezone.utc)
    artifact = tmp_path / "export"
    with tempfile.TemporaryDirectory(dir=tmp_path) as scratch:
        child = subprocess.run([
            sys.executable, "-I", "-B", "-c",
            "from pathlib import Path; import sys; "
            "Path(sys.argv[1]).write_bytes(sys.argv[2].encode('utf-8'))",
            str(artifact), project,
        ], cwd=scratch, check=True)
    assert not Path(scratch).exists()
    assert child.returncode == 0
    restored = resume(task, task.pin)
    expected = sha256(project.encode()).hexdigest()

    def read_back():
        if artifact.is_file():
            actual = sha256(artifact.read_bytes()).hexdigest()
            yield Observation(restored.pin, "export", expected, "runtime", project, role,
                              since, actual, actual == expected)

    def report():
        return assess(restored, expected, since=since, now=datetime.now(timezone.utc), observe=read_back)

    assert report()["complete"]
    artifact.write_bytes(b"PASS")
    assert not report()["complete"]
    artifact.unlink()
    assert report()["remaining"][0]["reason"] == "missing"


def test_migration_and_partial_failure(tmp_path):
    """One durable save, two attempts at the dependent operation."""
    db = tmp_path / "journal.db"

    def execute(statement):
        connection = sqlite3.connect(db)
        try:
            with connection:
                return connection.execute(statement).fetchall()
        finally:
            connection.close()

    execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, label TEXT)")
    execute("INSERT INTO jobs VALUES (1, 'existing')")
    for _ in range(2):
        if "state" not in {c[1] for c in execute("PRAGMA table_info(jobs)")}:
            execute("ALTER TABLE jobs ADD COLUMN state TEXT DEFAULT 'waiting'")
    assert execute("SELECT * FROM jobs") == [(1, "existing", "waiting")]
    execute("CREATE TABLE results (job INTEGER, output TEXT NOT NULL)")
    execute("INSERT INTO jobs (id, label) VALUES (2, 'requested')")
    with pytest.raises(sqlite3.IntegrityError):
        execute("INSERT INTO results VALUES (2, NULL)")

    def observe(action):
        rows = execute("SELECT id FROM jobs WHERE label = 'requested' ORDER BY id")
        outputs = execute("SELECT job, output FROM results ORDER BY rowid")
        writes = tuple(f"save:{key}" for key, in rows if action == "recover" or key != 2)
        results = tuple(f"result:{key}" for key, _ in outputs)
        return Step(action, {"record": str(rows[0][0]), "output": outputs[0][1] if outputs else None},
                    writes + results)

    failed = observe("recover")
    execute("INSERT INTO results VALUES (2, 'ready')")
    expected = Journey("v2", "local", "author", "desktop", "physical", (
        Step("recover", {"record": "2", "output": None}, ("save:2",)),
        Step("retry", {"record": "2", "output": "ready"}, ("result:2",)),
    ))

    def compare():
        return journey_issues(expected, replace(expected, steps=(failed, observe("retry"))))

    assert compare() == ()
    execute("INSERT INTO jobs (id, label) VALUES (3, 'requested')")
    assert "2.effects" in compare()
