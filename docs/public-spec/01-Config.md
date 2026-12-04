---
status: Reference
layer: L3
bundle: public-spec
---

# Config

> **公版（L3 Reference）** — 不含專案名稱與業務功能名。專案實例見 `docs/projects/<id>/`；技術契約見 `docs/正式契約-*.md`。

文件版本

Version 1.1

文件目的

**核心原則：** 連線、URL、Secret、路徑等**不得**寫死於程式碼；僅 **TEST／PROD** 兩環境，建置／佈署／啟動時**必須**明確選環境且只套用對應 Config；禁止 fallback、靜默預設與未宣告之替代路徑（Only-1 見 [`00-套件索引.md` § 單一來源](00-套件索引.md#單一來源only-1禁止後援)）。

1) 系統名稱

Config 設定管理／ConfigurationManagement

2. 系統功能

核心功能為管理專案內所有可變動參數，使專案可依照不同環境套用不同設定，避免參數寫死於程式碼內，並確保建置、佈署、啟動、運作、驗證與維運過程皆可依照 TEST 或 PROD 正確執行。

2-1.提供一份初版 Config 規格文件，放置於 `docs/public-spec/01-Config.md`。

2-2.提供 TEST 測試區 Config 設定。

2-3.提供 PROD 正式區 Config 設定。

2-4.建置及佈署時，必須要求使用者或部署流程明確選擇環境：
2-4-1. TEST
2-4-2. PROD

2-5.選擇 TEST 時，只能套用 TEST Config。

2-6.選擇 PROD 時，只能套用 PROD Config。

2-7.若未選擇環境，系統必須停止建置、停止佈署或停止啟動，並顯示錯誤訊息。

2-8.若選擇的環境不存在對應 Config，系統必須停止建置、停止佈署或停止啟動，並顯示錯誤訊息。

2-9.若 Config 內容缺少必要參數，系統必須停止建置、停止佈署、停止啟動或停止該功能流程，並顯示缺少的參數名稱。

2-10.若 Config 格式錯誤，例如 JSON、YAML、ENV 格式錯誤，系統必須停止流程，不得忽略錯誤繼續執行。

2-11.Config 必須可管理以下類型參數：
2-11-1. 系統環境名稱。
2-11-2. 系統版本。
2-11-3. Web URL。
2-11-4. API URL。
2-11-5. IP。
2-11-6. Port。
2-11-6A. Web 與 API 之公開 URL 與 listen／publish Port 必須同時存在於對應環境 Config（鍵名：`Web.Url`、`Web.Port`、`Api.BaseUrl`、`Api.Port`）。URL 內 host port 必須與對應 Port 欄位一致；不一致時停止並回報 `CFG-ENDPOINT-003`。
2-11-6B. 建置／佈署／啟停／health／Docker compose 宿主埠對映不得以腳本或 compose 內字面數字為權威來源；必須自當次環境 Config 讀取或經 `Export-RelComposeEnv`（或專案等效）產生。禁止「自動尋找空埠」作為正式行為。
2-11-7. 資料庫連線。
2-11-8. 資料庫帳號。
2-11-9. 資料庫密碼來源。
2-11-10. Log 路徑。
2-11-11. 檔案上傳路徑。
2-11-12. 檔案下載路徑。
2-11-13. 暫存檔路徑。
2-11-14. JWT 設定。
2-11-15. 加密金鑰來源。
2-11-16. 第三方 API 設定。
2-11-17. SMTP 設定。
2-11-18. Redis 設定。
2-11-19. Message Queue 設定。
2-11-20. 授權伺服器設定。
2-11-21. 授權驗證頻率。
2-11-22. 功能開關。
2-11-23. 逾時設定。
2-11-24. 重試設定。
2-11-25. 安全限制。
2-11-26. CORS 設定。
2-11-27. 檔案大小限制。
2-11-28. 是否啟用 Debug。
2-11-29. 是否啟用 Swagger。
2-11-30. 是否啟用排程或背景服務。

2-12.Config 不得作為繞過安全、繞過授權、繞過登入、繞過驗證、繞過資料庫規格或繞過商業邏輯的工具。

2-13.Config 不得允許以任何方式自動切換到未被使用者明確選擇的環境。

2-14.Config 必須提供驗證機制，確保所有必要設定在建置、佈署、啟動前完成檢查。

