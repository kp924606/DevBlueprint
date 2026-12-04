import json
import subprocess
import sys
from pathlib import Path


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


STYLECHECK = '''from pathlib import Path
import sys

def main(root: Path) -> int:
    bad = []
    for path in sorted(root.rglob("*.py")):
        if path.name == "stylecheck.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "\\t" in text:
            bad.append(f"{path.name}:tab")
        for index, line in enumerate(text.splitlines(), 1):
            if len(line) > 100:
                bad.append(f"{path.name}:{index}:line-too-long")
    if bad:
        print("STYLE_FAIL:" + ",".join(bad))
        return 1
    print("STYLE_OK")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(Path(__file__).resolve().parents[1]))
'''


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_new_cli_product_rejects_style_violation_with_native_commands(tmp_path: Path):
    root = tmp_path / "cli-product"
    _write(root / "tools/stylecheck.py", STYLECHECK)
    _write(
        root / "app/cli.py",
        "def greet(name: str) -> str:\n\treturn f'hi {name}'\n",
    )
    _write(
        root / ".project-profile.json",
        json.dumps(
            {
                "schema_version": 1,
                "mode": "product",
                "project_id": "cli-product",
                "project_name": "CliProduct",
                "display_name": "CLI Product",
                "delivery_targets": [],
                "source_roots": ["app"],
                "test_commands": ["python tools/stylecheck.py"],
                "decisions": [],
            },
            indent=2,
        )
        + "\n",
    )
    failed = _run([sys.executable, "tools/stylecheck.py"], root)
    assert failed.returncode != 0
    assert "STYLE_FAIL" in failed.stdout
    _write(
        root / "app/cli.py",
        "def greet(name: str) -> str:\n    return f'hi {name}'\n",
    )
    passed = _run([sys.executable, "tools/stylecheck.py"], root)
    assert passed.returncode == 0
    assert "STYLE_OK" in passed.stdout


def test_existing_service_keeps_owner_and_uses_own_lint(tmp_path: Path):
    root = tmp_path / "existing-service"
    owner = root / ".cursor/rules/service-owner.mdc"
    owner_body = "---\ndescription: existing service owner\nglobs:\nalwaysApply: true\n---\nKeep the payments owner.\n"
    _write(owner, owner_body)
    _write(root / "tools/stylecheck.py", STYLECHECK)
    _write(root / "service/handler.py", "VALUE = 1\n")
    _write(
        root / ".project-profile.json",
        json.dumps(
            {
                "schema_version": 1,
                "mode": "product",
                "project_id": "existing-service",
                "project_name": "ExistingService",
                "display_name": "Existing Service",
                "delivery_targets": [],
                "source_roots": ["service"],
                "test_commands": ["python tools/stylecheck.py"],
                "decisions": [],
            },
            indent=2,
        )
        + "\n",
    )
    before = owner.read_bytes()
    # Apply shared style guidance by running the service's own checker only.
    ok = _run([sys.executable, "tools/stylecheck.py"], root)
    assert ok.returncode == 0
    assert owner.read_bytes() == before
    _write(root / "service/handler.py", "VALUE\t=\t1\n")
    bad = _run([sys.executable, "tools/stylecheck.py"], root)
    assert bad.returncode != 0
    assert owner.read_bytes() == before
