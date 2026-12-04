# DevBlueprint

DevBlueprint is a reusable Cursor／Codex governance base. It keeps humans and
agents on the same success standard without project-layer blocking Hooks.

This GitHub repository preserves the new-repo `LICENSE` and Git history. Template
assets are selectively imported from a frozen upstream source checkout; one-off
audit reports and formal Host receipts are not part of the public Git／ZIP.

## Core guarantees

- Clear change／fix／build requests authorize in-scope local read, edit, and
  non-destructive verification; do not re-ask for confirmation.
- Answer／review／diagnose／plan work is not expanded into unrequested implementation.
- Find direct owners and consumers first; required A／B／C follow-through stays in
  scope, unrelated D／E does not.
- Collect completion evidence only after the last relevant edit.
- No project-layer blocking Hooks, governance ledger, `state.json`, or automatic
  follow-up.
- Git commit／push, external writes, destructive ops, and real scope expansion
  need separate explicit authority.

## Quick acceptance

Requires Python 3.11+ and pytest. Tools use the Python standard library; pytest
is test-only.

```powershell
Set-Location <repository-root>
# Operator-selected complete cursor-agent build dir (vetted CMD/PS1 + native node/index)
$env:DEVBLUEPRINT_CURSOR_AGENT_DIR = "<cursor-agent-build-dir>"
python -m pip install "pytest>=8,<9"
python tools/release.py verify
python -m pytest -q
python tools/host_smoke.py verify --output release/evidence/host-smoke.json --cursor-model auto
python tools/audit.py --root .
```

Formal Host capture／review／verify／audit must share the same process PATH via
`DEVBLUEPRINT_CURSOR_AGENT_DIR`. Choose the complete installed build locally; do
not commit machine-fixed home or version paths. Do not change boot-protocol
hashes, relax attestation, promote staged installs, or mutate the operator
global PATH.

Receipt JSON files are not packaged in public ZIP／Git. Materialize them into an
acceptance worktree from an external sidecar before Host verify／audit:

```powershell
python tools/evidence_sidecar.py materialize --sidecar <sidecar-root> --root <repository-root>
```

## Adopt as a product base

1. Verify the source lock: `python tools/release.py verify`.
2. Bootstrap a destination that does **not** already exist:
   [`docs/governance/ADOPTION.md`](docs/governance/ADOPTION.md).
3. Fill `.project-profile.json`, L1, 追溯矩陣, and public-spec requirements.
4. Dispatch shared SA／SD／PG／QA prompts from
   [`docs/templates/roles/`](docs/templates/roles/).
5. Keep existing product owners; run product-native `test_commands`
   ([`CODING-STYLE.md`](docs/governance/CODING-STYLE.md)).

## Main entry points

- Contract: [`AGENTS.md`](AGENTS.md)
- Authority: [`docs/governance/AUTHORITY.md`](docs/governance/AUTHORITY.md)
- Adoption: [`docs/governance/ADOPTION.md`](docs/governance/ADOPTION.md)
- Coding style: [`docs/governance/CODING-STYLE.md`](docs/governance/CODING-STYLE.md)
- Host smoke: [`docs/governance/HOST-SMOKE.md`](docs/governance/HOST-SMOKE.md)
- Scoring: [`docs/governance/SCORING.md`](docs/governance/SCORING.md)
- Methodology: [`評分方法學.md`](評分方法學.md)
- Release: [`release/README.md`](release/README.md)
- Role prompts: [`docs/templates/roles/`](docs/templates/roles/)
- Public spec: [`docs/public-spec/`](docs/public-spec/)
