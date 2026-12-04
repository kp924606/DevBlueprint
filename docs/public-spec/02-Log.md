---
status: Reference
layer: L3
bundle: public-spec
---

# Log

> **公版（L3 Reference）** — 不含專案名稱與業務功能名。專案實例見 `docs/projects/<id>/`；技術契約見 `docs/正式契約-*.md`。

文件版本

Version 1.1

文件目的

Log 格式、**動作／事件／行為識別**、**非阻塞寫入**、遮罩與保存之規格。`ErrorCode` SSOT 見 [`10-ErrorCode-清單.md`](10-ErrorCode-清單.md)（本檔不重複錯誤表）；驗收見 [`09-驗收.md`](09-驗收.md)。路徑／sink／Only-1 見 [`01-Config.md`](01-Config.md)、[`00` § 單一來源](00-套件索引.md#單一來源only-1禁止後援)。

1) 系統名稱

Log 紀錄管理／LoggingManagement

2. 系統功能

2-1. Log 可變參數（路徑、等級、保存、輸出目標、遮罩、多 sink）**必須**由 [`01-Config.md`](01-Config.md) 宣告並驗證。備援 sink 僅限 Config **事先完整列舉**之第二 sink（見 §3-7-3），**不得**為執行期後援路徑。

2-3.Log 必須支援 TEST 測試區與 PROD 正式區分離設定。

2-4.Log 必須支援以下類型：
2-4-1. System Log：系統執行紀錄。
2-4-2. Error Log：錯誤紀錄。
2-4-3. Exception Log：例外紀錄。
2-4-4. Access Log：存取紀錄。
2-4-5. API Log：API 呼叫紀錄。
2-4-6. Operation Log：使用者操作紀錄。
2-4-7. Audit Log：稽核紀錄。
2-4-8. Security Log：安全事件紀錄。
2-4-9. Deployment Log：建置與部署紀錄。
2-4-10. Database Log：資料庫操作紀錄。
2-4-11. Job Log：排程與背景作業紀錄。
2-4-12. License Log：授權驗證紀錄，若系統有授權功能。
2-4-13. Integration Log：第三方服務整合紀錄。
2-4-14. Performance Log：效能紀錄。
2-4-15. HealthCheck Log：健康檢查紀錄。

2-4-附:第 5 章未另立專節之 Log 類型（含 2-4-3 Exception、2-4-13 Integration、2-4-14 Performance、2-4-15 HealthCheck），其紀錄義務與必記欄位**準用 5-2 Error Log**（與 Error 合併記錄規則），並須於 `LogType` 或 `AdditionalData` 標示實際事件分類；**5-2 各子項僅於該事件性質適用時填寫**（例如非錯誤之 HealthCheck／效能度量，無須強制填寫例外類型、回滾狀態等），不適用之欄位依 **3-9-30**、**6-5** 辦理。不得因未專節而省略紀錄，亦不得發明未於 Config 列舉之輸出目標、路徑或等級。

2-5.前端必須記錄前端必要事件，但不得記錄機敏資料。

2-6.後端必須記錄後端必要事件，包含 API、商業邏輯、資料庫、授權、安全與錯誤資訊。

2-7.Log 紀錄整體過程資訊與結果，包含：
2-7-1. 建置開始時間。
2-7-2. 建置結束時間。
2-7-3. 部署開始時間。
2-7-4. 部署結束時間。
2-7-5. 選擇環境 TEST 或 PROD。
2-7-6. 使用的 Config 檔案。
2-7-7. 建置版本。
2-7-8. 部署目標。
2-7-9. URL。
2-7-10. Port。
2-7-11. 成功或失敗結果。
2-7-12. 錯誤代碼。
2-7-13. 錯誤原因。
2-7-14. Log 檔案位置。

2-8. Log 必須可協助判斷以下問題（**每一筆**須能回答「哪個動作／事件／行為」）：

