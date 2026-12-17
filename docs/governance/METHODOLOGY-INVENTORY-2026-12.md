# 2026-12 Codex 盤點主題 → 長期方法學對照

說明：2026-12-14 至 2026-12-17 在產品倉進行的四項 Codex 盤點，哪些已收成
DevBlueprint 世界代理可依循的結構，哪些仍屬產品專屬或文件未開工。

| 盤點主題 | 長期方法學落點（本基底） | 分類 | 刻意不移植 |
| --- | --- | --- | --- |
| 盤點 AI 輔助能力並評估效益 | AGENT-CONTRACT §3：宣稱 AI 效益前先盤點能力、限制與成功標準；`implementation-quality` 以可觀察成功為先 | STRUCTURAL | 產品內 Docker／工作流 AI 輔助 UI 與設定 |
| 盤點異常並確認成功標準 | AGENT-CONTRACT §1：成功清單＋L0／L1／L2 工作量；禁止為嚴謹感升級 | STRUCTURAL | 單一產品異常清單正文 |
| 盤點 Agent 互動與交付問題根因 | AGENT-CONTRACT §2／§4：worktree 領用、資源收尾、Status Card、UI 需真實瀏覽器行為、禁 process-green；`verification-before-completion`；RESOURCE-LIFECYCLE | STRUCTURAL | 產品倉協調工具、delivery 任務檔、MySQL 鎖實作 |
| 盤點 Agent 互動與交付問題根因 (2) | 同上；Hooks 維持停用（§5）；部分完成必須列 remaining | STRUCTURAL | 團隊協作誠實狀態 UX（產品 SPEC／PLAN 仍待「開工」） |

## 驗證謂詞

1. `docs/governance/AGENT-CONTRACT.md` 含 L0／L1／L2、Status Card、AI 效益盤點、瀏覽器行為證據、process-green 禁令。
2. 根目錄 `AGENTS.md` 與契約 `purpose_problem=` 段落同步（`python tools/sync_contracts.py --check`）。
3. 封閉六 Skills 的名稱集合不變（可改內文）；Hooks 仍停用。
4. 本檔四個主題列皆存在，且每列標 STRUCTURAL 或明示未移植理由。

## 非目標

不把產品倉的 Vue／Flask 路徑、npm 協調入口、或未開工的協作 UX 計畫複製進本基底。
衍生專案用 `template-adoption` 決定是否另增 Skills，不破壞來源封閉 inventory。
