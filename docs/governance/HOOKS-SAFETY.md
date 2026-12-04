# Hooks 安全政策

## 預設決策

- Cursor：不提供 `.cursor/hooks.json`，因此本專案沒有自動載入的 project hooks。
- Codex：`.codex/config.toml` 明確設定 `[features] hooks = false`。
- 不使用 SessionStart、Stop／SubagentStop 自動續跑、fail-closed 工作流程 gate、ledger 或 task state writer。

這是刻意的安全設計，不是功能缺漏。Hooks 是額外程序，可能在 prompt、工具或 Stop 階段執行；Stop continuation 還可能自動形成新的 user prompt。任何 payload 缺欄位、程序逾時、執行環境差異或合併到其他 hook source 的行為，都可能造成卡死或繞過。

## 禁止作為預設基底的模式

- 為了「成功對齊」而在 user prompt 時寫 `state.json`／ledger。
- 任何安全本地命令或寫檔都先拒絕，逼使用者逐輪確認。
- Stop 時自動發 follow-up，要求代理重新跑命令或自行修 state。
- 把 hook 自己記錄的資料視為唯一完成證據。
- `failClosed: true` 套用到一般開發流程、所有 tools 或所有 shell。
- 在 hook 中啟動巢狀 shell、Git 探測、測試、網路或長時間工作。

## 若未來真的要試 Hooks

必須由使用者明確要求，且在獨立分支／複本完成以下 pilot，不能直接改本基底預設：

1. 僅觀察、不阻斷、不自動續跑、不寫專案狀態。
2. 明確 matcher；不得涵蓋全部工具。
3. 2 秒內結束；錯誤與缺欄位時不干擾使用者。
4. Windows、Cursor、Codex 各自使用官方 payload 做契約測試。
5. 驗證使用者 Stop／Cancel 一定優先，且不會再次形成 user prompt。
6. 提供一鍵停用與回復方式，並由人類檢視 hooks UI／trust 狀態。

## 邊界提醒

專案只能控制自己的設定。Cursor 的 user/team/enterprise hooks 與 Codex 的 user/system/managed hooks 可能由其他來源載入；使用者應在各產品的 Hooks 檢視介面確認有效來源。本基底不把「專案內沒有 hook」誇大為「電腦上絕對沒有 hook」。

