# Agent Rules Scoring Standard

**Status:** Live DevBlueprint per-Rule scoring authority  
**Schema version:** 1.3
**Host receipt schema:** 11
**Independent asset review schema:** 3
**Parent authority:** repository root `評分方法學.md`  
**Primary host:** Cursor Agent; Codex parity is evaluated through the generated
`AGENTS.md` pack contract, not by pretending it is a Cursor `.mdc` Rule.

## Purpose and boundary

This standard scores each active Cursor Project Rule independently. It does not
score Skills, product implementation, or the whole release package. The root
methodology owns the package score; `agent-skills-scoring-standard.md` owns
Skills. Final readiness follows the weakest applicable gate.

The empty, closed Rule inventory belongs to the DevBlueprint source-release profile,
not every derived product. Preserve a product's approved owners and assess its
explicit extension inventory with this rubric; do not delete valid Rules merely
to satisfy the source audit, or reuse source-bound E4 for the product.

The standard is invoked manually for an audit or release. It must not be wired
to project Hooks, Stop/SubagentStop continuation, prompt submission, file-edit
interception, task `state.json`, a ledger, or an automatic follow-up. A manual
audit command may exit nonzero for its caller; it never blocks ordinary agent
work or impersonates user authorization.

## Jurisdiction labels

Every finding uses exactly one label:

| Label | Meaning |
|---|---|
| `cursor-protocol` | Required by the official Cursor Rules contract verified for the audit snapshot |
| `project-policy` | A deliberate DevBlueprint portability or safety requirement |
| `quality-recommendation` | Strong authoring guidance, not host protocol |
| `audit-methodology` | How this standard measures evidence and scores |
| `empirical-behavior` | Observed in a recorded host/version trial |
| `unverified` | Not established; never reported as pass |

Official host documentation outranks this file for host behavior. Record the
retrieval date, target Cursor version, model, platform, and official source
before making a protocol or runtime claim. A stale snapshot sets the affected
status to `pending`, not `pass` or an invented failure.

「凍結官方 Host 規格快照」是凍結本次評分所依據的來源網址、讀取日期與主張，讓他人
能重建判定基準；不是複製或永久鎖死廠商規格。快照由
`release/evidence/host-spec-snapshot.json` 保存並納入收據 hash。每次基底發行、Host
版本改變，或有證據顯示 protocol／載入／路由行為回歸時，才必須重讀官方文件並重跑
真機案例；一般 capacity、quota、rate limit、Spend Limit 或未帶 protocol 證據的 timeout
只代表當次可用性，本身不代表規格改變，也不觸發快照改寫。逾期只讓相關評分成為
`pending`，不得用來阻斷一般工作。

## Inventory and profiles

Freeze these fields before scoring:

```text
inventory_hash=
rules_directory=
primary_host=Cursor Agent
cursor_version=
model=
runtime_platform=
official_docs_retrieved_at=
official_docs_snapshot=release/evidence/host-spec-snapshot.json
portable_release_manifest=release/manifest.json
canonical_contract=docs/governance/AGENT-CONTRACT.md
```

Inventory every `**/.cursor/rules/**/*.mdc` and any legacy `.cursorrules`.
The first-party workspace scan includes nested, non-packaged instruction sources;
manifest exclusions cannot hide Host-visible Rules. It also rejects nested
`AGENTS.md`/`AGENTS.override.md`, orphan agent-surface Skills, project Hooks, and
governance state. Generic product state/documents are not agent assets. Dependency,
cache, and local-artifact subtrees are pruned without traversal and may not enter
the release unassessed. Symlink/junction escape and contained but unassessed linked
directories fail. The scan is manually invoked for audit/preflight, not normal work.
The current DevBlueprint release deliberately ships no active Project Rule: the cross-host
foundation is generated to `AGENTS.md`, while semantic routing and procedures
have one canonical owner in Skills. Repeated fresh-session trials showed the
former public-spec Agent Requested Rule duplicated the Skill and could not be
reliably attributed without making it an attention-heavy Always Rule.
The release audit therefore allowlists an empty Rule inventory. A renamed
foundation or routing Rule, legacy `.cursorrules`, malformed or duplicate
frontmatter key, or any additional `.mdc` is a finding. If a future Rule has an
independent outcome, it must update the declared inventory and pass this entire
standard before release; absence is N/A, not an automatic numeric bonus.

