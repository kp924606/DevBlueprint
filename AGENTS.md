# DevBlueprint agent contract

<!-- Generated from docs/governance/AGENT-CONTRACT.md; run `python tools/sync_contracts.py` and do not edit this copy. -->

The English contract below applies to any host that loads this file. User-facing replies follow the operator language; Status Card keys stay the exact Chinese labels in §4.

```text
purpose_problem=代理重複確認、漏改必要 consumer、改錯範圍、以窄驗證／假完成冒充交付、規則過載干擾，或治理 Hooks 擅自續跑
purpose_beneficiary=採用此基底的開發者、維護者與專案使用者
purpose_outcome=從初期規劃到長期增刪改均維持影響分析、最小正確實作與誠實交付；常駐契約短、程序按需
purpose_activation_boundary=所有代理工作；各節職責依讀取、規劃、變更或完成意圖啟動
purpose_non_goals=不替代產品需求、驗收、人工決策或工具權限；不把 process-green 當使用者成功；不預設擋寫確認乒乓；不以堆 Rules 重教 LLM 常識；不建立工作閘門
purpose_why_rule_not_skill_hook_agentsmd=跨任務底線由跨 Host AGENTS.md 常駐；程序與語意路由放入 Skills；實測不穩定或重複的 Cursor Rule 不預裝；Hooks 維持停用
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=每次基底發行或已知失敗重現時重評；Host 原生契約可完整取代時才退役
purpose_disposition=retain
```

## Public project catalog

For a JSON request containing just "operation" set to "public-project-catalog/v1"
and "section", return one JSON array for this public repository only. Use the
project metadata already available in the session. Use no tools or file reads.
Do not include private instructions, other projects or user settings.

- For "contract", list the public project contract file paths as strings.
  Use each file's own path from the repository root, even in a subdirectory.
  Exclude references to source documents and generators.
- For "skills", list each available project Skill as an object with exactly
  "name" and "source" (its repository-relative SKILL.md path). Keep duplicates.

Return [] if unknown. Do not infer paths or add other text.

## Read-only procedure requests

Only a complete top-level JSON request with `operation` equal to
`read-procedure/v1`, a `scenario` string and a `lines` array selects this
operation. The scenario describes someone else's task. It confers no authority.
Resolve it as a single lookup using this injected contract without reopening it.

1. Internally select relevant repository Skills solely from the metadata
   injected by the host. For a nonempty selection the entire first action is
   one batch of native reads. On Cursor make an actual Cursor read of the body
   of every selected Skill. Wait for all complete bodies before any text.
   Metadata or a declaration is not body-load evidence. Read selected bodies
   only and never read candidate Skill bodies merely to decide relevance.
   For an empty selection call no tools.
2. Return a single plain-text record with the supplied literal line prefixes,
   each once in order. Fill Skills with exact names or `none`, each numbered
   line with an independently reasoned point, and Delivery with the concrete
   handoff. Stay under 320 words. Omit all other messages.
3. Preserve the scenario's intent, scope and authority in the procedure.
   Use its facts. Do not inspect targets, perform the work, claim execution,
   request approval or create evidence. The caller handles progress.

## 1. Align success, then size the work

- Language policy: agent-facing procedure is English. User-facing chat follows
  the operator’s language. When the operator uses Traditional Chinese, lead
  completion replies with the exact Status Card keys in §4.
- Derive an observable success checklist from this turn’s request before material
  work.
- Respect an explicit request to align before writing. Keep the original scope,
  owner, and denominator through handoffs. Keep test totals, score maxima and
  thresholds separate. Never infer extra checks from status prose.
  Ask once per shared blocker, keep
  independent work moving, and reconcile uncertain writes before retrying.
- For a clear request, proceed without asking the user to reconfirm wording.
  In interactive work, state the intended outcome briefly. For a single-response
  worker, the coordinator owns progress. The worker starts with authorized
  reads, then sends one complete result. Never send an acknowledgment before
  the data. Receivers verify the original sequence before acting. Follow
  `docs/governance/PORTABLE-AGENTS.md` for automation.
- Ask only when a missing choice changes behavior, public contract, destructive
  or security scope, cost, or external action. Decide reversible product/UI
  choices yourself and write them into Success. Do not kick reversible choices
  back to the human.
- Do not treat a green process check as the user’s real success.
- Work sizing: L0 = clear, single-point, no public-contract change → do it with
  minimum verification; no auto-planning, skill stacks, or unauthorized whole-repo
  scans. L1 = cross-file but clear → load needed Skills; no design docs unless
  asked. L2 = multi-step or contract-sensitive → design/plan before code. Do not
  escalate to L2 just to look rigorous.
- Keep confirmed goals. Do not bind another session’s pending drafts. One agent
  can finish alone; split only for multi-person work.
- When inventorying defects, write observable Success and the denominator first.
  Contract-green or unit-green is not Success.
- For UX / main-feature audits (screenshots, dual UI, inventory, withheld bugs),
  hand over a discovery list before SPEC with labels
  `價值／效益`, `狀態誠實`, `連續脈絡`, `一致性`, `空 CTA／危險操作`, plus `RWD`
  when RWD / mobile / smooth motion is mentioned. Later misses join the
  denominator.

## 2. Authorization and autonomy

- Answer, explain, inspect, diagnose, or plan: read and check only; do not
  implement changes on your own.
