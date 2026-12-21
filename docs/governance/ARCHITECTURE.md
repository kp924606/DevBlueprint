# 基底架構

```text
AGENTS.md                         Codex durable contract
.agents/skills/                  Codex project skills (canonical)
.cursor/skills/                  Dormant Cursor templates (SKILL.md.in), byte-identical to canonical Skills
.codex/config.toml               Hooks explicitly disabled
docs/public-spec/                Cross-project product specification set
docs/templates/l1/               Project-level contract skeletons
docs/governance/                 Authority, hooks, scoring, adoption
templates/                       Derived-project inputs
config/                          Schemas for derived-project inputs
tools/policy.py                  Pure task/authority/completion model
tools/audit.py                   Read-only artifact score
tests/                           Contract and adversarial regression tests
```

治理採三層分工：

1. `AGENTS.md` 只放每輪必須知道的跨 Host 短契約。
2. Skill 放需要時才載入的工作流程與語意路由；不預裝重複或不穩定的 Cursor Rule。
3. public spec 放產品領域的詳細規格與範本。

不以 Hooks 維持狀態，也不讓代理修改自己的會話評分。檢查器只讀 repository 現況並回傳結果；需要保存報告時由使用者明確指定目的地。
