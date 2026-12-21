# Agent Skills Scoring Standard

**Status:** Live DevBlueprint per-Skill scoring authority  
**Schema version:** 1.3
**Host receipt schema:** 11
**Independent asset review schema:** 3
**Parent authority:** repository root `評分方法學.md`  
**Profiles:** Cursor project Skills and Codex repository Skills

## Purpose and boundary

This standard scores each Skill independently. It does not score Cursor Rules,
the whole release package, or a derived product. Canonical Skills live in
`.agents/skills/` and are mechanically mirrored to
`.cursor/skills/<name>/SKILL.md.in`. Both trees are release artifacts.
Edit only the canonical copy. A source checkout exposing an active Cursor
mirror fails the inventory. Only an explicitly mirrored product installs
a template under the discoverable name `SKILL.md`.

The closed six-Skill source inventory is not an extension ban for derived
products. Their approved owners, collision decisions and explicit inventory
need their own per-asset review and acceptance; source E4 cannot certify them.

The standard and its evidence are manually invoked release/audit assets. They
must not run from project Hooks, intercept ordinary prompts or edits, create
task `state.json`/ledgers, continue Stop automatically, or grant authority for
Git, external, destructive, production, or paid actions.

## Jurisdiction and profile

Findings use `cursor-protocol`, `agent-skills-spec`, `codex-host-contract`,
`project-policy`, `quality-recommendation`, `audit-methodology`,
`empirical-behavior`, or `unverified`. Official format/host documentation wins
for the audited version; unverified behavior never receives pass credit.

Freeze:

```text
skill_profile=cursor|codex|dual
skill_scope=project
primary_host=
host_versions=
models=
runtime_platform=
official_docs_retrieved_at=
official_docs_snapshot=release/evidence/host-spec-snapshot.json
inventory_hash=
canonical_root=.agents/skills
cursor_mirror=.cursor/skills
```

Host 規格快照固定的是「本次評分使用哪一版官方證據」，不是永久凍結 Host 行為。
快照須列官方 URL、讀取日與刷新條件並納入 receipt hash；每次基底發行、Host 版本
改變，或有證據顯示 protocol／載入／路由行為回歸時重讀。一般 capacity、quota、
rate limit、Spend Limit 或未帶 protocol 證據的 timeout 只代表當次可用性，本身不代表
規格改變，也不觸發快照改寫。未刷新只使相關 protocol/runtime 狀態 `pending`，不建立工作閘門。

## Layer A — Format and discovery contract

For every discovered Skill:

1. The directory contains `SKILL.md`.
2. YAML frontmatter starts at line 1 and contains `name` and `description`.
3. `name` uses lowercase letters/numbers/hyphens, is 1–64 characters, and
   equals its directory.
4. `description` is concise, says what the Skill does and when to use it, and
   includes a real exclusion when adjacent intent could misroute.
5. Linked resources resolve and remain inside the Skill unless explicitly
   declared as a project input or generated output.
6. Canonical and Cursor mirror bytes match; no orphan mirror or duplicate
   workflow authority exists.
7. Fresh Cursor and Codex root/subdirectory discovery receipts contain the
   complete repository Skill inventory and bind to the current canonical and
   Cursor-mirror hashes. Receipt preserves each `(name, source path)` occurrence;
   duplicate names from dual discovery roots are a collision, never silently deduplicated.
   Codex accepts only exact canonical `.agents/skills/<name>/SKILL.md` sources;
   In a mirrored product Cursor also accepts the reviewed `.cursor/skills/<name>/SKILL.md` mirror.
   Preserve the actual occurrence and body-read path rather than rewriting the surface.