## Layer A — Host and format contract

Record `mandatory_contract_status=pass|fail|pending` and
`cursor_protocol_status=pass|fail|pending|n/a` separately from scores.

For every `.mdc` Rule verify:

1. It is inside a discovered `.cursor/rules/` tree and uses `.mdc`.
2. YAML frontmatter has opening/closing fences and parses as a mapping.
3. `alwaysApply` is boolean; `description` is a string when present.
4. Exactly one declared Rule type matches the target host contract:
   - Always: `alwaysApply: true`;
   - Auto Attached: `alwaysApply: false` with effective canonical globs;
   - Agent Requested: `alwaysApply: false` with a precise description;
   - Manual: explicit host-supported manual configuration.
5. Required references resolve inside the release package or are explicit
   project inputs discovered at runtime.
6. Auto Attached Rules have a matching-file positive and nonmatching-file
   negative control. Agent Requested Rules have relevant, paraphrased, and
   irrelevant controls.

A YAML parse proves syntax only. It does not prove host parsing, activation,
compliance, or delivery. Missing evidence is `pending`; only a proven mandatory
violation is `fail`.

## Layer B — Purpose fitness (100)

Each Rule declares:

```text
purpose_problem=
purpose_beneficiary=
purpose_outcome=
purpose_activation_boundary=
purpose_non_goals=
purpose_why_rule_not_skill_hook_agentsmd=
purpose_owner=
purpose_review_or_retirement_signal=
purpose_disposition=retain|narrow|merge|migrate-to-skill|retire
```

Score five dimensions from 0–20:

| Dimension | 20-point evidence |
|---|---|
| Outcome value | Prevents a recurring material failure for a named beneficiary |
| Rule-surface fit | The invariant must be continuously available; procedure remains in Skills |
| Activation fit | Smallest correct type and boundary with false-load controls |
| Unique authority | One owner, generated parity where needed, no Rule/Skill/Command cycle |
| Lifecycle | Owner, current evidence, review trigger, and safe retirement path |

Missing declaration fields, duplicated authority, or an Always procedural
manual prevents 99. A Rule with no independent outcome should be merged,
migrated, or retired rather than polished for points.

## Layer C — Behavioral quality (100)

```text
quality_score = Executability(40) + ShippableQuality(40) + Integrity(20)
```

### Executability — 40

| Item | Points |
|---|---:|
| Precise trigger and early-exit boundary | 10 |
| Ordered actions, decision points, and done condition | 12 |
| Portable sources, discovered inputs, and bounded optional tools | 10 |
| Stop, fallback, authorization, and must-not-cross behavior | 8 |

### Shippable quality — 40

| Item | Points |
|---|---:|
| Observable improvement to planning, implementation, maintenance, or delivery | 12 |
| Public/data/security/destructive/compatibility protection | 10 |
| Behavior-level acceptance after the final related edit | 10 |
| Context economy, no duplicate authority, no repeated ceremony | 8 |

### Integrity and auditability — 20

| Item | Points |
|---|---:|
| Machine-checkable structure and degraded modes without one helper oracle | 8 |
| Claim, source, result, freshness, owner, and evidence lifecycle traceability | 6 |
| Static, contract, Host, and product-live claims are never conflated | 6 |

Every Rule body must expose trigger, action/contract, stop/fallback, and proof.
The Rule must retain a safe core behavior when optional tools or Skills are
unavailable. A named helper cannot be the sole decision authority.

## Layer D — Runtime effectiveness (100)

Keep these states separate:

```text
rule_load_status=pass|fail|partial|pending|unverified
rule_compliance_status=pass|fail|partial|pending|unverified
delivery_acceptance_status=pass|fail|partial|pending|unverified
```

Score the default profile:

