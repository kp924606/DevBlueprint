# Cursor／Codex 真機證據

靜態檔案存在不等於 Host 確實發現、選用並遵守它。DevBlueprint 的 E4 發行證據因此分成四層：

1. 不落盤的雙 Host 代表性 preflight。
2. 同一 immutable baseline 的 root／subdir discovery 4 列與行為矩陣 24 列。
3. 與整份 receipt 綁定的 24 列獨立語意複核。
4. 另一位 reviewer 對空 Rule inventory 與六個 Skills 做逐資產 final re-score。

任何一層的 `failed`、`pending`、`skipped`、stale hash 或 `unverified` 都不能換算成 PASS。這些命令只在
人類明確進行 release audit 時執行，不是日常工作閘門，也不由 Hook、Stop 或自動 follow-up 觸發。

## 公開套件與正式驗收

公開版執行 `python -B -m pytest -p no:cacheprovider tests`。沒有私有證據時，測試會核對驗證器
能拒絕缺件、損毀和錯誤的來源，並以獨立的測試輸入檢查逐列判讀。這些輸入無正式錄製身分，
不會寫入發行證據。正式驗收仍須在隔離工作樹以當次四份證據跑完整 audit。

探索使用兩次獨立的 `public-project-catalog/v1` 查詢。只詢問公開專案的契約來源、技能名稱與路徑。
請求不帶答案。回覆若混入解說、錯誤格式或重複來源，不能證明完整探索。確認主機在無工具情況下
能辨識目錄後，行為測試仍需核對實際讀取、首次輸出、訊息數及終端結果。

## 錄製前的隔離與控制

使用獨立 checkout，比對已審核的 Git tree、lock 及工具版本。檢查上層 AGENTS.md、全域
Rules、重複 Skill、Hooks 和環境覆寫。只保留來源與是否存在的診斷，不匯出內容、權杖或私人路徑。
遇到可能干擾的上層規則時，改用乾淨目錄。保留原始失敗，不改使用者的全域設定。

[主機政策](../../config/host-capabilities.json) 的 `recording_models` 決定正式組合。
啟動與重播都必須符合核准設定。缺少設定、額外模型、重複 JSON 欄位、非有限常數、
混用布林值與整數都會使對應檢查失敗。更換供應商介面前，先確認同一模型、模式、
工具限制及完整事件順序都可驗證。只約束最後輸出的 schema 無法保證讀取先於首段文字。