2-15.Config 必須提供錯誤訊息機制，任何錯誤皆需明確指出：
2-15-1. 錯誤代碼。
2-15-2. 錯誤環境。
2-15-3. 錯誤設定檔。
2-15-4. 錯誤欄位。
2-15-5. 錯誤原因。
2-15-6. 是否已停止流程。
2-15-7. 是否未執行 fallback。

3. 系統設計

3-1.Config 設計必須支援 windows、linux、unix、docker 等主流執行平台。

3-2.Config 設定應盡可能使用該平台原生支援方式，例如：
3-2-1. Windows 可支援 JSON、ENV、PowerShell 參數。
3-2-2. Linux 可支援 JSON、ENV、YAML、Shell 參數。
3-2-3. Docker 可支援 env_file、volume mount、compose profiles。
3-2-4. Kubernetes 可支援 ConfigMap、Secret。

3-3.Config 不應要求使用者安裝過多額外套件；若需額外套件，必須於部署文件明確列出。

3-4.Config 應以可讀、可驗證、可追蹤的格式保存，例如：
3-4-1. JSON。
3-4-2. YAML。
3-4-3. ENV。
3-4-4. TOML。
3-4-5. XML。

3-5.初版建議採用 JSON 作為主要 Config 格式，原因如下：
3-5-1. 結構明確。
3-5-2. 可分層。
3-5-3. 前後端與部署工具容易讀取。
3-5-4. 適合自動驗證。
3-5-5. 適合產生 schema 驗證規則。

3-6.Config 檔案建議命名如下：
3-6-1. `config/appsettings.TEST.json`
3-6-2. `config/appsettings.PROD.json`
3-6-3. `config/config.schema.json`（鍵／型別 SSOT；TEST 與 PROD 必須填滿且鍵集合相同）
3-6-4. 明確允許之硬編碼必須同時具備 `config/hardcode-allowlist.json` 與源碼 `CONFIG-HARDCODE-OK`（雙閘）；缺一不可。
3-6-5. 權威硬編碼掃描範圍為全倉；`docs/**` 之說明用範例除外。執行細節見 `docs/superpowers/specs/2026-07-21-config-schema-parity-no-hardcode-design.md`。

3-7.禁止使用模糊命名作為正式部署設定來源，例如：
3-7-1. `config.json`
3-7-2. `config-final.json`
3-7-3. `config-new.json`
3-7-4. `config-backup.json`
3-7-5. `config-copy.json`
3-7-6. `local.json`
3-7-7. `temp.json`
3-7-8. `old.json`

3-8.Config 必須明確包含 EnvironmentName 欄位。

3-9.EnvironmentName 允許值僅限：
3-9-1. TEST
3-9-2. PROD

3-10.若 EnvironmentName 不是 TEST 或 PROD，系統必須停止啟動。

3-11.若檔案名稱為 `appsettings.TEST.json`，但內容 EnvironmentName 為 PROD，系統必須停止啟動。

3-12.若檔案名稱為 `appsettings.PROD.json`，但內容 EnvironmentName 為 TEST，系統必須停止啟動。

3-13.Config 必須避免包含 PROD 明文密碼，除非使用者有另行同意及指定。

3-14.PROD Secret、Password、Token、PrivateKey、ApiKey 不得提交至 Git，除非使用者有另行同意及指定。

3-15.Config 可保存 Secret 的來源名稱，但不可直接保存正式明文 Secret，除非使用者有另行同意及指定

3-16.Secret 來源可包含：
3-16-1. Secret Manager。
3-16-2. 加密設定檔。
3-16-3. 作業系統安全環境變數。
3-16-4. CI/CD Secret。
3-16-5. Kubernetes Secret。
3-16-6. Docker Secret。
3-16-7. 手動注入，但需留存操作紀錄。

3-17.非容器（未以 Docker 等容器化佈署）執行時：一般開關、參數、路徑、連線等**必須**以 Config 檔案為唯一來源；不得將環境變數作為未在 Config 宣告之設定來源或後援路徑。

3-17-1.容器化佈署（Docker）後之執行期：僅對於程式在邏輯上需紀錄或長期存放、且不適合寫成檔案或由 Config 記憶之值，得透過 Config **已宣告**之環境變數名稱、金鑰引用（SecretRef）或其他注入參數，於運行後由部署平台注入實際值。

