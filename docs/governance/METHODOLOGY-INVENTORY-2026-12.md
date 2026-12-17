# 2026-12 Codex 盤點主題 → 長期方法學對照

說明：2026-12-14 至 2026-12-17 在產品倉進行的四項 Codex 盤點，哪些已收成
DevBlueprint 世界代理可依循的結構，哪些仍屬產品專屬或文件未開工。

| 盤點主題 | 長期方法學落點（本基底） | 分類 | 刻意不移植 |
| --- | --- | --- | --- |
| 盤點 AI 輔助能力並評估效益 | AGENT-CONTRACT §3；模板 `docs/templates/ai-capability-benefit-inventory.md`；`implementation-quality` 觸發盤點 | STRUCTURAL | 產品內 Docker／工作流 AI 輔助 UI 與設定 |
| 盤點異常並確認成功標準 | AGENT-CONTRACT §1：成功清單＋L0／L1／L2；異常先寫分母再動手 | STRUCTURAL | 單一產品異常清單正文；誠實 UX 產品碼（待開工） |
| 盤點 Agent 互動與交付問題根因 | AGENT-CONTRACT §2／§4／§6；`AGENT-HANDOFF.md`；`verification-before-completion`；RESOURCE-LIFECYCLE；Status Card | STRUCTURAL | 產品倉 `tools/delivery/*`、協調／隔離腳本、MySQL 鎖 |
| 盤點 Agent 互動與交付問題根因 (2) | 同上；Hooks 維持停用；部分完成必須列 remaining | STRUCTURAL | 團隊協作誠實狀態 UX（產品 SPEC／PLAN 仍待「開工」） |
| 2026-12-17 Cursor agent 復發治本 | §1 discovery list + reversible self-decide；§4 five-key Status Card + 看不懂 recovery；dual chrome / hardcode fails ready review；agent-facing English + zh output keys；no Always restore | STRUCTURAL | Product-repo `tools/delivery/assert_*.js` details (derived projects may rebuild equivalent checks) |

## 與產品倉稽核的差異

產品倉內「AI 效益」多為單點產品＋驗收 log；「異常／成功標準」的誠實 UX 仍 DOCUMENT-ONLY。
本基底只收可跨專案重跑的程序。不把產品工具鏈整包複製進封閉六 Skills 名稱集合。
需要 durable task storage 的衍生專案，用 `template-adoption` 另增
`persistent-task-memory` 與交付工具。

## 驗證謂詞

1. `docs/governance/AGENT-CONTRACT.md` 含 L0／L1／L2、Status Card、AI 效益盤點、瀏覽器行為證據、process-green 禁令、AGENT-HANDOFF 引用。
2. 根目錄 `AGENTS.md` 與契約 `purpose_problem=` 段落同步（`python tools/sync_contracts.py --check`）。
3. 封閉六 Skills 的名稱集合不變（可改內文）；Hooks 仍停用。
4. 本檔四個主題列皆存在，且每列標 STRUCTURAL 或明示未移植理由。
5. `docs/governance/AGENT-HANDOFF.md` 與 `docs/templates/ai-capability-benefit-inventory.md` 存在。

## 非目標

不把產品倉的 Vue／Flask 路徑、npm 協調入口、或未開工的協作 UX 計畫複製進本基底。
衍生專案用 `template-adoption` 決定是否另增 Skills，不破壞來源封閉 inventory。