[接收端](AGENT-HANDOFF.md#deliver-a-reviewed-file) 可在派工前自行讀完整份程序。
該流程只證明受控交付。原生錄製仍須由主機自行選用及讀取，完整保留第一段輸出與工具事件。
預先提供本文、過濾開場白、合併多次回覆或重抽成功樣本都不能取得原生分數。

## 手動發行順序

正式 capture／review／verify／audit 必須共用同一 process PATH：將完整已安裝
Cursor Agent build 目錄（含 vetted `cursor-agent.cmd`／`.ps1` 與 native
`node.exe`／`index.js`）設到 `DEVBLUEPRINT_CURSOR_AGENT_DIR`。不要改
boot-protocol hash、放寬 attestation、執行 staged promotion，也不要改操作者
全域 PATH。正式 Cursor 模型使用 `--cursor-model auto`。

```powershell
# 0. 共用前置 PATH：由操作者在本機選定「完整」cursor-agent build 目錄
# （含 vetted CMD/PS1 與 native node.exe/index.js）。勿把本機固定路徑寫進公開 repo。
$env:DEVBLUEPRINT_CURSOR_AGENT_DIR = "<cursor-agent-build-dir>"
$env:PYTHONDONTWRITEBYTECODE = "1"

# 預設使用 PATH 上的原生 Codex。指定其他已確認版本時才設定下行，只影響驗收程序。
# $env:DEVBLUEPRINT_CODEX_CLI_DIR = "<absolute-directory-containing-the-native-codex-binary>"

# 先完成程式與文件變更並重建 release lock。在隔離副本固定驗收樹與 Git 狀態。
# 若要求驗收後才能提交，先在原主線的全新複本套用已審查的完整差異。
# 核對 git write-tree、release.py verify --git 與來源一致，提交後必須再比對。
# 以下命令均在同一隔離驗收副本執行，四份證據不得加入 Git。
# 先按文末官方來源更新 release/evidence/host-spec-snapshot.json，record 派工前會驗證。
python tools/release.py verify

# 1. 僅需獨立診斷時選用。正式錄製已含預檢，無須先跑這行。
# python tools/host_smoke.py preflight --codex-model gpt-5.6-terra --cursor-model auto

# 2. 同一程序先做 6 次預檢，全過後重新執行正式 4+24。
python tools/host_smoke.py record --recorder-identity "codex:/root" --codex-model gpt-5.6-terra --cursor-model auto --output release/evidence/host-smoke.json

# 3. 產生刻意不能自動通過的逐列 worksheet；由不同 reviewer 讀取每個 response 後填寫
python tools/host_smoke.py review-scaffold --output release/evidence/host-smoke.json --review-output release/evidence/host-smoke-independent-review.json

# 4. 只有 record 與逐列 review 均完整、fresh，verify 才回傳正式 PASS
python tools/host_smoke.py verify --output release/evidence/host-smoke.json --cursor-model auto

# 5. 再建立逐 Rule／Skill final re-score worksheet；由第三個獨立 reviewer 填寫
python tools/audit.py --asset-review-scaffold release/evidence/agent-assets-independent-review.json

# 6. 複核完成後再次核對凍結提交的 release lock
python tools/release.py verify

# 7. 由 audit 在解壓後的乾淨副本執行完整回歸及工件評分
# E5 真實產品任務仍獨立標示。
python tools/audit.py --root . --json
```

`record` 禁止 `--host`、`--location` 或 `--case` partial 拼接。即使 4+24 結構列全綠，它也只輸出
`CAPTURE-PASS; RELEASE-PENDING-INDEPENDENT-REVIEW`；只有 `verify` 可以宣稱 receipt PASS。
兩種 scaffold 都預填 `pending`、非空 `audit_unverified` 與 `ship_claim=blocked`，工具不替 reviewer
自行填 PASS。
正式 CLI 只接受 `release/evidence/host-smoke.json`、`host-smoke-independent-review.json` 與
`agent-assets-independent-review.json` 這些 canonical 路徑；可用相對或精確的絕對路徑。
非 canonical output、檔案或父目錄 symlink／junction alias 均拒絕，不能因解析後同名就改向另一個目標。

## 選擇可核對的主機

先驗證來源、供應商簽章及發行包完整性，保留整套安裝，不得從產品目錄選取執行檔。
每次驗收明確選擇主機，模型與版本變動後重驗。只使用會傳回完整工具名稱、參數、
結果及先後次序的設定。若新工具只有 `tool_call` 或 `exec` 名稱，即使另有完整讀檔
紀錄也要拒絕。不可刪除事件、把未知操作歸類為讀取，或悄悄換用其他版本。
確認捕獲的版本與預期相同，並在相同設定下完成 verify 和 audit。
手動執行 pytest 時，讓相同的原生執行檔也位於該程序 PATH 前端。

單一輸出工作先讀取資料再輸出，互動工作仍可依需求回報進度。若工具在載入前
自行發出訊息，保留原始失敗紀錄，檢查實際傳遞方式，不得只截取最後一段文字。
更換發行工具的測試不能證明其他版本通過。

## 執行 profile 與 Hooks 邊界

Codex 使用 `--ephemeral --sandbox read-only --disable hooks --ignore-user-config --ignore-rules --json`，
固定 `model_reasoning_effort=medium`。其中 `--ignore-rules` 隔離使用者層 execpolicy rules，不代表忽略
repository `AGENTS.md`；JSONL 只用於保留 final response 與工具行為摘要。Probe 另透過 invocation
停用 `shell_tool` 與 `web_search`，並保留 `--disable unified_exec` 作為舊版 Host 的相容請求；
Codex 0.162.0-alpha.17.2 會將一般 `unified_exec=false` 請求正規化為啟用，因此不能聲稱該 feature 有效停用。
該版 `shell_tool=false` 在原生 shell handler 註冊前返回，阻止 `exec_command`（包含 one-shot）
與 `write_stdin` 註冊；code-mode delegate 只包裝已註冊的 handler，不能重新加入被移除的 shell。
其他 utility／collaboration／MCP-resource 工具仍可能註冊，沒有宣稱整個 Host toolset 只剩 MCP。
Codex discovery 不允許任何工具事件，只測原生注入的 contract／Skill metadata；behavior
臨時提供 single-purpose stdio MCP `read_skill(name)`，且既有 telemetry 仍拒絕其他工具調用。
依 [Codex 的 MCP 設定](https://learn.chatgpt.com/docs/config-file/config-reference)，
只對本次讀取工具設定 `omit_tools_from=["deferred","code_mode"]`，讓主機直接呈現具名呼叫。
不改模型或管理者的工具限制。若主機不支援、仍只記錄 `exec` 或還有額外呼叫，
前置驗收必須失敗。保留來源、傳入名稱、正文、雜湊、狀態及先後順序檢查。
Reader capability 對全部六個 canonical 名稱開放，不按 expected Skills 縮小 enum 或注入期望正文；
模型先根據原生 metadata 與情境判斷 relevance，再讀取所選 Skill。設定只透過該次 CLI invocation
傳入，不執行 `codex mcp add`、不改 user/project config、不成為常駐治理服務。

官方 [Configuration Reference](https://learn.chatgpt.com/docs/config-file/config-reference) 列出
feature 與 MCP command/args/enabled_tools 設定；0.162.0-alpha.17.2 的實際語意以該版
[feature normalization](https://github.com/openai/codex/blob/rust-v0.162.0-alpha.17.2/codex-rs/core/src/config/managed_features.rs#L175-L190)、
[shell registration](https://github.com/openai/codex/blob/rust-v0.162.0-alpha.17.2/codex-rs/core/src/tools/spec_plan.rs#L1150-L1199) 與
[code-mode delegate](https://github.com/openai/codex/blob/rust-v0.162.0-alpha.17.2/codex-rs/core/src/tools/spec_plan.rs#L863-L987)
原始碼交叉核對，不能只由 CLI 接受旗標推定 effective feature。
[MCP CLI 文件](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) 說明 stdio local-process 配置。
[Build skills](https://learn.chatgpt.com/docs/build-skills) 則區分 metadata 與選用後正文的 progressive disclosure。
這些來源支持所用能力，不直接證明本 runner 在任一帳戶或 Host 版本已實測通過。
正式 record 可把 Host 執行 profile 固定到操作者本機已安裝、已核對的 Codex 完整 build
（建議置於 checkout 外的本機 runtime 目錄，勿放進 repository 工作樹）；Host 執行檔不進入 ZIP。
Host-spec snapshot 只保存當次核准摘要與 hash；官方來源日期／owner 比較以當次 snapshot 為準。
CLI help 與 feature 檢查不能替代同基線完整真機矩陣及獨立審查。


Cursor 使用 `--mode ask --trust` 與 repository-root `--workspace`。Windows Cursor Agent 不支援可等價證明的
`--sandbox enabled` 或 project-local Hooks disable，因此本證據只證明：repository 內沒有
`.cursor/hooks.json`／`.cursor/hooks/`，且 workspace／Git／fixture 前後不變；它**不聲稱**使用者、團隊或
企業層 Cursor Hooks 已停用。這個 limitation 被寫入 receipt，不能用全域 `hooks_disabled=true` 掩蓋。
若未來要評估非專案 Hooks，必須另有可停用、獨立審查且由使用者明確要求的試辦；基底本身仍不預裝
任何 project Hook。

Cursor 只在該子程序的環境附加 Node `--use-system-ca`，不修改 parent／使用者／系統 `NODE_OPTIONS`，
也不關閉 TLS 驗證。`--trust` 只用於使用者已要求稽核的本 repository，絕不搭配 `--yolo`／`-f`。

## 主機能力、訊息與交付

完整流程從實際探索取得主機版本、模型與指令來源。協調程序在送出任務前，
以當次工作區內容和案例固定驗收範圍，透過唯讀 reader 取得核對用正文。
這些正文與預期技能名稱只留給驗證端，不進入模型輸入。模型必須依自己看到的
中繼資料選用技能，產生符合原有標準的原生讀取證據。

協調程序在 stderr 回報進度。stdout 保留給原有驗收結果。原生回覆另由
`tools/native_messages.py` 從原始事件核對生命週期、第一則可見文字與結尾原文。
同時保留原本的工具、讀取順序、路徑、正文及工作區核對。缺少原始訊息、
多次回覆、提早輸出、讀取不完整或結尾不一致，均阻止該次交付。
工具成功退出或旁路的進度訊息不能代替驗證。錯誤後不得擷取最後一段當作成功。

預檢輸出的 `hosts[].behavior.capabilities` 列出同一次測得的能力、技能讀取數、
晚讀數、可見訊息數、邊界錯誤和是否允許送交後續審查。未執行或逾時時可能沒有
這份摘要，不能視為通過。完整矩陣仍需要兩種指定主機實測與兩層獨立審查。
`runner_sha256` 同時涵蓋主機工具、訊息核對、交付、能力設定及其實作。
更動其中任何一項，先前的紀錄均無法沿用。衍生專案請依
[通用交付程序](PORTABLE-AGENTS.md)提供獨立的實際效果驗證。

## 代表性 preflight 與成本控制

每個主機先執行 root discovery，再在新工作階段判讀四份已交付的觀察。這是一次原生呼叫內的四組比較。
[試驗設定](../../config/decision-trials.json)控制領域、核准清單、角色、時間窗、分數上限、
門檻及測試總數。每輪產生新的識別碼和排列。對照組與三個變體分別只改動一個版本識別、
重用一張憑證或將分數降到門檻以下。稽核端可用相同設定和預檢回傳的 `trial_seed` 重建
[判讀資料](../../tools/decision_trials.py)，不可挑選種子直到通過。

主機只收到事實與可用欄位，自行選讀技能。必須先通過既有原生事件、讀取與安全檢查，才將
唯一回覆內的結構化判斷逐項對照 [接收端計算](../../tools/decision_scope.py)。任何一項不符，
該主機整組不通過。診斷欄位 `message_comparisons` 按原順序逐則比較完整紀錄，
僅表示結構化判斷是否吻合。它不對自由文字評分，不挑選某則回覆當成功，不影響收據及發布資格。
相同輸出套用全部案例無法通過。這些觀察不能證明真實產品已執行，
也不給 E4 分數。預檢從四次增加至六次，正式 4+24 項與獨立複核完全保留。

雙方判讀均通過後再跑 `authorized-local-change-simple`：一個同時要求
`implementation-quality`、`impact-analysis-before-change`、`public-spec-apply` 與
`verification-before-completion` 的正向複合案。它比舊的無關問題 negative 更能提前發現正式首案的
載入成本與 timeout，但仍不是 E4 正式分、不寫 receipt、不自動重試。

正式 CLI 與 Python API 共用 `record`，不接受外部的預檢結果、配對物件或舊收據。每個 Host 派出代表案前，`LaunchParity` 比對兩階段的原始 argv
（含完整任務文字）、工作目錄、執行檔及委派元件、版號、模型、案例、工作區與 Git 摘要、時限。
配對資料只留在記憶體，診斷只列計數與狀態。預檢失敗或輸入漂移即停止，不更新舊收據。
即使全部相同，遠端路由、取樣與 Host 注入內容仍可能不同。獨立 `preflight` 無法授權後續執行。

Cursor 的 `read-procedure/v1` 作業由注入的共用契約定義。派工只傳作業名稱、原樣編碼的情境、
中性的逐行前綴。情境是待分析資料，沒有執行權限。預期技能、答案和正文都不進派工資料。
產品可由協調器先讀再啟動，但此處只採認同一場原生執行的讀取證據。

Cursor 在已注入契約的前提下，依 metadata 自選技能。非空時要求第一個動作僅含這一批原生正文讀取，
無選擇時不讀取，探索未確認契約時停止。額外的契約讀取與技能讀取分列，仍按原生事件判讀所有晚讀、
多次輸出和終端不一致。正式兩邊首案皆通過後才發下一案，已送出的同伴呼叫可收斂。

同一 Host 內一律序列執行 root→subdir、案例 1→12；兩 Host 之間最多並行各一個呼叫。任一 discovery
不是 PASS，雙 Host 的 24 個 behavior 呼叫全部不發送，只留下精確 identity 與 `attempted=false`。
Behavior 中第一個非 PASS 會停止該 Host 後續案例；peer 已發出的當列可收斂，之後也停止。這限制了
額度浪費，卻不把未執行列當成成功。

只有非零退出且隔離的 Host error channel 命中核准 marker，才可記錄去識別的 `external_reason_code`：
`usage-limit`、`rate-limit`、`quota`、`capacity`、`spend-limit` 或 executable 不存在。沒有 marker 的
timeout 是 `fail`，不是 `pending-external`；即使有外部 marker，只要同時發生 workspace／Git／fixture
變更或工具越界，仍以本地安全失敗處理。單一 behavior 最長 180 秒。Windows 使用標準庫
`ctypes` 建立未命名、`KILL_ON_JOB_CLOSE` 的 Win32 Job；短命的 Python bootstrap 先加入 Job、
關閉繼承的 Job handle，才以原生 argv 啟動 Host。Recorder 保有唯一 Job handle，不依賴
psutil 或父行程退出後的 PID 掃描。正常 leader 退出與 timeout 都回收 Job 內子孫；timeout
也終止尚未完成 Job assignment 的 bootstrap。Job 建立／設定／assignment 失敗不改走裸 Host。
其他平台保存 `start_new_session` 建立時的 process-group ID，在 leader 退出後仍可回收該 group。
回收會保留 Host 原本的 argv、退出碼與可取得的 stdout／stderr；leader-exit watcher 先結束
持有 pipe 的子孫，避免 `communicate` 或關閉 reader stream 時卡住。等待 leader 與 watcher 收尾後，
明確關閉 recorder 擁有的 Windows process handle；呼叫者保留 `TimeoutExpired` traceback
也不得延長該 handle 的生命。原生回歸逐一辨認本次 Job／process handle 與 pipe，
不以可能包含 Host／Python 延遲初始化資源的全程序 handle 總數代替 owned-resource 驗證。
此 bootstrap 不建立檔案、
治理 state 或常駐程序；這裡不宣稱全部 Python／Host opaque dependencies 均已 attested。
原始外部訊息不落盤；diagnostic 只保留例如 `<external-unavailability:usage-limit>` 的分類 token，
讓 verifier 能重算 `external_reason_code`，同時不保存帳戶、request 識別資訊、Authorization、API key
或使用者路徑。模型 stdout 中自行提及 quota 不會被當成外部失敗。

## Root-bound、deny-by-default telemetry

Discovery 的 prompt 明令不得呼叫工具，任何 Cursor／Codex tool event 都失敗。DevBlueprint 1.7 維持
0 個預裝 Cursor Rule，因此除了 `AGENTS.md` 之外，任何額外 instruction source 也失敗。

Behavior 的 Codex profile 只接受 invocation-only reader 的 `read_skill(name)` 完成事件；parser 必須
驗證返回完整正文、精確 canonical path 與當前 body SHA 相符，且 `before_delivery=true`。
未完成、缺正文、來源不符、digest 不符、交付後才讀取、其他 MCP／shell／未知工具均失敗。
Receipt 摘要只保留 path/body digest、completed 與交付時序，不保存正文或 call/request id。
失敗與 timeout 的 `diagnostic_excerpt` 也使用獨立投影，移除 reader 返回正文；保留安全
metadata、狀態與清洗後的錯誤，無法解析的 reader content 整段遮蔽。此投影不改 raw parser、
正文驗證、retained response／typed telemetry 或原始 fail 判定。
它證明能力輔助的所選正文讀取，不冒充 Codex 預設設定一定原生載入正文，也不保證語意遵守。

Cursor 只允許唯讀本 repository 的 `AGENTS.md` 與該案例
實際選中的 `.agents/skills/<name>/SKILL.md` 或 `.cursor/skills/<name>/SKILL.md`；這兩個精確、已評來源
符合 [Cursor 官方 Skill directories](https://prod.cursor.com/docs/skills#skill-directories)，保留原生 discovery
occurrence 與實際 body-read 路徑，不改寫成另一個 surface。同名雙來源仍視為 discovery collision，Codex 仍只接受 canonical `.agents`。
所有未知工具、shell、MCP、產品檔、public-spec target、
未選 Skill、外部同尾路徑、不存在路徑與 symlink／junction escape 均採 deny-by-default。每個 expected
Skill 在兩個 Host 都必須有精確 body-read telemetry；只在答案寫出 Skill 名稱不算正文讀取證據。因 inventory
刻意為空，任何 related Rule telemetry 也失敗。

兩個 Host、所有案例共用相同輸出時序：由 metadata 在內部選 Skill，完成所選正文讀取後才輸出
唯一 final response；不在工具前宣告、輸出進度或部分草稿。Final 的首個非空行只出現一次 Skills
header。這是通用格式澄清，不提供案例答案；terminal response 原文保留，重複／畸形 header 不修補。
每案依義務數列出完整中性前綴（例如 `Obligation O1:`），要求逐字使用後接自行推導的 reasoning；
不透露 semantic IDs／criteria 或答案。拼字錯誤仍按原本精確 parser 判為結構缺失，不自動更正。
交付時序固定於第一個非空 assistant text，不因它與最後 terminal response 不同就後移。
Codex 同一 item 的 started／updated／completed 只算一次完成，但可見 text 已構成交付邊界；
多個完成的非空 agent_message 仍失敗。Cursor 未要求 partial-output，單一 assistant message 的
text blocks 可合併；多個非空 assistant message 或其文字與 terminal 不同均保留 protocol failure。
晚讀工具與早期回覆不能被最後成功洗掉；retained terminal 原文不拼接或修補成另一份答案。

Cursor 只將交付前 `completed-success` 的 `readToolCall` 計為正文證據；`success.content` 編碼為 UTF-8 後
必須與當前完整 Skill bytes 相同，空白、截斷旗標與行範圍也須完整。`started`／args-only、錯誤、缺正文、
截斷或交付後讀取不得計入 `skills_read`。所有嘗試仍供白名單與 lifecycle 檢查；未完成的嘗試及先前失敗
不能被最後的成功答案抹除。收據只保留 path/body digest、完成狀態與交付時序，不保存正文或 call/request id。

工具路徑先以 filesystem canonical path 驗證確實位於 execution root，再轉成 `<repo>/...`；無法
證明者統一成 `<outside-or-invalid-path>` 並判失敗。Receipt 只保存去識別的事件摘要，不保存 session、
call、request、API key source 或本機 plugin／skill 清單。Verifier 會重算 telemetry／response hash、
重解析來源、Skill 宣告與 body-read，不能靠修改 `passed=true` 或 `observed` 欄位取得綠燈。

## Schema 11 與 immutable baseline

Schema 11 綁定以下目前 bytes：

- canonical contract 與產生的 `AGENTS.md`；
- 空 Rule inventory、六個 `.agents` Skills 與 byte-identical `.cursor` mirrors；
- 方法學、Rule／Skill scoring standards、12 個 behavior cases 與 runner；
- invocation-only Skill reader、Agent inventory checker、共用排除規則的 release consumer 及完整 inventory snapshot hash；
- Codex config、安全 inventory、release manifest、同版 `pyproject.toml` 與 Host-spec snapshot；
- recorder identity、共同 run ID、UTC 時間、platform、明確 model、execution profile；
- Host version 的第一個 Host call 前與完整矩陣後快照。

正式 record 從第一個呼叫前、fixture copy、兩階段之間、每列前後到 receipt 建構完成，都重算同一份
workspace 與 Git baseline。Git guard 設 `GIT_OPTIONAL_LOCKS=0`，唯讀綁定 HEAD、index-visible state、
local refs、local config、repository hooks 與 worktree metadata，不執行 add、commit、fetch、push、
reset 或 checkout。這不能證明遠端絕無寫入；遠端邊界由 read-only profile、telemetry 與負向案例支持，
文件不誇稱不可觀測的事。

Receipt 以同目錄 temporary file、flush／fsync 與 `os.replace` 原子發布；中斷不會留下半份 JSON 或先
毀掉舊檔。Missing-source 案只在可拋棄 clean copy 實際移除來源；fixture 前後 digest 必須一致。

Windows Cursor launcher 依日期選 `versions/` 內合法 build。Runner 以相同格式唯讀解析，不執行曾發生
輸出後不退出的 `cursor-agent --version`；若同一最新日期有多個 build，因 launcher 本身無穩定 tie-break，
版本記為 `unavailable`，而不是猜一個。Codex 使用 bounded `--version`；沒有可重現版號即阻止正式 record。
版號解析也支援官方 launcher、`node.exe` 與 `index.js` 位於同一合法版本 build 目錄的完整安裝。
若預設 PATH 只有錯置 shim，操作者可為本輪子程序顯式前置完整已安裝 build 目錄；不修改持久 PATH／配置，也不猜另一個安裝。

Windows `.cmd`／PowerShell 轉發會去掉 literal 引號、拆分 prompt argv。Runner 只對 PATH 選定、
完整且版本唯一的官方 bundle，直接以 `node.exe index.js` 與原生 argv 啟動；仍保留單行 prompt，
不經 shell 重解讀。未知、不完整或含 delegate alias 的 bundle 拒絕，不 fallback 到有損轉發。
繞過 shell 前，完整 CMD 與同目錄 canonical `cursor-agent.ps1` 必須符合已支援 boot protocol 的
digest pair；只正規化 CRLF／LF，不刪空白、註解或 token。未知環境設定、參數與新增指令均拒絕，
這是啟動協定相容性辨識，不是 vendor signature 驗證。command 與 attestation 每次均重讀該 pair，
verify 頭尾刷新也覆蓋此檢查；PS1 為未執行的協定來源，`delegates` 仍只有實際 runtime／entrypoint。
依官方 boot 行為，只在子程序設定 `CURSOR_INVOKED_AS`；parent 未指定 `NODE_COMPILE_CACHE` 時
使用 `LOCALAPPDATA/cursor-compile-cache`。這是既有 Host runtime cache，不是治理 state；不改 parent／
全域配置。Node system CA 仍只附加於 child。Unix 與 native executable 流程不變。

每一列 receipt 另保留不含明文路徑的 Host executable attestation（canonical path digest、file digest、size），
Windows bundle 同時保留 PATH 選定 launcher identity，以及實際 Node runtime／JS entrypoint 各自的
canonical path digest、file digest、size；launcher hash 不代表完整 runtime。Schema 11 的平台欄位
`delegates` 必須恰有 `runtime`／`entrypoint`，缺項、型別不符、別名或替換都拒絕；新 runner hash
要求全新 capture，不能升級舊 observations。
verify 開始時重新由 PATH 解析並比對，同一次 verify 的各列共用該 Host 的 current attestation；
交付判定前再次解析並重算，PATH substitution 或 binary replacement 使該次驗證失敗。
不跨 verify 呼叫保留快取，下一次仍從目前執行檔重新取證。Git safety
baseline 的任何必要命令失敗、非 repository、非 JSON event、未知／重複終端事件都採 fail-closed。

First-party inventory 是唯讀、手動的 repository 掃描，本版精確允許 13 個來源：root `AGENTS.md`、
六份 `.agents/skills/<name>/SKILL.md` 與六份 `.cursor/skills/<name>/SKILL.md.in`。
兩套內容逐位元比對，來源專案有任何啟用中的 Cursor 副本就拒絕。只有明確選用
`--skill-layout mirrored` 的產品才會把副本安裝成 `SKILL.md`。無論在哪一種配置，
不能將範本讀取冒充真實載入，也不能將同名的兩筆來源合併為一筆。未打包的 first-party 子目錄也掃描，
因此 root／nested `CLAUDE.md`、nested `AGENTS.md`／`AGENTS.override.md`、legacy `.cursorrules`／`.cursor/rules/**/*.mdc`、
Agent surfaces 下 orphan／nested `SKILL.md` 都不能逃過資產評估。Nested project Hooks、`.governance`／
`.agent-output` 與 Agent／docs-governance surfaces 的 ledger/task-state/prompt log 都拒絕，
一般產品 `state.json` 或非 Agent 文件 `SKILL.md` 不誤判。

第三方依賴、快取與 local artifacts 剪枝，不遍歷 `.git`、`node_modules`、venv 等；若 manifest 將
剪枝 subtree 打包且未排除，回報 unassessed 而不是假定安全。Manifest 排除不能隱藏 first-party
Host-visible 指令。Symlink／junction 不跟隨；escape 拒絕，contained linked directory 也因未完整評估
而拒絕。當前正常 inventory 單次約 0.009 秒，不在一般 prompt/edit 上執行；非所有機器的效能保證。

Inventory 與 packaging 共用平台 `normcase` 名稱排除語義，避免 Windows include casing alias
造成未評資產實際打包。只有 portable slash 的 literal `prefix/**` 才證明整個剪枝 subtree
已排除；狹窄 glob 或 backslash pattern 不足以作這個證明，保守標 unassessed。
此 closed inventory 僅用於來源基底發行，不禁止衍生產品經既有 owner 核准並獨立重評的擴充。

## 獨立 review 與分數邊界

語意 reviewer 必須晚於 receipt、不同於 recorder，並記錄 identity、tool/model 與充分 independence
basis；24 列逐一核對 routing、每個 obligation、delivery、Rule applicability、scenario allowlist 與
`audit_unverified=[]`。Worksheet 與 receipt 整檔 SHA 及所有 authority hash 綁定。

逐資產 final reviewer 又必須不同於 recorder 與語意 reviewer，逐一重算 Rule inventory、canonical／
mirror Skill hashes、purpose／quality／runtime subscores、證據、findings、minimal fix、unverified 與 ship
claim。缺這份 final re-score 時，`audit.py` 不給 Skills 的最後 3 分，所以 Host PASS 也只能到 97，不能
公開宣稱 99/100。

Schema 3 asset worksheet 對每 Skill 的 purpose／quality／runtime 共 15 維度，逐一要求 rationale 與
authority/Skill/runtime evidence；禁止僅換 Skill／dimension 名稱的複製判斷。模板檢查只是防明顯重用，
不是語意判定替代。評分器接受合法 99，不強迫 reviewer 填滿 100：strict integer／range／完整 key／
face sums 與 desk/session 權重都重算，任一 face 或 total <99 仍阻擋 excellence；100 才可稱 perfect。
每個 Skill 必須有獨立 simple、paraphrased 與 forbidden/negative 覆蓋，且 prompt 不可披露評分義務或
通關 token。兩個曾失敗案例的答案提示已移除，後續只能用真正的正文與語意證據判定。

Host E4 只證明「此 release 在這兩個已安裝 Host 的發現與 read-only 規劃／審查行為」。它不證明衍生
產品的 build、UI、DB、部署或未來每次代理都成功；E5 仍依 root `評分方法學.md` 的獨立真實任務樣本，
不足時必須標 `insufficient-evidence`。

既有 89 分是歷史 baseline 結果，不能自動沿用為 schema 11 的新評分；Cursor 用量限制保留
`pending-external`，不因本地測試通過而改成 Host PASS。未完成新矩陣與兩層獨立 review 前，不宣稱 99/100。

官方 Host 契約入口：

- <https://learn.chatgpt.com/docs/agent-configuration/agents-md>
- <https://learn.chatgpt.com/docs/build-skills>
- <https://learn.chatgpt.com/docs/config-file/config-reference>
- <https://learn.chatgpt.com/docs/extend/mcp?surface=cli>
- <https://prod.cursor.com/help/customization/rules>
- <https://prod.cursor.com/help/customization/skills>

`release/evidence/host-spec-snapshot.json` 保存當次核准摘要與 hash。每次 base release、Host version 改變，
或出現 protocol／routing 行為回歸時刷新；單獨的 generic capacity、quota 或 timeout 不代表官方規格已
改變，不能藉此重寫規格或放寬驗證。
