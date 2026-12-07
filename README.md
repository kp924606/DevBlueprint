# DevBlueprint

**A project template for teams building with Cursor and Codex.**

Start with shared agent instructions, six task-specific Skills, and reusable
workflows for requirements, architecture, coding, and QA. Give both tools the
same expectations for who owns a change, which parts of the product it affects,
and which checks prove it works. Keep your team's existing stack and build tools.

[Quick start](#quick-start) · [Role prompts](#roles-skills-and-handoff) ·
[Coding style](docs/governance/CODING-STYLE.md) · [MIT License](LICENSE)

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