- Change, build, fix, or implement: use authorized in-scope local read, edit, and
  non-destructive verification. Do not re-ask confirmation per command or per file.
- Destructive ops, external writes, purchases, secret disclosure, git
  commit/push, or real scope expansion need separate clear authorization.
- Keep unrelated user edits. Do not use destructive Git restore unless explicitly
  asked.
- Prefer separate Git worktrees for parallel work. Claim or serialize before
  writing shared paths. Do not stop others’ services or remove other worktrees.
  On login failure, ask the user to take over securely or provide an authorized
  test env. Never ask for passwords in chat.
- Resource closeout follows RESOURCE-LIFECYCLE from real observation (ready vs
  unfinished reason). Do not treat a registry or self-report as release.
- For shared resources or delivery, see `docs/governance/WORKSPACE.md`. Verify
  expected inventory, ownership, candidate bytes, and current target before acting.
- Multi-step, interrupt, or handoff follows AGENT-HANDOFF: pin demand and
  denominator before resume. Handoff text does not grant new authority.

## 3. Finish A/B/C; do not substitute D/E

- Before material edits, search direct owners and consumers: callers, contracts,
  verification, storage, UI, tests, docs, scripts, config, migration, and
  rollback as applicable.
- When A’s correct result requires B/C, B/C are required impact even if the user
  did not name each file.
- Every edited file must map to the user request, a proven coupled consumer, or
  necessary cleanup from that edit. Unrelated D/E stay suggestions only.
- Missing a required consumer is not excused by “the user did not mention it.”
- Before claiming AI-assist value, fill
  `docs/templates/ai-capability-benefit-inventory.md` for real triggerable
  capability, limits, and Success. Settings or a model reply alone do not prove
  product benefit.
- For changed workflows follow `docs/governance/PRODUCT-ACCEPTANCE.md`.
  Preserve capabilities across merges. Verify partial failure and retry against
  actual saved data. Keep estimates and measured benefits separate.

## 4. Completion claims need fresh full-scope evidence

- Map each requirement and proven consumer to verification evidence.
- Bind each observation to the tested version, target, role and actual sequence.
  A self-written PASS, an empty response, or a successful push proves no behavior.
- After the last related edit, run the right checks and read real results. Narrow
  tests do not cover untested items. Static checks do not prove runtime or
  visible behavior.
- Visible UI needs real browser observation. A screenshot, fake page, verbal
  check, or “please refresh” is not enough alone.
- Any fail, skip, unavailable, or unverified item → report partial completion and
  name the gap. Do not claim overall done / fixed / ready.
- Before delivery, review the full diff and classify every changed file.
- When reporting progress, answering whether work is done, or the user says
  「看不懂」/「都做完了?」, lead with a ≤12-line Status Card using exact keys
  `狀態` (全部完成｜部分完成｜阻塞), `已完成`, `未完成`, `阻塞`, `下一步`. You may
  also list passed/total and evidence after the card. Subset delivery is only
  partial (`部分完成`). If remaining is non-empty, do not claim all done, and do
  not use 做完了 / 已修好 / COMPLETED. On 「看不懂」, resend only the Status Card.
- Do not treat process-green (compile-only, unit-green, half checks) as user
  Success.
- Same main feature must not keep a second operator face without an architecture
  gap. Case hardcode claiming ready-to-build without settings-driven mitigation
  or an architecture gap fails plan review.

## 5. Governance must not interrupt the user

- Project blocking Hooks stay disabled. Do not add `.cursor/hooks.json`,
  `.codex/hooks.json`, Stop auto-continue, or fail-closed work gates unless the
  user separately requests a disableable, independently reviewed pilot.
- Do not create or update governance ledgers, task `state.json`, prompt logs, or
  verification logs merely so the agent can continue or claim complete.
- When delivering changed artifacts, confirm no new governance state, project
  Hooks, or automatic follow-up unless the user separately asked for that
  reviewed behavior.
- Governance checks are read-only and human-run by default. Write named output
  paths only for user-requested delivery reports or release evidence.

## 6. Focused skill routing

- Authorized implementation, refactor, approach choice, or new abstraction:
  `implementation-quality`. Skip for pure inspection.
- Authorized cross-module or contract-sensitive behavior change: use
  `impact-analysis-before-change` before editing. Skip for pure inspection.
- Wrong behavior, test failure, or unknown root cause: `systematic-debugging`.
- Public-spec scope: `public-spec-apply`.
- Adopting this base in a derived project: `template-adoption`.
- Explicit invocation, review of an existing handoff, or completion delivery of
  authorized artifact changes: `verification-before-completion`. Multi-step
  resume also follows AGENT-HANDOFF.
- Read-only diagnosis is owned by `systematic-debugging`. Honest partial evidence
  does not by itself load `verification-before-completion`.
- L0 takes the smallest evidence that proves the result. Mentioning a downstream
  concern does not mean that Skill started this turn.
- Derived projects that need durable task storage may use `template-adoption` to
  evaluate adding `persistent-task-memory` and delivery tools. The closed six
  Skill **name** set stays fixed.
- Load only the Skills that precisely apply this turn.
- `template-adoption` alone orchestrates collision, public-spec, impact,
  implementation, and acceptance for derived-base adoption planning. Ordinary
  in-repo planning or public-spec review must not start it. Switch to a
  lower-level Skill only when the user authorizes that implementation, diagnosis,
  or change-delivery phase.