| # | 問題 |
|---|------|
| 2-8-1 | 哪個時間發生 |
| 2-8-2 | 哪個環境發生 |
| 2-8-3 | 哪個功能／模組發生（`ModuleName`） |
| 2-8-4 | 哪個使用者或系統來源觸發 |
| 2-8-5 | **哪個動作、事件、行為**（`EventCode`、`EventName`、`ActionType`、`FunctionName`） |
| 2-8-6 | 對哪個目標資源（`TargetResource`／`AdditionalData` 內 `TargetId` 等） |
| 2-8-7 | 哪個 API 或 Service |
| 2-8-8 | 哪個資料庫操作 |
| 2-8-9 | 哪個部署步驟 |
| 2-8-10 | 發生原因（`Message`） |
| 2-8-11 | 錯誤代碼（`ErrorCode`，須登錄於 `10-ErrorCode-清單.md`） |
| 2-8-12 | `TraceId`／`CorrelationId` |
| 2-8-13 | 行為階段（`BehaviorPhase`：Start／Success／Failure／Retry 等） |
| 2-8-14 | 是否已停止流程 |
| 2-8-15 | 資安或資料遺失風險 |
| 2-8-16 | 是否需要管理者處理 |

3. 系統設計

3-1.Log 設計必須支援 windows、linux、unix、docker 等主流執行平台。

3-2.Log 路徑必須由 Config 設定，不得寫死在程式碼內。

3-3.Log Level 必須由 Config 設定，不得寫死在程式碼內。

3-4.Log 保存天數必須由 Config 設定，不得寫死在程式碼內。

3-5.Log 是否輸出至 Console、File、Database、外部監控平台，必須由 Config 設定。

3-6.Log 不得因寫入失敗而自動改用其他未定義路徑。

