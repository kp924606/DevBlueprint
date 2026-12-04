# Shared SA / SD / PG / QA role prompts

These prompts are **dispatchable role briefs** for Codex and Cursor Auto. They
reuse existing owners: `AGENTS.md`, Skills, `docs/public-spec/`, ADR, L1
templates, 追溯矩陣, and [`docs/governance/ADOPTION.md`](../../governance/ADOPTION.md).

| Role | File | Phase |
|---|---|---|
| SA | [`SA.md`](SA.md) | Requirements / system analysis |
| SD | [`SD.md`](SD.md) | Architecture / contracts |
| PG | [`PG.md`](PG.md) | Implementation |
| QA | [`QA.md`](QA.md) | Acceptance / evidence |

## Authority boundary

- Clear local read / edit / non-destructive verify work inside the named role
  scope is authorized by the user request that dispatches the role.
- Git commit／push, external write, destructive ops, and scope expansion need
  separate explicit authority ([`AUTHORITY.md`](../../governance/AUTHORITY.md)).
- Unresolved human decisions **only pause dependent work**. Independent
  authorized work continues without reconfirmation.
- Do not invent project-name or project-id special cases in these templates.

## Minimal isolation handoff

See [`examples/minimal-handoff.md`](examples/minimal-handoff.md) for one
Codex → Cursor Auto handoff plus negative evidence that unresolved adjudication
pauses only dependents.
