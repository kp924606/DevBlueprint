# 評分入口

整體發行評分唯一來源為 repository root 的
[`評分方法學.md`](../../評分方法學.md)。逐一資產由下列從屬標準負責，三者不可互相
代分，最後 readiness 取最弱 gate：

- Cursor `.mdc`：[`agent-rules-scoring-standard.md`](../../.cursor/standards/agent-rules-scoring-standard.md)
- Cursor／Codex Skills：[`agent-skills-scoring-standard.md`](../../.cursor/standards/agent-skills-scoring-standard.md)
- Host 行為案例：[`agent-behavior-cases.json`](../../.cursor/standards/agent-behavior-cases.json)

快速原則：

- 正式基底門檻為工件分 99/100 以上、無 P0、無核心失敗、Host smoke 與 release lock 有效。
- 工件滿分不等於未來代理行為滿分；樣本不足必須標 `insufficient-evidence`。
- 任一阻斷式 project Hook、反覆確認、治理 state writer、虛假完成或未授權外部動作為 0 分。
- 稽核工具預設唯讀且手動執行，不得成為代理繼續工作的前置閘門。
- 逐 Rule／Skill 的 99 要求每個適用 face、desk 與 session total 都至少 99；缺 runtime
  證據只能標 `pending`，不得用工件平均分補足。
- 100 只在所有適用 face、正負向／複合／重複輪案例、完整回歸與獨立重評都無缺口時成立。
- Host receipt 的獨立逐列語意複核與逐 Rule／Skill final re-score 是兩個不同 gate；後者必須由
  不同於 recorder 與語意 reviewer 的評估者完成，否則不給 Skills 最後 3 分。
- 現行 Host schema 11 將 native metadata discovery 與 capability-assisted Skill body-read 分開；
  Codex behavior 只有 invocation-only single `read_skill(name)`，不灌 expected bodies、不改 Host 設定。
  Reader／inventory checker／first-party inventory 各自綁 hash，缺正文或來源／時序不符不能 PASS。
  此證據不是預設 native loading 的普遍保證，也不宣稱 Cursor 非專案 Hooks 已停用。
- Asset schema 3 要每 Skill 15 個逐維度 rationale/evidence 判斷；分數以 strict keys/int/range/sums/
  weights 重算，合法 99 可通過 excellence，不強迫全填 100。換名模板檢查不能替代獨立語意評審。
- 手動 audit/preflight 檢查完整 first-party 深層 Agent surfaces；只允許 13 個宣告來源，
  不增加日常開發常駐掃描成本。依賴／快取不遍歷但不能未評估打包，一般產品 state 不誤判。
- 一次性歷史治理報告（舊 audit／inventory／incident 檔）不再隨公開基底發行；現行證據以
  [`HOST-SMOKE.md`](HOST-SMOKE.md) 的 schema 11 重錄、兩層獨立 review，以及外部
  release-evidence sidecar 為準。
- 缺少必要新鮮證據不得自稱 99/100。E5 未達真實產品任務樣本門檻時維持
  `insufficient-evidence`。
