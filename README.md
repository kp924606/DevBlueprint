<p align="center">
  <img src="docs/assets/devblueprint-icon.png" alt="DevBlueprint icon: a jade totem unfolding from a seed into a foundation" width="120">
</p>

<h1 align="center">DevBlueprint</h1>

<p align="center"><strong>A project template for teams building with Cursor and Codex.</strong></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0057b8?style=flat&amp;labelColor=334155" alt="License: MIT"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Python-3.11%2B-0f766e?style=flat&amp;labelColor=334155" alt="Requires Python 3.11 or later"></a>
  <a href="#roles-skills-and-handoff"><img src="https://img.shields.io/badge/Agents-Cursor%20%2B%20Codex-4338ca?style=flat&amp;labelColor=334155" alt="Agent hosts: Cursor and Codex"></a>
</p>

<p align="center">
  <a href="https://github.com/kp924606/DevBlueprint/releases/tag/v1.7.0-rc.2"><img src="https://img.shields.io/badge/Release-v1.7.0--rc.2-075985?style=flat&amp;labelColor=334155" alt="Release: v1.7.0-rc.2 (prerelease)"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/OS-Windows%20%2B%20POSIX-176451?style=flat&amp;labelColor=334155" alt="Platforms: Windows and POSIX"></a>
  <a href="release/README.md"><img src="https://img.shields.io/badge/Archive-ZIP%20%2B%20SHA256-445276?style=flat&amp;labelColor=334155" alt="Release archive: ZIP and SHA-256 checksum"></a>
</p>

Start with shared agent instructions, six task-specific Skills, and reusable
workflows for requirements, architecture, coding, and QA. Give both tools the
same expectations for who owns a change, which parts of the product it affects,
and which checks prove it works. Keep your team's existing stack and build tools.

[Architecture](#architecture) · [Quick start](#quick-start) ·
[Role prompts](#roles-skills-and-handoff) ·
[Coding style](docs/governance/CODING-STYLE.md) · [MIT License](LICENSE)

## Architecture

<img src="docs/assets/devblueprint-architecture.png" alt="Architecture overview: DevBlueprint foundation with agent rules, role prompts, and specs flows into template adoption for a new or existing project, then into a Cursor and Codex workflow from requirements through design, build, and QA" width="960">

Adopt the template once, then keep using the same foundation while you plan and
ship work in Cursor and Codex.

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

```sh
python -B tools/bootstrap.py --destination ../example-app --project-id example-app --project-name ExampleApp --display-name "Example App"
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
completion evidence. Both [Cursor](.cursor/skills/) and [Codex](.agents/skills/)
have the same six Skills.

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
python -m pip install "pytest>=8,<9"
python tools/release.py verify
# Optional when diagnosing a regression in this checkout.
python -m pytest -q
python -B tools/audit.py --root . --json
```

The formal audit runs the regression suite from a clean copy of the release
ZIP. Keep Host runtimes, package output, and evidence outside the checkout you
commit from. See the [packaging guide](release/README.md) and
[scoring criteria](docs/governance/SCORING.md).

## License

DevBlueprint is available under the [MIT License](LICENSE).
