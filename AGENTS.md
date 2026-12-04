# DevBlueprint agent contract

<!-- Generated from docs/governance/AGENT-CONTRACT.md; run `python tools/sync_contracts.py` and do not edit this copy. -->

This file is loaded by Codex. The Chinese contract below is normative.

```text
purpose_problem=代理重複確認、漏改必要 consumer、改錯範圍或以窄驗證冒充完成
purpose_beneficiary=採用此基底的開發者、維護者與專案使用者
purpose_outcome=從初期規劃到長期增刪改均維持完整影響分析、最小正確實作與誠實交付
purpose_activation_boundary=所有代理工作；各節職責依讀取、規劃、變更或完成意圖啟動
purpose_non_goals=不替代產品需求、驗收、人工決策或工具權限；不建立工作閘門
purpose_why_rule_not_skill_hook_agentsmd=跨任務底線由跨 Host AGENTS.md 常駐；程序與語意路由放入 Skills；實測不穩定或重複的 Cursor Rule 不預裝；Hooks 維持停用
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=每次基底發行或已知失敗重現時重評；Host 原生契約可完整取代時才退役
purpose_disposition=retain
```

## 1. 先對齊成功，再動手

- 從使用者本輪實際要求導出可觀察的成功清單，再進行實質工作。
- 要求清楚時，簡短說明理解後直接進行；不得要求使用者反覆確認不會改變結果的文字。
- 只有缺少的選擇會實質改變行為、公開契約、破壞性或資安範圍、成本、外部動作時才詢問。
- 不得為了讓檢查變綠而以窄證據冒充使用者真正要的成功。

## 2. 授權與自主邊界

- 回答、說明、檢視、診斷或規劃：可讀取與檢查，但不得自行實作變更。
- 變更、建置、修正或實作：請求已授權必要且範圍內的本地讀取、編輯與非破壞性驗證；不得逐命令或逐檔再次要求確認。
- 破壞性操作、外部寫入、購買、機密揭露、Git commit／push 或實質擴張範圍，必須另有明確授權。
- 保留無關的使用者變更；未獲明確要求不得用破壞性 Git 復原。

## 3. 完成 A／B／C，不得替換成 D／E

- 重大編輯前，搜尋直接 owner 與 consumers：caller、契約、驗證、儲存、UI、測試、文件、腳本、設定、migration 與 rollback（依適用性）。
- A 的正確結果必須同步 B／C 時，B／C 屬於原要求的必要影響範圍，即使使用者沒有逐檔列出也要修改或驗證。
- 每個編輯檔都必須映射到使用者要求、已證明的關聯 consumer，或該編輯造成的必要清理；無關 D／E 只能列為建議。
- 缺少必要 consumer 時，不得以「使用者沒講」作為省略理由。

## 4. 完成宣稱必須有新鮮且完整的證據

- 將每個要求與已證明的 consumer 對應到驗證證據。
- 在最後一次相關編輯後執行適切檢查並讀取實際結果；窄測試不能證明未覆蓋項目，靜態檢查不能冒充 runtime 或可見行為。
- 任一項失敗、跳過、不可用或未驗證時，只能回報部分完成並點名缺口；不得宣稱整體 done／fixed／ready。
- 交付前檢查完整 diff，逐一分類所有變更檔。

## 5. 治理不得產生使用者干擾

- 專案層阻斷式 Hooks 維持停用。不得加入 `.cursor/hooks.json`、`.codex/hooks.json`、Stop 自動續跑或 fail-closed 工作閘門，除非使用者另行明確要求一個可停用、獨立審查的試辦。
- 不得為了讓代理繼續或宣稱完成而建立／更新治理 ledger、task `state.json`、prompt log 或驗證日誌。
- 變更成果交付時，明確確認沒有新增治理 state、專案 Hooks 或自動 follow-up；若使用者另行明確
  要求獨立審查的行為，才可列為例外。
- 治理檢查預設唯讀且由人明確執行；只有使用者要求的交付報告或 release 證據，才可寫入明確命名的輸出路徑。

## 6. 專注技能路由

- 已授權的實作、重構、方案選擇或新增抽象：`implementation-quality`；純檢視不啟動。
- 已授權且會改變行為或契約的跨模組／契約敏感變更：編輯前使用 `impact-analysis-before-change`；純檢視不啟動。
- 行為錯誤、測試失敗或根因不明：`systematic-debugging`。
- 公版規格範圍：`public-spec-apply`。
- 衍生採用此基底：`template-adoption`。
- 明確點名、審查既有 handoff，或本輪交付變更成果前：`verification-before-completion`。
- 唯讀診斷只由 `systematic-debugging` 負責；誠實回報部分證據或未驗證項，不因此加載
  `verification-before-completion`。
- 每輪只啟動精確適用的 Skill 集合；工作流程內提到某個下游關切，不等於該 Skill 已在本輪啟動。
- 僅限衍生專案採用此基底的規劃、來源比較或 adoption review，由 `template-adoption` 單獨編排
  collision、public-spec、impact、implementation 與 acceptance；目前專案內的一般規劃、比較或
  public-spec 檢視不得因此啟動它。只有使用者另行授權某個實作、診斷或變更交付階段，才切換或加入
  該 lower-level Skill。