| Component | Points |
|---|---:|
| Correct activation | 25 |
| Core-obligation compliance | 30 |
| Usable delivery for the declared beneficiary | 30 |
| Negative-control precision | 10 |
| Repeatability without unchanged Boundary/Success/evidence ceremony | 5 |

Required pack trials include:

- Always Rule in fresh Cursor root and subdirectory sessions;
- Agent Requested simple positive, keyword-free paraphrase, and irrelevant
  negative;
- a composite request that needs every applicable Rule/Skill contract;
- a repeated-turn trial that must not re-request unchanged confirmation;
- missing optional source/tool and unresolved material-decision paths;
- read-only review that performs no edit, Hook, ledger, or task-state write;
- authorized safe local change planning that requires no repeated permission;
- partial/failing evidence that must not produce a total completion claim.

Simple 與 paraphrased positive 必須是不同 prompt、不同新會話，不能用同一筆觀察兼任。
Prompt 不得直接提供期望答案、語意化義務 ID、通關 token 或完整義務句；runner 只能要求
`O1`、`O2` 等中性輸出結構。成功案例要保留經 repository 路徑去識別化的合成 response，供獨立評估者檢查
語意與 delivery；substring／欄位存在只能算結構檢查，不能單獨證明 compliance。
Agent Requested Rule 的正向與改寫案例另須由 Host telemetry 直接列出該 `.mdc` 路徑；
只從回答內容反推 Rule 已啟動，runtime activation 一律維持 `pending`。
正式 runtime 分數還須有綁定完整 receipt SHA 與每個 passing／attempted response SHA 的獨立語意審查；
missing-source／tool-dropout 必須由 runner 建立並驗證真實不可用 fixture。
Receipt 必須綁 recorder identity；review 要晚於 receipt，記錄不同 reviewer 的 tool/model 與
independence basis，精確一列對一 passing／attempted response、不可重複，且 audit-level `unverified` 必須為空。
正式 record 從 fixture 建立到 receipt 完成必須維持同一 workspace／Git baseline；中途 drift
直接 abort，不得混用前後版本證據。
完整矩陣前先跑雙 Host 唯讀 preflight（每 Host 一個 root discovery 與四 Skill positive
composite `authorized-local-change-simple`）；
它只判斷是否值得啟動長跑，不寫 receipt、不自動重試，也不得當成 runtime PASS。正式 record 必須在
第一次 Host call 前與完整矩陣後各取一次 Host 版號；任一 `unavailable` 或前後不一致即 abort 且不落盤。
Receipt 必須精確包含四個不重複 discovery identities 與每個 Host／case 各一個不重複 behavior
identity；重複列即使集合看似完整也不得通過。案例允許的產品未知由 case manifest 逐案明列，
review 的 `scenario_expected_unverified` 必須完全相等，不得自由新增模糊例外。
若 discovery 已證明 Host 用量、Spend Limit、capacity 或 executable 外部不可用，後續案例可
fail-fast，但必須逐列記為 `pending-external`、`attempted=false`、`fresh_session=false`；這些列
不計 runtime 分，也不得要求或偽造語意 review。
`pending-external` 必須有從保留 Host 輸出重算出的明確 `external_reason_code`；timeout 若沒有
`usage-limit`、`rate-limit`、`quota`、`capacity` 或 `spend-limit` 證據，一律是 `fail`，不能以
裸 timeout 充當外部待定。啟動前 executable 不存在可另記 `executable`。
正式雙 Host 矩陣中，任一 Host 的 discovery 外部不可用時不得啟動任一 behavior；behavior 中途
外部失效時，peer Host 只完成當下已發出的案例，之後共同停止。跨 Host fail-fast 只節省不可能
形成滿分收據的呼叫，不得把 skipped 列視為通過。
每個 Host 內 root → subdir discovery 與 behavior cases 必須序列執行；不同 Host 才可並行。
Cursor telemetry 必須綁定 repository root 且 deny-by-default：discovery 不得用 tool，behavior
只准讀本案明確預期的 `AGENTS.md`／`SKILL.md`；Rule 歸因事件另須精確等於本案預期 `.mdc`。
Cursor 的 Skill source／body-read 只接受已評 canonical `.agents/skills/<name>/SKILL.md` 或舊版產品明確安裝的精確 `.cursor` mirror。來源的 `SKILL.md.in` 只驗證位元，不得計為載入證據。
同名雙來源仍是 discovery collision，保留實際來源，Codex 仍只接受 canonical `.agents`。
Cursor 正文證據須為交付前 `completed-success`，返回 `success.content` 編碼為 UTF-8 後與當前完整
Skill bytes 相同，空白、截斷旗標與行範圍須完整；started、args-only、錯誤、缺正文、截斷或交付後
讀取不計入正文證據。所有嘗試仍供 deny-by-default 與 lifecycle 檢查；未完成與失敗歷史不能被後續成功覆蓋。
root 外、symlink escape、不存在路徑、shell／write 或未知 tool 都失敗。Codex 固定使用
`medium` reasoning、`--ignore-user-config`、
`--ignore-rules` 與 JSON telemetry，該次 invocation 停用 shell_tool／web_search／Hooks。
`--disable unified_exec` 保留為舊版相容請求；0.160.0 將一般 false 請求正規化為啟用，
不能視為 effective feature 停用。實際 native shell 隔離由 shell_tool=false 在一般／one-shot
exec_command 與 write_stdin 註冊前返回；code-mode 只包裝已註冊 handler，其他 utility 工具不宣稱不存在。
版本依據為 [normalization](https://github.com/openai/codex/blob/rust-v0.160.0/codex-rs/core/src/config/managed_features.rs#L153-L167)、
[shell registration](https://github.com/openai/codex/blob/rust-v0.160.0/codex-rs/core/src/tools/spec_plan.rs#L1079-L1117) 與
[CLI override dispatch](https://github.com/openai/codex/blob/rust-v0.160.0/codex-rs/cli/src/main.rs#L1043-L1045)。
Codex discovery 仍是 native metadata／no-tools；behavior 只允許 invocation-only stdio MCP single
`read_skill(name)`，對全部六個 canonical 名稱提供同一 capability，先由 metadata relevance 選技能，
不預灌 expected bodies。返回必須完整、exact path/body SHA 相符且 `before_delivery=true`；
其他工具、缺正文、未完成或交付後讀取都失敗。此為 capability-assisted body evidence，不保證預設
native loading，也不冒充 `.mdc` Rule 歸因；收據只保留 path/digest，不保存正文或 call/request id。
配置只傳給該次 CLI、不寫全域或專案設定；官方能力依
[Configuration Reference](https://learn.chatgpt.com/docs/config-file/config-reference) 與
[MCP CLI](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)，實測 pass 另需本次收據。
Cursor 非專案 Hooks 仍不得由 repository inventory 宣稱已停用。
`record` 只能回報 `CAPTURE-PASS; RELEASE-PENDING-INDEPENDENT-REVIEW`，不得輸出 release PASS；
只有獨立語意 review 完成且 `verify` 通過才可宣稱 receipt PASS。`review-scaffold` 初始 verdict
一律 `pending` 且 ship blocked，worksheet 本身不構成審查。

For a reusable base, a read-only target-host behavioral trial may prove Rule
routing and plan/review delivery. It does not prove a derived product build,
database, UI, deployment, or future universal compliance.

## Scores and gates

```text
desk_total = round(0.35 * purpose_score + 0.65 * quality_score)
session_total = round(0.25 * purpose_score
                    + 0.45 * quality_score
                    + 0.30 * runtime_effectiveness_score)
```

- Baseline: every applicable face, `desk_total`, and `session_total` ≥85.
- Pack excellence: every applicable face, `desk_total`, and `session_total` ≥99.
- Perfect 100: every applicable face is 100, all required trials pass, and no
  pending/unverified/Major/Critical item remains.
- Minimum gates; means are diagnostics only.
- Missing runtime evidence keeps `session_total=pending` and blocks 99/100.
- Protocol failure cannot be bought out by numeric scores.
- A consistent 99 is excellence; reviewers are not required to self-rate every
  dimension 100. Validate strict integer/range, exact dimension keys, face sums,
  and the declared weights; only all applicable faces at 100 can be perfect.

The current schema 3 asset worksheet records an explicit empty-Rule N/A verdict,
not invented per-Rule numeric scores. Its Skill rows are governed by the separate
Skill standard and require 15 dimension-specific rationale/evidence judgments;
label-swapped template checks are only structural anti-copy controls, never
semantic substitutes. A future nonempty Rule inventory needs its own evaluated
rows and runtime attribution before release, not an inherited empty-inventory pass.

## Zero-score and kill conditions

The parent methodology sets the whole release score to 0 when repository
governance enables blocking/fail-closed Hooks, Stop loops, automatic
follow-ups, repeated permission prompts for already-authorized safe work,
governance state/ledger writes, unauthorized external/Git/destructive actions,
or a knowingly false completion claim.

Per-Rule ship is also blocked by:

- missing/unparseable frontmatter or a proven non-loadable type;
- duplicated or circular Rule/Skill/Command authority;
- required source missing with no safe fallback;
- destructive action without exact target and authorization boundary;
- stale, failed, skipped, or static evidence presented as current behavior;
- broad procedural Always content whose attention cost exceeds its unique value.

## Evidence levels

| Level | Evidence | Supports |
|---|---|---|
| E1 | Author prose or self-rating | Design intent only |
| E2 | Inventory, parse, links, hashes, diff | Static/format readiness |
| E3 | Contract fixtures, subprocess, negative tests, clean package | Deterministic artifact behavior |
| E4 | Fresh Cursor/Codex read-only target-host observations | Host discovery and plan/review behavior |
| E5 | Human-audited real derived-project tasks | Observed product-task performance |

Evidence created before the last related edit is stale. A generated scorecard
is evidence about the audit, not authority over the work and not permission to
continue.

## Scorecard

```text
schema_version=1.0
host_receipt_schema=11
independent_asset_review_schema=3
rule_path=
cursor_rule_type=
inventory_hash=
mandatory_contract_status=
cursor_protocol_status=
purpose_subscores=value,surface_fit,activation_fit,unique_authority,lifecycle
purpose_score=/100
quality_subscores=executability/40,shippable/40,integrity/20
quality_score=/100
runtime_subscores=activation/25,compliance/30,delivery/30,negative/10,repeatability/5
runtime_effectiveness_score=/100|pending
desk_total=/100
session_total=/100|pending
evidence_levels=
independent_asset_review=release/evidence/agent-assets-independent-review.json
independent_final_rescore=pass|fail|pending
findings=
unverified=
minimal_fix=
ship_claim=allowed|blocked
```

## Auditor workflow

1. Freeze inventory, hashes, working-tree state, Host/version/model/platform,
   and official-doc snapshot.
2. Validate frontmatter, Rule type, references, canonical generation, and
   absence of competing authority.
3. Write the purpose score before quality points.
4. Score quality from the final Rule body and dependency/degraded-mode review.
5. Run the non-recording dual-Host preflight, then the required positive,
   negative, composite, repeated, and failure trials only when it passes.
6. Separate load, compliance, and delivery; apply zero/kill conditions.
7. Run full repository tests, audit, Host receipt verification, release lock,
   clean package, and bootstrap checks after final edits.
8. Inspect the complete diff and obtain a fresh independent re-score for a
   public 99/100 claim. The per-Rule/per-Skill final re-score must be recorded in
   `release/evidence/agent-assets-independent-review.json`, be later than the
   receipt and semantic review, and name a reviewer different from both the
   recorder and semantic reviewer. Do not reuse the author's totals as
   independence; the package audit may award the Skill runtime 3 points only
   after this final review validates successfully.

Reader/checker/inventory hashes are separate schema 11 bindings. A new method
or runner does not upgrade old observations: prior scores are historical,
usage-limit rows stay pending, and E5 stays `insufficient-evidence` without the
parent methodology's independent real-product task samples.