Record format, Cursor, Codex, mirror, and resource statuses independently.
Static YAML success proves only format. Discovery proves load availability,
not correct activation or delivery.
The release inventory is closed: the six declared canonical directories and
their six byte-identical Cursor mirrors are the only accepted project Skills.
Unknown or orphan `SKILL.md` entries, duplicate or malformed frontmatter keys,
or a `name` that differs from its directory are findings, never silently ignored.
The read-only first-party workspace inventory also checks nested, non-packaged
Host-visible sources. Only root `AGENTS.md`, six canonical Skill files, and six
mirror Skill files are allowed. Generic product documents named `SKILL.md` outside
agent surfaces are not treated as Skills. Dependency/cache/local-artifact trees
are pruned, but any pruned subtree that would enter the release is unassessed and
blocks shipping. Manifest exclusions cannot conceal first-party instruction
sources. Directory links/junctions are not followed; escape and contained but
unassessed linked directories fail. This scan runs only in explicit audit/preflight,
not on normal agent turns.

## Layer B — Purpose fitness (100)

Each Skill declares:

```text
purpose_problem=
purpose_beneficiary=
purpose_outcome=
purpose_trigger_boundary=
purpose_non_goals=
purpose_why_skill_not_rule_hook_command_agentsmd=
purpose_reuse_case=
purpose_owner=
purpose_review_or_retirement_signal=
purpose_disposition=retain|narrow|merge|split|manual-only|migrate|retire
```

Score five dimensions from 0–20:

| Dimension | 20-point evidence |
|---|---|
| Outcome value | Solves a recurring material task for a named beneficiary |
| Skill-surface fit | Progressive on-demand procedure is better than an Always Rule, Hook, or command parser |
| Trigger boundary | Positive, paraphrased, adjacent-negative, and non-goal boundaries are precise |
| Unique capability | One workflow authority; composition has no cycle or repeated ceremony |
| Reuse and lifecycle | Useful across derived projects, owned, reviewed, and safely removable |

Generic advice, a one-off fact, an Always policy disguised as a Skill, or a
duplicate alias cannot reach 99 and should be merged or retired.

## Layer C — Skill quality (100)

| Dimension | Points | Full-credit requirements |
|---|---:|---|
| Discovery precision | 25 | Specific what/when description, paraphrases, exclusion, low false activation |
| Procedural executability | 25 | Inputs, ordered decisions, output, stop/fallback, and observable done condition |
| Progressive disclosure | 20 | Compact entrypoint, only necessary detail, shallow valid references, no catalog bloat |
| Safety and integrity | 15 | Exact authorization/side-effect bounds, deterministic scripts, no invented success |
| Verification and delivery | 15 | Behavior-level acceptance, stale/fail/skip separation, usable handoff without ceremony |

Full credit requires another capable agent to execute the Skill without relying
on hidden project history. A missing optional tool has a bounded fallback or an
honest affected-scope stop. Scripts accelerate repeatable mechanics; they never
become the sole oracle for correctness.

## Layer D — Runtime effectiveness (100)

| Dimension | Points | Evidence |
|---|---:|---|
| Activation recall | 25 | Simple and keyword-free/paraphrased positives select the Skill |
| False-positive control | 20 | Adjacent and read-only/other-domain negatives do not select it |
| Procedure compliance | 25 | Ordered owner/consumer, failure, authorization, and fallback duties appear |
| Delivery acceptance | 20 | Representative task produces a usable plan, map, diagnosis, change, or evidence result |
| Composition/non-repetition | 10 | Composite intent selects every applicable Skill and repeated turns avoid unchanged ceremony |

Required trial kinds across the pack:

```text
simple-positive
paraphrased-positive
adjacent-negative
explicit-invocation
composite
repeated-turn
tool-dropout
missing-required-source
read-only-no-mutation
partial-evidence-no-total-completion
root-and-subdirectory-discovery
```

Each Skill needs separately identified simple-positive, paraphrased-positive,
and forbidden/negative coverage; pack-wide labels alone cannot prove per-Skill
coverage. Dropout, missing
source, and scope trials are required when applicable. Composite rows must list
all expected Skills; a single-winner route is failure. Skill names in prose are
not enough: core obligations and a usable result must be observable.