3-17-2.除非使用者或部署文件**明確**表示可使用其他儲存或提供方式，否則不得擅自將該類值儲存於 Config 以外之位置（例如程式硬編碼、另一 Secret 檔、未宣告之環境變數、執行期動態寫入之替代路徑）；**亦無**「A 來源失敗則改用 B」之後援路徑或設置（與 [`00-套件索引.md`](00-套件索引.md#單一來源only-1禁止後援) 一致）。

3-17-3.若使用環境變數或其他注入方式，Config 仍須明確記錄對應 Key／SecretRef 名稱；不得由 AI、程式碼或部署腳本擅自新增未宣告之依賴。

3-18.資料庫密碼不得以 `DatabasePassword` 明文欄位寫入 Git；須使用 `DatabasePasswordSecretRef` 指向 Secret 來源，並以環境變數或 Secret 檔注入執行期連線字串。

3-18-1.若使用環境變數，Config 仍需明確記錄對應 Key 名稱，例如：
3-18-1-1. DatabasePasswordSecretRef = PROJECT_PROD_DB_PASSWORD
3-18-1-2. JwtSecretKey = PROJECT_PROD_JWT_SECRET
3-18-1-3. ApiKeyName = PROJECT_PROD_EXTERNAL_API_KEY
3-18-1-4. （相容舊稿）DatabasePasswordKey 僅作歷史別名；新專案應採 SecretRef

3-18-2.AllowAutoMigration：PROD 預設 `false`；TEST 依專案政策；未宣告則啟動驗證須失敗（與初版資料庫 §6-4、建置規格一致）。

3-19.任何開關、參數、KEY 皆須可以透過 Config 設置，除非使用者明確允許寫死。

3-20.Config 應可由專案提供管理畫面查看或調整部分非機敏設定；但機敏設定不得直接於專案顯示明文。

4. 系統操作

4-1.使用者或部署人員在建置、佈署、啟動時，必須選擇 TEST 或 PROD。

4-2.使用者不可透過未定義方式切換環境。

4-3.部署腳本必須顯示環境選擇畫面，例如：

請選擇部署環境：

1. TEST 測試環境
2. PROD 正式環境
   請輸入選項：

4-4.若選擇 1，系統必須套用：
4-4-1. EnvironmentName = TEST
4-4-2. ConfigFile = config/appsettings.TEST.json

4-5.若選擇 2，系統必須套用：
4-5-1. EnvironmentName = PROD
4-5-2. ConfigFile = config/appsettings.PROD.json

4-6.若輸入非 1 或 2，系統必須停止佈署並顯示錯誤。

4-7.部署腳本不可提供 auto、default、latest、local、dev、unknown 等模糊選項。

4-8.部署人員選擇 PROD 時，系統必須二次確認，例如：

您即將部署至 PROD 正式環境，請輸入 `CONFIRM_PROD_DEPLOY` 繼續：

4-9.若未正確輸入確認文字，PROD 部署必須停止。

4-10.PROD 部署前必須檢查：
4-10-1. 是否已備份資料庫。
4-10-2. 是否已確認 Migration。
4-10-3. 是否已確認 Config。
4-10-4. 是否已確認 Secret。
4-10-5. 是否已確認 API URL。
4-10-6. 是否已確認資料庫連線目標。
4-10-7. 是否已確認 Debug 關閉。
4-10-8. 是否已確認不允許 Drop Database。
4-10-9. 是否已確認不允許 fallback。
4-10-10. 是否已確認 Log 不輸出機敏資料。

4-11.前端使用者只可操作被允許的 Config 功能。

4-12.後端負責讀取、驗證與套用 Config。

4-13.若 Config 錯誤，前端可呈現錯誤畫面，但功能與操作必須凍結。

4-14.若 Config 錯誤，後端必須拒絕提供相關服務，且不可讓使用者繞道呼叫 API 或 Service。

4-15.若 Config 錯誤導致系統無法啟動，必須於 CLI 與 Log 顯示明確錯誤資訊。

5. 系統平台

5-1.Config 規格需支援以下平台：
5-1-1. Windows。
5-1-2. Linux。
5-1-3. Unix。
5-1-4. Docker。
5-1-5. Docker Compose。
5-1-6. Kubernetes，若專案有使用。
5-1-7. CI/CD Pipeline，若專案有使用。

5-2.不同平台的 Config 行為必須一致，不得因平台不同而改變商業邏輯或安全限制。

6. 資訊安全

6-1.Config 必須具備加密與防竄改能力。

6-2.PROD Secret 不得明文寫入一般 Config。

6-3.PROD Secret 不得提交至 Git，除非使用者有另行同意及指定。

6-4.PROD Secret 不得打包進前端檔案，除非使用者有另行同意及指定。

6-5.PROD Secret 不得打包進公開 Docker Image。

6-6.PROD Secret 不得出現在 Log。

6-7.PROD Secret 不得出現在錯誤訊息，除非使用者有另行同意及指定。

6-8.PROD Secret 不得出現在 API Response。

6-9.Config 若包含機敏內容，必須使用加密保存。

6-10.Config 若需要防竄改，應支援以下至少一種機制：
6-10-1. 檔案雜湊檢查。
6-10-2. 數位簽章。
6-10-3. HMAC。
6-10-4. 版本校驗。
6-10-5. 部署時產生校驗紀錄。
6-10-6. 啟動時驗證 Config 是否被修改。

---

## 6A. 時區與時間呈現（SSOT）

6A-1. **呈現時區（Only-1）：** 所有前端與後端**資訊呈現**（UI、API 業務時間欄位、運維／診斷給人閱讀之輸出、Log／Audit 之可讀摘要）必須使用 `Asia/Taipei`（UTC+8，全年固定，無夏令時間）。

6A-2. **呈現格式（Only-1）：** 呈現字串必須為 `yyyy-MM-dd HH:mm:ss`。契約宣告該字串為台北牆鐘時間；**不得**在呈現字串附加 `+08:00`／`Z`（機器欄位除外，見 6A-4）。

6A-3. **儲存分層：** 資料庫 `*At` 等內部機器時間仍以 **UTC** 儲存（見 `03-資料庫.md`）。禁止將呈現格式直接寫入 DB 作為唯一真實時間而無 UTC 等價。

6A-4. **機器欄位例外：** Log 結構化機器欄、`deploy-manifest.json` 建置時間等得使用 UTC ISO-8601，但必須在權威文件或欄位語意上標明為**非呈現格式**。任何人讀摘要／CLI 給人看的時間戳仍須符合 6A-1／6A-2。

6A-5. **Config 鍵：** TEST／PROD Config **必須**宣告 `TimeZone = Asia/Taipei`（或專案等效鍵名，語意相同）。禁止未宣告而於執行期假設主機本機時區。

6A-6. **外部輸入正規化：**
6A-6-1. 輸入須帶明確 offset／IANA 時區，或該欄位有書面契約「此欄＝台北牆鐘」。
6A-6-2. 已是 `Asia/Taipei` 或 `+08:00`：不得再平移牆鐘；僅正規化格式／轉 UTC 儲存。
6A-6-3. 其他時區：先換算為 instant，呈現為台北 `yyyy-MM-dd HH:mm:ss`，儲存 UTC。
6A-6-4. 無時區且無契約之裸字串：拒絕；ErrorCode 見 `10-ErrorCode-清單.md`（`TIME_TIMEZONE_REQUIRED`／`TIME_TIMESTAMP_INVALID`）。

6A-7. **語系無關：** 切換 `zh-TW`／`en-US` **不得**改變呈現時區或 `yyyy-MM-dd HH:mm:ss` 牆鐘格式（見 `06-切換語系.md`）。

6A-8. **權威交叉引用：** Log 對齊 `02-Log.md`；語系對齊 `06`；佈署人讀時間對齊 `04`；驗收見 `09` TIME-9 案例。

## 7. 與其他公版文件

| 文件 | 關聯 |
|------|------|
| `00-套件索引.md` | Only-1、Config 相關預設（見預設值權威表 `Config.*`） |
| `02-Log.md` | Log 路徑、等級、sink 由 Config 宣告 |
| `04-建置及佈署.md` | 建置／佈署環境選擇、腳本與 Config 一致 |
| `12-資訊安全.md` | Secret 生命週期（§7）、設定防竄改（§16）；禁止安全繞過開關 |
| `09-驗收.md` | CFG／SEC-CFG 驗收 |
| `需求規格.md` | REQ-03-02-00；〈公版引用矩陣〉代碼 **01** |
| `06-切換語系.md` | 語系不得改時區／呈現格式（§6A） |
| `03-資料庫.md` | `*At` UTC 儲存；呈現見 §6A |
| `10-ErrorCode-清單.md` | `TIME_*` 缺時區／無法解析 |