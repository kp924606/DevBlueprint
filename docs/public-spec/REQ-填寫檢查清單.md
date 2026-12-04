---
status: Template
layer: L3
role: pm-quick-path
---

# 需求規格填寫檢查清單（PM 精簡路徑）

> **適用對象：** 偏業務、主要負責「只寫需求」的 PM。  
> **完整路徑（SA／SD）：** 見 [`00-套件索引.md` § 雙路徑 onboarding](00-套件索引.md#雙路徑-onboarding路徑-c) 與 [`需求規格.md`](需求規格.md) 公版引用矩陣。

## 使用前（約 15 分鐘）

- [ ] 已讀 [`00-套件索引.md`](00-套件索引.md) 之**預設值權威表**與 Only-1（禁止 fallback）
- [ ] 已將整理好的需求／規格放入 **`docs/incoming/`**（見 [`docs/incoming/README.md`](../incoming/README.md)；勿自訂其他資料夾路徑）
- [ ] 已將 [`需求規格.md`](需求規格.md) 內 `{{Project.Name}}`／`{{Project.DisplayName}}` 替換為實際專案名稱

## 必寫章節（REQ 基線）

| 章節 | 你要回答什麼 | 通過標準 |
|------|----------------|----------|
| REQ-01 | 系統名稱 | `{{Project.Name}}`／`{{Project.DisplayName}}` 已替換，名稱一致 |
| REQ-02-03 | 核心業務能力＋附件 | 至少 1 個模組；每項含目的、角色、關鍵狀態（各 1～3 句）；附件根目錄為 `docs/incoming/`（已預填） |

> **不必手填：** Front／Back／Sec.Level／腳本路徑等由代理人依 `00` 預設值權威表套用。若有前端，`DesignPackRoot` 必須由專案裁決為實際存在的單一來源；不得由代理人虛構預設路徑。

## 刻意不要寫在 REQ 裡（改連結公版）

- Config 鍵名、Secret、Log 路徑 → [`01-Config.md`](01-Config.md)、[`02-Log.md`](02-Log.md)
- 資料表欄位、DDL → [`03-資料庫.md`](03-資料庫.md)（實作後 L1 `正式契約-03`）
- 畫面元件 class、RWD 細節 → [`05-前端UI.md`](05-前端UI.md)
- **驗收步驟全文** → 只填追溯矩陣 `acceptance_ref` 指向 [`09-驗收.md`](09-驗收.md) 案例 ID；**不得**複製 §6 整表

## 追溯矩陣（與 PM 同步）

- [ ] 已從 [`docs/templates/追溯矩陣.md`](../templates/追溯矩陣.md) 建立 `docs/projects/<project-id>/追溯矩陣.md`（純模板評估尚未進入實作／驗收可 N/A＋理由）
- [ ] 每個 `REQ-02-03` 模組至少一列
- [ ] `public_ref` 已填（例：`05 §3`、`12 §6`）
- [ ] `acceptance_ref` 已填 `09` 案例 ID（例：`UI-6-001`）或標 `TBD`＋理由

## 交棒給 SA／SD／PG 前

- [ ] PM 檢查清單本頁「必寫章節」已完成
- [ ] 已請代理人執行 **public-spec-apply** 彙整（讀 `docs/incoming/`／聊天附檔，對照公版）
- [ ] [`需求規格.md`](需求規格.md)〈衝突／裁決紀錄〉與〈不明確／待澄清〉**無待決**（無「待裁決」／「待澄清」針對要開發的主題）
- [ ] 已通知 SA／SD：可從 `docs/templates/l1/` 複製 L1 骨架至 `docs/正式契約-*.md`
- [ ] 已確認 [`09-驗收.md`](09-驗收.md) §2 基線中，不適用領域已標 N/A
- [ ] 角色交棒使用共用提示詞：[`docs/templates/roles/`](../templates/roles/)

## 第一個 AI／PG Prompt 建議（複製後改括號）

完整 SA／SD／PG／QA 可分派提示詞見 [`docs/templates/roles/`](../templates/roles/)。最小 PG 啟動可用：

```text
依 docs/public-spec/需求規格.md（名稱已填、REQ-02-03 已填；附件在 docs/incoming/）執行 public-spec-apply 彙整 [主題]。
必須先讀 docs/public-spec/00-套件索引.md 預設值權威表與引用矩陣，再開對應 01～12。
無衝突則預設套用公版；安全等級預設 S3。有前端時先裁決實際存在的單一 DesignPackRoot，不得猜不存在的路徑。
與附件衝突或不明確時列入待裁決／待澄清；有待決則不得實作該點。
可執行驗收案例僅對照 docs/public-spec/09-驗收.md。
```
