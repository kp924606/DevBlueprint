<p align="center">
  <img src="docs/assets/devblueprint-icon.png" alt="DevBlueprint icon: a jade totem unfolding from a seed into a foundation" width="120">
</p>

<h1 align="center">DevBlueprint</h1>

<p align="center"><strong>A project template for teams working with coding agents.</strong></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0057b8?style=flat&amp;labelColor=334155" alt="License: MIT"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Python-3.11%2B-0f766e?style=flat&amp;labelColor=334155" alt="Requires Python 3.11 or later"></a>
  <a href="#roles-skills-and-handoff"><img src="https://img.shields.io/badge/Agents-Cursor%20%2B%20Codex-4338ca?style=flat&amp;labelColor=334155" alt="Agent hosts: Cursor and Codex"></a>
</p>

<p align="center">
  <a href="https://github.com/kp924606/DevBlueprint/releases"><img src="https://img.shields.io/badge/Source-v1.7.0-075985?style=flat&amp;labelColor=334155" alt="Source version 1.7.0"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/OS-Windows%20%2B%20POSIX-176451?style=flat&amp;labelColor=334155" alt="Platforms: Windows and POSIX"></a>
  <a href="release/README.md"><img src="https://img.shields.io/badge/Archive-ZIP%20%2B%20SHA256-445276?style=flat&amp;labelColor=334155" alt="Release archive: ZIP and SHA-256 checksum"></a>
</p>

Start with shared agent instructions, six task-specific Skills, and reusable
workflows for requirements, architecture, coding, and QA. Give agents the
same expectations for who owns a change, which parts of the product it affects,
and which checks prove it works. Keep your team's existing stack and build tools.