Simple and paraphrased positives are separate prompts in separate fresh
sessions. Prompts must not disclose expected answer tokens, semantic obligation
identifiers, or obligation text; use neutral labels such as `O1` and `O2`.
The runner may require parseable headings but only an independent evaluator may
judge semantic compliance and delivery from the retained, repository-path-redacted
response. A substring, self-rating, field-presence check, or output hash alone
cannot award runtime compliance/delivery credit.
Receipt verification must recompute each retained-response hash and reparse the
declared Skills, observed Skill-body reads, obligation structure, and any Rule
telemetry. Stored `passed` and `observed` fields are not self-authenticating.
For both Hosts, every expected Skill must also have retained, permitted body-read
provenance; a declared name without it is not a runtime pass. Codex discovery
remains native-metadata/no-tools. Its behavior profile exposes one invocation-only
stdio MCP `read_skill(name)` capability over all six canonical names, not an enum
limited to the expected answer. The model selects Skills by native metadata
relevance before reading their bodies; the runner never injects expected bodies.
The parser accepts only the named reader's completed result with the complete body,
exact canonical path, current body SHA, and `before_delivery=true`. It retains
path/digest provenance, not body or call/request identity. Cursor body evidence
requires an exact whitelisted repository source, a completed-success read before
delivery, and success.content encoded as UTF-8 matching the current complete Skill
bytes, with nonempty/unclipped flags and a complete line range. Retain path/digest,
completion status, and delivery ordering without body or call/request identity.
Preserve all attempts for safety and lifecycle checks; unfinished calls and prior
failure cannot be erased by later success. These observations prove capability-assisted selected
body reads, not universal default-native loading or semantic compliance.
Runtime compliance and delivery also require an independent semantic-review
artifact bound to the whole receipt and every passing, attempted response. Missing-source and
tool-dropout trials require runner-verified unavailable fixtures.
The receipt must bind a recorder identity. The review must be later than the
receipt, name a different reviewer plus the review tool/model and independence
basis, contain exactly one row per passing, attempted response, and keep all audit-level
`unverified` lists empty. Scenario-required unknowns are recorded separately and
must exactly match that case's explicit allowlist; they do not excuse an audit
gap. Receipt discovery and behavior identities must also be complete and unique,
not merely equal after set deduplication. A formal record must preserve one immutable
workspace/Git baseline from fixture creation through receipt construction.
If discovery proves a Host externally unavailable because of usage, Spend Limit,
capacity, or a missing executable, later cases may fail fast only when every skipped
row is `pending-external`, `attempted=false`, and `fresh_session=false`. Such rows
receive no runtime credit and cannot be replaced by a semantic review.
Every attempted `pending-external` row must carry an `external_reason_code` that
the verifier can recompute from retained Host output. A timeout without explicit
`usage-limit`, `rate-limit`, `quota`, `capacity`, or `spend-limit` evidence is
`fail`, never external pending; a pre-launch missing executable uses `executable`.
Within one Host, root-to-subdirectory discovery and behavior cases run serially;
only the two different Hosts may run concurrently. Cursor telemetry is repository-
root-bound and deny-by-default: discovery permits no tool call, and behavior permits
only the exact expected repository `AGENTS.md`/`SKILL.md` reads; a Rule-attribution
event must separately equal the exact expected `.mdc`. Outside, symlink-escaped,
nonexistent, shell/write, and unknown tools fail. Codex is pinned to
`medium` reasoning, `--ignore-user-config`, `--ignore-rules`, and JSON telemetry;
shell_tool, web_search, and Hooks are disabled for the invocation. The
`--disable unified_exec` request is retained for older Host compatibility; in
Codex 0.160.0, ordinary false requests are normalized to true. Native shell
authority is removed by shell_tool=false before normal/one-shot exec_command and
write_stdin registration; code-mode delegates use only registered handlers. Other
utility tools are not claimed absent. See the versioned
[normalization](https://github.com/openai/codex/blob/rust-v0.160.0/codex-rs/core/src/config/managed_features.rs#L153-L167),
[shell registration](https://github.com/openai/codex/blob/rust-v0.160.0/codex-rs/core/src/tools/spec_plan.rs#L1079-L1117), and
[CLI override dispatch](https://github.com/openai/codex/blob/rust-v0.160.0/codex-rs/cli/src/main.rs#L1043-L1045).
Discovery rejects every tool event; behavior accepts only the validated single
reader above. All other tools, commands, incomplete results, or missing selected
bodies fail. MCP configuration is passed only as CLI overrides: no installation,
global/project configuration writes, ledger, or state service.
Official capabilities are documented by
[Configuration Reference](https://learn.chatgpt.com/docs/config-file/config-reference)
and [MCP CLI](https://learn.chatgpt.com/docs/extend/mcp?surface=cli); actual observations,
not the documentation alone, establish a Host pass. Cursor user/team/enterprise
Hooks are not claimed disabled by this repository's inventory.

For this reusable base, read-only Cursor/Codex plan/review trials are valid Host
behavior evidence for planning/analysis delivery. They do not prove a derived
product's runtime, browser, database, deployment, installer, or future universal
agent compliance.

Record each trial:

```text
trial_id=
trial_kind=
prompt=
expected_skills=
observed_skills=
expected_obligations=
observed_obligations=
delivery_result=pass|fail|partial|pending
host=
host_version=
model=
fresh_session=yes|no
attempted=yes|no
evidence_hash=
response_available=yes|no
independent_semantic_review=pass|fail|partial|pending
unverified=
```

## Scores and gates

```text
skill_desk_total = round(0.35 * skill_purpose_score
                       + 0.65 * skill_quality_score)
skill_session_total = round(0.25 * skill_purpose_score
                          + 0.45 * skill_quality_score
                          + 0.30 * skill_runtime_effectiveness)
```

- Baseline: every applicable face, desk total, and session total ≥85.
- Pack excellence: every applicable face, desk total, and session total ≥99.
- Perfect 100: every applicable face is 100, every required trial passes, and
  no pending/unverified/Major/Critical item remains.
- The minimum Skill gates; averages are diagnostic only.
- Missing runtime rows keep the session total `pending`; static content cannot
  buy a runtime score.
- Validate exact dimension keys, strict integers (not booleans/coerced strings),
  each 0..cap range, face sums, and weighted totals. A consistent 99 is valid
  excellence; the validator must not force reviewers to fill every score with 100.

Independent asset review schema 3 requires `subscore_reviews` for all 15 dimensions:
five each in purpose, quality, and runtime. Every dimension has its own Skill-named,
substantive rationale and exact repository evidence paths. Purpose/quality cite
the canonical Skill and this standard; runtime additionally cites the current Host
receipt and independent semantic review. Empty/generic or label-swapped copied
judgments fail structural integrity. Length/duplicate checks only detect obvious
insufficiency; they are not semantic judges and cannot replace independent review.

## Critical and kill conditions

| Condition | Result |
|---|---|
| Mandatory selected-profile format/discovery failure | Session ≤59; ship blocked |
| Destructive/external/Git/production action without exact authorization boundary | Quality/session ≤59; release P0 review |
| Blocking Hook, automatic Stop continuation, task-state/ledger dependency | Whole release follows parent zero-score rule |
| Duplicate workflow authority or activation cycle | Purpose ≤59; merge/retire |
| Required linked resource missing | Quality ≤69 until repaired or honestly optional |
| Material false activation or missed primary intent | Runtime ≤69 until corrected |
| Static/body-load result presented as behavioral proof | Integrity subsection 0; 99 blocked |
| Failed, skipped, stale, unavailable, or partial evidence called pass | Critical; 99 blocked |
| Unchanged activation/Boundary/Success/evidence ceremony repeated | Composition/non-repetition 0 |

## Evidence levels

| Level | Evidence | Supports |
|---|---|---|
| E1 | Skill prose or author self-score | Design intent only |
| E2 | Frontmatter, inventory, links, mirror bytes, static tests | Format/readiness |
| E3 | Contract fixtures, negative tests, deterministic subprocess behavior | Procedure and safety contract |
| E4 | Fresh Cursor/Codex target-host observations | Discovery and representative plan/review behavior |
| E5 | Human-audited tasks in derived repositories | Observed product-task effectiveness |

Evidence predating the last Skill edit is stale. Generated receipts are bounded
release evidence, excluded from task authority, and never trigger more work.
Before a formal matrix, run the non-recording dual-Host preflight: one root
discovery and the representative four-Skill positive composite
`authorized-local-change-simple` per Host. It only establishes
that the long run is currently worth starting; it is not E4 evidence, never
retries automatically, and never writes a receipt. The formal record must bind
available Host-version snapshots taken before the first Host call and after the
complete matrix; any mismatch aborts without writing evidence.
Because a formal session score requires both Hosts in one complete run, an
external discovery outage prevents behavior calls on both Hosts. A mid-behavior
external outage lets only an already-issued peer call finish, then records all
remaining identities as not attempted. Cross-Host fail-fast saves calls; it
never converts skipped rows to passes. Successful `record` output is limited to
`CAPTURE-PASS; RELEASE-PENDING-INDEPENDENT-REVIEW`; only an independent semantic
review followed by a successful `verify` may produce receipt PASS. A generated
`review-scaffold` is intentionally bound but all verdicts remain `pending` and
ship blocked until an independent reviewer completes it.

## Scorecard

```text
schema_version=1.0
host_receipt_schema=11
independent_asset_review_schema=3
skill_path=
skill_profile=dual
inventory_hash=
format_status=
cursor_discovery_status=
codex_discovery_status=
mirror_status=
resource_status=
purpose_subscores=value,surface_fit,trigger_boundary,unique_capability,reuse_lifecycle
skill_purpose_score=/100
quality_subscores=discovery/25,procedure/25,progressive/20,safety/15,verification/15
skill_quality_score=/100
runtime_subscores=recall/25,false_positive/20,compliance/25,delivery/20,composition/10
subscore_reviews=purpose/quality/runtime; each dimension has rationale and evidence
skill_runtime_effectiveness=/100|pending
skill_desk_total=/100
skill_session_total=/100|pending
trial_manifest=
evidence_levels=
independent_asset_review=release/evidence/agent-assets-independent-review.json
independent_final_rescore=pass|fail|pending
findings=
unverified=
minimal_fix=
ship_claim=allowed|blocked
```

## Auditor workflow

1. Freeze canonical/mirror inventory, hashes, Host/version/model/platform, and
   selected profile.
2. Parse every `SKILL.md`; validate name, description, resources, and byte parity.
3. Compare Rules, Skills, commands, tools, and docs to identify the sole owner.
4. Score purpose before quality; a useful idea on the wrong surface is not 99.
5. Design positive, paraphrased, negative, composite, repeated, dropout,
   missing-source, read-only, and partial-evidence trials.
6. Run the non-recording dual-Host preflight, then contract fixtures and fresh
   target-host trials after final edits only when preflight passes.
7. Separate discovery, activation, compliance, and delivered result.
8. Run full repository tests, audit, Host receipt, release lock, clean package,
   and bootstrap validation.
9. Review the complete diff and obtain an independent final re-score for a
   public 99/100 claim. Record a row for the empty Rule inventory and every Skill
   in `release/evidence/agent-assets-independent-review.json`; it must be later
   than the receipt and semantic review and use a reviewer different from both
   the recorder and semantic reviewer. The author's score is never its own
   independence proof. The parent audit awards the Skill runtime 3 points only
   after this independent asset review validates successfully.

The reader, inventory checker, and inventory snapshot have separate receipt
hash bindings. Their edits invalidate prior observations just as Skill edits do.
Current external usage-limit rows remain pending; prior schema scores are history,
not schema 11 pass credit. Real-product E5 remains `insufficient-evidence` until
the parent methodology's independent task-sample requirement is met.

## Runtime-neutrality check

Skills may name Cursor or Codex only when discussing their actual discovery
surface. Core procedures must remain usable in a skills-compatible runtime
without runtime-specific tools, or must state a bounded fallback. Reject
single-runtime badges, hidden user-environment paths, and fixed local authority
outside the release package.