3-7.Log 寫入失敗時，系統必須依影響範圍處理：
3-7-1. 若為啟動必要 Log 寫入失敗，系統必須停止啟動。
3-7-2. 若為部署 Log 寫入失敗，部署流程必須停止。
3-7-3. 若為一般操作 Log 寫入失敗，系統必須記錄至安全的備援錯誤通道，但該備援通道必須事先於 Config 與主要 sink 一併完整列舉（類型、路徑或連線、優先順序與失敗時行為），且不得為執行期才決定之隱性路徑。
3-7-4. 若未定義備援通道，不得自行 fallback（見 §2-1、[`00` § 單一來源](00-套件索引.md#單一來源only-1禁止後援)）。

3-7-5. 若 Config 宣告**多個 sink**（見第 **8-5** 條），各 sink 之寫入失敗處理須完全依該 Config 內對每一 sink 之明示策略（含順序、是否繼續嘗試下一 sink、是否視為致命而中止流程等）；**不得**對已失敗之 sink 改用任何未列舉之替換目標、路徑或等級。

3-8.Log 格式必須使用結構化 **JSON Lines（JSONL）**，且每一筆事件**恰好一個物理行**；細部要求見第 **6** 章。

3-9.Log 必須至少包含以下欄位：
3-9-1. Timestamp。
3-9-2. EnvironmentName。
3-9-3. ApplicationName。
3-9-4. ApplicationVersion。
3-9-5. LogLevel。
3-9-6. LogType。
3-9-7. EventCode。
3-9-8. EventName。
3-9-9. Message。
3-9-10. TraceId。
3-9-11. CorrelationId。
3-9-12. RequestId。
3-9-13. UserId。
3-9-14. UserName。
3-9-15. ClientIp。
3-9-16. UserAgent。
3-9-17. Source。
3-9-18. ModuleName。
3-9-19. FunctionName。
3-9-20. ErrorCode。
3-9-21. ExceptionType。
3-9-22. StackTrace。
3-9-23. DurationMs。
3-9-24. Result。
3-9-25. AdditionalData。
3-9-26. ActionType。
3-9-27. BehaviorPhase。
3-9-28. TargetResource。

3-9-30.「得使用 `null` 或省略鍵」僅適用於具**數值度量語意**之欄位（例如 `DurationMs`、計數、位元組大小、`AdditionalData` 內之數值度量等，詳 6-5）；其餘字串與識別欄位不得僅因不便填寫而任意省略，並應符合 6-7、6-8 及其他特別條文。**若 6-7、6-8 或其他特別條文明示該字串欄位得為 `null`（或 6-7 之 `System`），則不受本條「僅限數值度量」之限制。**

3-9-31. **`EventCode` 與 `ErrorCode`（分工）**：

| 欄位 | 用途 |
|------|------|
| `EventCode` | 事件分類之穩定識別（例：`API-REQUEST-END`、`USER-LOGIN-FAIL`） |
| `EventName` | 人類可讀事件名（英文 PascalCase 或專案約定） |
| `ErrorCode` | 錯誤、失敗、可對外回報語意；**必須**存在於 [`10-ErrorCode-清單.md`](10-ErrorCode-清單.md) |
| `ActionType` | 動作類型（例：`Create`、`Update`、`Delete`、`Login`、`Deploy`、`Query`） |
| `BehaviorPhase` | 行為階段：`Start`、`Success`、`Failure`、`Retry`、`Cancel` |
| `TargetResource` | 操作目標摘要（例：`Session:12345`、`Table:UserAccount`） |

無錯誤語意時 `ErrorCode` 依 **3-9-30**、**6-5** 處理。`EventCode` 與 `ErrorCode` **不得**互填同一字串冒充。

3-9-32. `AdditionalData` 必須為淺層 JSON 物件（鍵值結構清楚、避免任意深度巢狀）；**單筆事件**之序列化大小上限、是否允許巢狀深度、欄位白名單或禁止鍵名等，須由 Config 宣告並通過驗證，不得寫死於程式；禁止寫入未經遮罩之大量原始 Request／Response 或等同二進位 blob。可含 `TargetId`、`HttpStatusCode`、`BatchId` 等輔助「哪個行為」之鍵，但**不得**取代 §3-9-31 必填識別欄位。

---

## 3A. 非阻塞寫入與效能隔離（強制）

3A-1. **不得阻塞業務**：Log 寫入**不得**使原本動作、其他邏輯明顯變慢，亦**不得**要求「寫入 Log 完成後」才執行下一步業務程式碼（同步 `await` sink 完成僅允許於啟動／關閉等生命週期邊界，且須在 SD 明訂）。

3A-2. **實作要求**：

| 項目 | 要求 |
|------|------|
| 模式 | 採非同步佇列、背景 flush、或框架內建 async sink（如 Serilog `Async`） |
| Hot path | API 請求處理、UI 互動回呼、高頻迴圈內**禁止**同步磁碟 IO 逐行寫檔 |
| 批次 | 允許緩衝後批次寫入；遺失風險須由 Config 宣告（例如程序崩潰時最多丟失 N 筆） |
| 失敗 | 依 §3-7 處理；**不得**因 Log 失敗改寫業務成功／失敗結果 |

3A-3. **與稽核、安全事件**：Audit／Security 若法規要求「寫入成功才視為完成」，須在**領域服務層**明訂與 Log 基礎設施之分工（例如 Audit 寫 DB 與寫 File Log 分離）；**不得**預設全站同步等待 File Log。

3A-4. **量測**：效能測試應比對「關閉 Log」與「開啟 Log」之 P95 延遲；若開啟 Log 使 P95 惡化超過專案 SD 閾值，須調整等級、取樣或 sink，而非改為同步阻塞。

3-10.PROD Log 不得對一般使用者顯示 StackTrace。

3-11.PROD Log 可保存 StackTrace 於受保護儲存區，但必須限制權限。

3-12.TEST Log 可顯示較詳細除錯資訊，但仍不得顯示明文 Secret。

3-13.Log 必須支援 TraceId 或 CorrelationId，使前端、後端、資料庫與第三方 API 的同一次請求可串接追蹤。

3-13-附:與**單一 HTTP 請求**相關之事件，`TraceId` 必須有值（得由後端依 **3-16** 產生）。**跨多請求、多服務或批次作業**之關聯以 `CorrelationId` 為之；無此語意時 `CorrelationId` 依 **3-9-30**、**6-5** 處理。`RequestId` 若上游已提供則必須沿用並寫入欄位；無則依 **3-9-30**、**6-5** 處理。

3-14.前端呼叫後端API 時，應附帶 RequestId 或 TraceId。

3-15.後端接收到 RequestId 或 TraceId 後，必須延續該追蹤識別碼。

3-16.若 前端未提供 TraceId，後端必須產生新的 TraceId。

3-17.Log 寫入格式必須一致，不得同一系統內混用多種不可解析格式。

3-18.Log **機器時間欄**必須統一為 UTC（ISO-8601 可解析）；不得同一系統混用未標示時區之牆鐘。

3-19.Log／Audit **給人閱讀的摘要或 CLI 呈現**必須符合 `01-Config.md` §6A：`Asia/Taipei`（UTC+8）與格式 `yyyy-MM-dd HH:mm:ss`。Config 必須宣告 `TimeZone = Asia/Taipei`。

3-20.Log 檔案之**目錄結構、檔名組成要素、環境區隔、切檔與保留參數**之唯一敘事來源為第 **8-4** 條；本章其他條款若有路徑／檔名／切檔描述與 8-4 牴觸，以 **8-4** 為準。

3-21.Log 檔案不得使用模糊名稱，例如：
3-21-1. `log.txt`
3-21-2. `error.txt`
3-21-3. `final.log`
3-21-4. `new.log`
3-21-5. `temp.log`

4. Log Level 規格

4-1.Log Level 必須支援以下等級：
4-1-1. Trace。
4-1-2. Debug。
4-1-3. Information。
4-1-4. Warning。
4-1-5. Error。
4-1-6. Critical。

4-2.Trace 用於非常詳細的流程追蹤，PROD 預設不得啟用，除非短時間診斷並經授權。

4-3.Debug 用於開發與測試除錯，PROD 預設不得啟用，除非短時間診斷並經授權。

4-4.Information 用於一般系統事件，例如啟動、停止、登入成功、操作成功、部署成功。

4-5.Warning 用於非致命但需要注意的事件，例如重試、延遲、快過期、接近容量上限。

4-6.Error 用於功能失敗、API 失敗、資料庫失敗、驗證失敗、外部服務失敗。

4-7.Critical 用於系統無法啟動、資料可能遺失、安全風險、授權失效、部署失敗或服務不可用。

4-8.TEST 建議 Log Level：
4-8-1. Debug。
4-8-2. Information。
4-8-3. Warning。
4-8-4. Error。
4-8-5. Critical。

4-9.PROD 建議 Log Level：
4-9-1. Information。
4-9-2. Warning。
4-9-3. Error。
4-9-4. Critical。

4-10.PROD 若啟用 Debug 或 Trace，必須有以下限制：
4-10-1. 必須由管理者授權。
4-10-2. 必須設定自動關閉時間。
4-10-3. 必須記錄啟用人。
4-10-4. 必須記錄啟用原因。
4-10-5. 必須不得輸出 Secret 明文。
4-10-6. 必須產生稽核紀錄。

5. Log 類型規格

> 各小節「必須記錄」為權威條款；Log 類型清單見 §2-4。

5-1.System Log

必須記錄：
5-1-1. 系統啟動。
5-1-2. 系統停止。
5-1-3. Config 載入成功。
5-1-4. Config 載入失敗。
5-1-5. 環境名稱。
5-1-6. 系統版本。
5-1-7. 啟動 URL。
5-1-8. 啟動 Port。
5-1-9. 啟動失敗原因。

5-2.Error Log

必須記錄：
5-2-1. ErrorCode。
5-2-2. ErrorMessage（JSONL 欄位鍵名為 **Message**，與 3-9-9 及第 6 章範例一致，語意相同）。
5-2-3. ExceptionType。
5-2-4. StackTrace，PROD 僅能保存於受保護區。
5-2-5. ModuleName。
5-2-6. FunctionName。
5-2-7. TraceId。
5-2-8. 發生時間。
5-2-9. 是否已中止流程。
5-2-10. 是否已回滾交易。

5-3.Access Log

必須記錄：
5-3-1. 使用者識別。
5-3-2. ClientIp。
5-3-3. UserAgent。
5-3-4. RequestPath。
5-3-5. HTTP Method。
5-3-6. StatusCode。
5-3-7. DurationMs。
5-3-8. TraceId。

5-4.API Log

必須記錄：
5-4-1. API 路徑。
5-4-2. HTTP Method。
5-4-3. RequestId。
5-4-4. TraceId。
5-4-5. StatusCode。
5-4-6. DurationMs。
5-4-7. 呼叫來源。
5-4-8. 錯誤代碼。
5-4-9. 不得記錄完整密碼、Token、Secret。
5-4-10. Request Body 若包含機敏資料必須遮罩。

5-5.Operation Log

必須記錄：
5-5-1. 使用者。
5-5-2. 操作時間。
5-5-3. 操作功能。
5-5-4. 操作類型。
5-5-5. 操作目標。
5-5-6. 操作結果。
5-5-7. TraceId。
5-5-8. ClientIp。
5-5-9. UserAgent。

5-6.Audit Log

必須記錄：
5-6-1. TableName 或 ResourceName。
5-6-2. RecordId。
5-6-3. ActionType。
5-6-4. OldValue。
5-6-5. NewValue。
5-6-6. ChangedBy。
5-6-7. ChangedAt。
5-6-8. SourceIp。
5-6-9. TraceId。
5-6-10. 機敏資料必須遮罩或加密。

5-6-11. `OldValue`／`NewValue` 之內容適用第 **7** 章遮罩鍵名與規則；不得輸出未經遮罩之完整個資、Secret、ConnectionString 或可還原之全文業務資料；必要時得改存欄位指紋、摘要或欄位級遮罩後之片段。

5-7.Security Log

必須記錄：
5-7-1. 登入成功。
5-7-2. 登入失敗。
5-7-3. 登出。
5-7-4. Token 驗證失敗。
5-7-5. 權限不足。
5-7-6. 嘗試存取未授權 API。
5-7-7. 密碼修改。
5-7-8. 帳號鎖定。
5-7-9. 權限異動。
5-7-10. Config 異動。
5-7-11. Secret 異動。
5-7-12. 偵測疑似攻擊行為。
5-7-13. CORS 異常。
5-7-14. SQL Injection 嘗試。
5-7-15. XSS 嘗試。

5-8.Deployment Log

必須記錄：
5-8-1. 執行腳本名稱。
5-8-2. 執行人員。
5-8-3. 執行時間。
5-8-4. 選擇環境。
5-8-5. 使用 Config。
5-8-6. 建置版本。
5-8-7. 部署目標。
5-8-8. URL。
5-8-9. Port。
5-8-10. 執行結果。
5-8-11. 錯誤訊息。
5-8-12. 停止原因。
5-8-13. Log 檔案位置。

5-9.Database Log

必須記錄：
5-9-1. 資料庫連線成功。
5-9-2. 資料庫連線失敗。
5-9-3. Migration 開始。
5-9-4. Migration 成功。
5-9-5. Migration 失敗。
5-9-6. SQL 執行錯誤。
5-9-7. 交易 Rollback。
5-9-8. Deadlock。
5-9-9. Query Timeout。
5-9-10. 慢查詢。
5-9-11. 資料庫名稱，但不得記錄密碼。
5-9-12. ConnectionString 必須遮罩。

5-10.Job Log

必須記錄：
5-10-1. JobName。
5-10-2. JobId。
5-10-3. 開始時間。
5-10-4. 結束時間。
5-10-5. 執行結果。
5-10-6. 處理筆數。
5-10-7. 成功筆數。
5-10-8. 失敗筆數。
5-10-9. 錯誤原因。
5-10-10. 下次執行時間。

5-11.License Log

必須記錄：
5-11-1. 授權模式。
5-11-2. 授權驗證時間。
5-11-3. 授權驗證結果。
5-11-4. 授權到期日。
5-11-5. 授權伺服器回應狀態。
5-11-6. 授權已過期。
5-11-7. 授權已停用。
5-11-8. 授權快取更新。
5-11-9. 設備識別資訊需遮罩。
5-11-10. LicenseKey 不得明文記錄。

6. Log 格式規格

6-1.必須使用 **JSON Lines（JSONL）**：每一筆事件為**恰好一個物理行**（單行），檔案層級不得輸出多行 pretty JSON。

6-1-附:JSONL 檔案及寫入 Console 之文字序列化，字元編碼必須為 **UTF-8**。

6-2.每一筆 Log 必須是一個完整事件。

6-3.每一筆 Log **不得**以排版目的跨越多行；`StackTrace` 或其他可能含換行內容之欄位，必須於 JSON 字串內使用跳脫（例如 `\n`）表達換行，使整筆事件仍維持單一物理行。

6-4.Log 範例（展示為單行；實際寫入亦須為單行，不得美化換行）：

{"Timestamp":"2026-01-01T10:30:00+08:00","EnvironmentName":"PROD","ApplicationName":"ProjectName","ApplicationVersion":"1.0.0","LogLevel":"Error","LogType":"API","EventCode":"API-REQUEST-END","EventName":"ApiRequestFailed","ActionType":"Create","BehaviorPhase":"Failure","TargetResource":"Activity:draft-001","Message":"API request failed.","TraceId":"trace-xxxxxxxx","CorrelationId":"corr-xxxxxxxx","RequestId":"req-xxxxxxxx","UserId":"user-001","ClientIp":"192.168.1.100","UserAgent":"MaskedOrNormalUserAgent","Source":"後端","ModuleName":"ActivityManagement","FunctionName":"CreateActivity","ErrorCode":"ACTIVITY-CREATE-001","ExceptionType":"ValidationException","StackTrace":"Line1\nLine2","DurationMs":125,"Result":"Failed","AdditionalData":{"HttpStatusCode":400}}

6-5.具**數值度量語意**之欄位（例如 `DurationMs`、計數、位元組大小、`AdditionalData` 內之數值度量等）若無資料，得使用 `null` 或省略該鍵；**非**數值度量之欄位不適用任意省略，仍須符合 3-9 與 6-7、6-8 等特別規定。任何欄位皆不得以錯誤、猜測或占位假資料填充。

6-6.Log 不得為了避免空值而填入假資料。

6-7.Log 中的 UserId 若無登入使用者，應填 null 或 System，不得自行猜測。

6-8.Log 中的 ClientIp 若無法取得，應填 null，不得自行填 127.0.0.1。

6-9.Log 中的 EnvironmentName 必須與 Config 相同。

6-10.Log 中的 ApplicationVersion 必須與建置版本相同。

7. Log 遮罩規格

7-1.以下欄位必須遮罩：
7-1-1. Password。
7-1-2. ConfirmPassword。
7-1-3. OldPassword。
7-1-4. NewPassword。
7-1-5. Token。
7-1-6. AccessToken。
7-1-7. RefreshToken。
7-1-8. JwtSecret。
7-1-9. Secret。
7-1-10. ApiKey。
7-1-11. PrivateKey。
7-1-12. PublicKey，依安全規格決定是否遮罩。
7-1-13. ConnectionString。
7-1-14. LicenseKey。
7-1-15. Cookie。
7-1-16. SessionId。
7-1-17. Authorization Header。
7-1-18. CreditCard。
7-1-19. 身分證號。
7-1-20. 手機號碼。
7-1-21. Email，依系統需求部分遮罩。
7-1-22. 地址。

7-2.遮罩範例：
7-2-1. Password = `******`
7-2-2. Token = `eyJ...MASKED`
7-2-3. ApiKey = `abcd****wxyz`
7-2-4. Email = `te***@example.com`
7-2-5. Phone = `0912***789`

7-3.PROD 必須啟用 Log 遮罩。

7-4.TEST 也必須啟用 Log 遮罩，因 TEST 仍可能包含測試帳密或敏感資料。

7-5.禁止以 Debug 或 Trace 為理由輸出明文 Secret。

7-6.禁止將完整 Request Header 原樣輸出至 Log。

7-7.禁止將完整 Request Body 原樣輸出至 Log，除非已通過遮罩與欄位白名單。

7-8.禁止將完整 Response Body 原樣輸出至 Log，除非已通過遮罩與欄位白名單。

8. Log 儲存規格

8-1. Log 根路徑由 Config 設定；TEST／PROD **必須**分離且不得共用（§2-1）。

8-4.Log 檔案儲存路徑與檔名結構（SSOT）
8-4-1. 本條為 Log **根路徑、目錄階層、檔名組成、環境字串、切檔觸發與保留天數參數**之唯一敘事來源；與本檔其他條款牴觸時以本條為準。
8-4-2. 路徑骨架（僅示意目錄與檔名版型；**`./log`、`/log` 等前綴字樣並非執行期寫死值**，實際根路徑與分隔符仍須完全由 Config 提供並通過驗證）：
8-4-2-1. TEST：於專案建置後可寫入之工作目錄下，`./log/TEST/{yyyyMMdd}/{專案名稱}_yyyyMMdd_HHMMSS.log`
8-4-2-2. PROD：`/log/PROD/{yyyyMMdd}/{專案名稱}_yyyyMMdd_HHMMSS.log`
8-4-3. `{專案名稱}`、`{yyyyMMdd}`、`{HHMMSS}`、根目錄前綴等，皆須為 Config 已宣告且已驗證之欄位；不得於執行期改用未列舉路徑或隱性預設目錄。
8-4-4. **整點切檔**：若 Config 啟用「每整點切檔」，應於整點建立新檔；與 **8-6** 並存時採「**滿足任一即切**」，除非 Config 明定 AND（仍須符合 §3-7-4）。
8-4-5. **保留與刪除**：超過 Config 所定保存天數之檔案應刪除；保存天數、單檔大小上限、整點切檔開關等，皆須為 Config 欄位。
8-4-6. **預設值與「禁止 fallback」之優先序：**
8-4-6-1. 本檔或他檔所載「建議」「預設 7 天」「預設 10MB」等語，**僅**允許作為 **Config 範本（sample／template）** 內之初始值說明，供人或部署流程複製後填入正式 Config；**不得**內建於應用程式作為執行期缺省值自動補齊。
8-4-6-2. Config 缺欄、驗證失敗或無法寫入：**停止啟動／停止部署／明確錯誤**（見 §3-7、第 **9** 章），不得執行期改路徑、等級或刪減必填欄位。

8-5.Log 儲存方式可包含：
8-5-1. File。
8-5-2. Database。
8-5-3. Console。
8-5-4. 外部監控平台。
8-5-5. SIEM。
8-5-6. Cloud Logging。
8-5-7. Docker stdout/stderr。

8-6.Log 檔案必須支援輪替，至少得由 Config 宣告以下兩類條件之一或兩者並存：
8-6-1. 日期或檔期條件（例如日切、整點切，依 Config）。
8-6-2. 單檔大小達上限。
8-6-3. **8-6-1 與 8-6-2 滿足任一即觸發輪替**（無須兩者同時滿足）；若 Config 定義額外觸發條件，須明文寫清與本條為 OR 或 AND，且不得牴觸「禁止 fallback」。

8-7. 保存期限、單檔上限、整點切檔等：見 **8-4-5**、**8-4-6**、**8-6**；不得程式內建執行期預設值。

## 9. 錯誤代碼（與登錄表分工）

9-1. 所有 `ErrorCode` 之**完整、唯一、開發期同步更新**登錄表見 **[`10-ErrorCode-清單.md`](10-ErrorCode-清單.md)**。

9-2. 本檔 Log 規格要求：寫入 `ErrorCode` 欄位時，字串**必須**與登錄表某一列一致；禁止僅在程式常數存在而未登錄。

9-3. Log 相關範例代碼（如 `LOG-CONFIG-001`）定義於 [`10-ErrorCode-清單.md`](10-ErrorCode-清單.md)；驗證步驟見 [`09-驗收.md` §6-3-1](09-驗收.md#6-3-1-錯誤碼驗收案例僅當-err-適用)（`ERR-001`～`ERR-003`）。

---

## 10. 與其他公版文件

| 文件 | 關聯 |
|------|------|
| `01-Config.md` | Log 路徑、等級、sink；Only-1 |
| `10-ErrorCode-清單.md` | `ErrorCode` SSOT；本檔不重複錯誤表 |
| `12-資訊安全.md` | 安全事件、遮罩、Audit（§18） |
| `04-建置及佈署.md` | 建置／佈署／啟停 Log 輸出 |
| `09-驗收.md` | LOG／SEC-LOG 驗收 |
| `需求規格.md` | REQ-03-08-00；〈公版引用矩陣〉代碼 **02** |