[Architecture](#architecture) · [Quick start](#quick-start) ·
[Role prompts](#roles-skills-and-handoff) ·
[Coding style](docs/governance/CODING-STYLE.md) · [MIT License](LICENSE)

## Architecture

<img src="docs/assets/devblueprint-architecture.png" alt="Architecture overview: DevBlueprint foundation with agent rules, role prompts, and specs flows into template adoption for a new or existing project, then into a Cursor and Codex workflow from requirements through design, build, and QA" width="960">

Adopt the template once, then keep using the same foundation while you plan and
ship work in Cursor and Codex.

For automated handoffs, follow [the receiver protocol](docs/governance/PORTABLE-AGENTS.md#deliver-one-machine-result).
The coordinator reports progress separately. The receiver checks the original
tool and message sequence, then verifies the actual outcome before acting.
When a host can speak before reading, use [prepared decisions](docs/governance/PORTABLE-AGENTS.md#prepare-instructions-before-launch).
The coordinator checks every selected source before a worker process exists.
To test [independent Skill selection](docs/governance/PORTABLE-AGENTS.md#check-selection-before-sharing-evidence),
choose `independent-review` before dispatch. It withholds evidence until the selection passes.
For completion reviews, [pin the agreed checks](docs/governance/PORTABLE-AGENTS.md#fix-the-denominator-before-asking-the-model)
and let the receiver calculate totals, scores and thresholds from trusted inputs.
When resuming an approved change, [preserve the required methods](docs/governance/AGENT-HANDOFF.md#keep-approved-methods-through-a-change-of-worker)
even when the next worker omits a dependency.

## Quick start

Use Git and Python 3.11 or later on Windows or a POSIX system. The bootstrap and
release tools use the Python standard library. Clone the repository and check
its release lock.

```sh
git clone https://github.com/kp924606/DevBlueprint.git
cd DevBlueprint
python -B tools/release.py verify
```

### Start a new project

For hosts that discover `.agents/skills`, use one shared copy. If a host
requires `.cursor/skills`, opt in with `--skill-layout mirrored` and check
that each host discovers each Skill exactly once.

```sh
python -B tools/bootstrap.py --destination ../example-app --project-id example-app --project-name ExampleApp --display-name "Example App" --skill-layout shared
```

Choose a destination that does not exist yet. Bootstrap creates the project
profile, initial architecture contracts, and a project-specific traceability
matrix. Open the new folder in Cursor or Codex and start by filling in the
[requirements template](docs/public-spec/需求規格.md). The
[adoption guide](docs/governance/ADOPTION.md) walks through the next steps.

### Adopt in an existing repository

Start with the [template adoption Skill](.agents/skills/template-adoption/SKILL.md).
Compare the template with your existing agent instructions, specs, and test
commands. Merge the relevant pieces and verify the result with your project's
build and acceptance tests.

For an earlier DevBlueprint installation, [compare both versions with your
local changes](docs/governance/UPGRADE.md) before copying files.

## Use the methods with any host

Start with [one observed task](docs/governance/PORTABLE-AGENTS.md).
The Python modules are optional. They use the standard library, run only
when called and do not install hooks or grant permissions.

| When you need to | Use |
| --- | --- |
| Deliver a file without giving the worker control of acceptance or writes | [Receiver-controlled delivery](docs/governance/AGENT-HANDOFF.md#deliver-a-reviewed-file) |
| Resume work, handle blockers or assess an incomplete delivery | [Task handoff](docs/governance/AGENT-HANDOFF.md) |
| Plan same-file edits across Git worktrees and schedule independent starts | [Worktree claims and measured scheduling](docs/governance/WORKSPACE.md#split-a-demand-across-checkouts) |
| Share read access, find a safe alternative or recover a reservation after a crash | [Shared work](docs/governance/WORKSPACE.md) and [resource lifecycle](docs/governance/RESOURCE-LIFECYCLE.md) |
| Verify the real login surface, preserve existing workflows and measure interactions | [Product acceptance](docs/governance/PRODUCT-ACCEPTANCE.md) |
| Check package contents, growth and the build actually loaded | [Package verification](docs/governance/UPGRADE.md#verify-a-product-package) |
| Turn a recurring failure into a regression test | [Regression guide](docs/governance/METHODOLOGY-INVENTORY-2026-12.md) |

Run the portable examples and tests with Python 3.11+, Git and pytest 8.

```sh
python -B -m pytest -q tests/test_delivery.py tests/test_integrated_methods.py tests/test_product_acceptance.py tests/test_artifact_delivery.py tests/test_workspace.py tests/test_agent_resource_lifecycle.py tests/test_resource_closeout.py
```

## Roles, Skills, and handoff

Use the role prompts to carry requirements into design, implementation, and QA.
Each prompt names the expected inputs and what the next role needs.

| Role | What it hands off |
| --- | --- |
| [Systems Analyst (SA)](docs/templates/roles/SA.md) | Agreed requirements, acceptance criteria, and open decisions |
| [System Designer (SD)](docs/templates/roles/SD.md) | Architecture decisions and contracts for implementation |
| [Programmer (PG)](docs/templates/roles/PG.md) | Implementation, consumer changes, and test evidence |
| [Quality Assurance (QA)](docs/templates/roles/QA.md) | Acceptance results and unresolved gaps |

The [handoff example](docs/templates/roles/examples/minimal-handoff.md) shows how
Codex and Cursor can share one task while keeping the implementation and its
verification traceable.

[AGENTS.md](AGENTS.md) defines the shared rules, including work boundaries and
completion evidence. Cursor and Codex share [six active Skills](.agents/skills/).
The [compatibility templates](.cursor/skills/) have identical bytes. They
become active copies only when installing for an older host.

| Task | Skill |
| --- | --- |
| Find everything a change affects | [Impact analysis](.agents/skills/impact-analysis-before-change/SKILL.md) |
| Implement a complete, maintainable change | [Implementation quality](.agents/skills/implementation-quality/SKILL.md) |
| Apply a product contract | [Public specifications](.agents/skills/public-spec-apply/SKILL.md) |
| Reproduce and isolate a failure | [Systematic debugging](.agents/skills/systematic-debugging/SKILL.md) |
| Adopt the base in an existing repository | [Template adoption](.agents/skills/template-adoption/SKILL.md) |
| Check evidence before handing off | [Completion verification](.agents/skills/verification-before-completion/SKILL.md) |

See the [public specification templates](docs/public-spec/) and
[coding style guide](docs/governance/CODING-STYLE.md) for reusable project
standards. Some linked reference guides and templates are written in Chinese.

## Verify a release candidate

The public checkout contains the reusable assets. Maintainers keep the four
audit receipts in a separate evidence directory and import them into an
isolated checkout of the candidate. To collect or review receipts, follow the
[Host verification guide](docs/governance/HOST-SMOKE.md). To check an existing
receipt set tied to the candidate, run the commands below in that isolated
checkout.

```powershell
$env:DEVBLUEPRINT_CURSOR_AGENT_DIR = "C:/path/to/installed-cursor-agent-build"
$env:PYTHONDONTWRITEBYTECODE = "1"
python -B tools/evidence_sidecar.py materialize --sidecar "C:/path/to/release-evidence" --root .
python -m pip install "pytest>=8,<9" "pytest-xdist>=3.8,<4"
python tools/release.py verify
# Optional when diagnosing a regression in this checkout.
python -m pytest -q
python -B tools/audit.py --root . --json
```

The formal audit runs every test from a clean copy of the release ZIP.
With pytest-xdist it uses up to three workers by default. Use
`DEVBLUEPRINT_TEST_WORKERS` to select 1–4 workers within the available
CPU count. One worker runs serially. An explicit parallel request needs
pytest-xdist. The **entire run** has a single 180-second limit. Crashed
workers, skipped tests and failures prevent release.

Keep Host runtimes, package output, and evidence outside the checkout you
commit from. See the [packaging guide](release/README.md) and
[scoring criteria](docs/governance/SCORING.md).

A prerelease is a candidate for evaluation. Its checksum proves what you
downloaded. Formal host certification requires the independent receipts
above. Recheck your host and product after a model or configuration change.

## License

DevBlueprint is available under the [MIT License](LICENSE).
