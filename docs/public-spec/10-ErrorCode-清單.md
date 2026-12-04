---
status: Reference
layer: L3
bundle: public-spec
---

# ErrorCode 清單

> **公版（L3 Reference）** — 全系統可對外／可追蹤之 `ErrorCode` **唯一登錄表（SSOT）**。Log 行為見 [`02-Log.md`](02-Log.md)；API HTTP 對照見專案 `docs/正式契約-04-後端API契約.md`。

文件版本

Version 1.1

文件目的

全系統 `ErrorCode` SSOT；新增或變更錯誤語意時**必須**同變更更新本清單，**不得**遺漏或重複語意。

---

> **符合性用語：** 見 [`00-套件索引.md` § 符合性用語](00-套件索引.md#符合性用語)。

---

## 1. 與 Log、API 的關係

| 項目 | 規範 |
|------|------|
| `ErrorCode` 欄位 | 寫入 Log 時須與本清單某一列 **完全一致**（見 `02-Log.md` §3-9-20） |
| `EventCode` | 事件分類；與 `ErrorCode` **不可混用**（見 `02-Log.md` §3-9-27） |
| API 回應 | 公開錯誤碼應映射本清單；不得僅存在於程式常數而未登錄 |
| 訊息文案 | 使用者可見文字以 i18n／API 契約為準；本清單之「說明」供內部查閱 |

---

## 2. 維護規則（開發期強制）

2-1. **唯一性**：同一 `ErrorCode` 字串**僅能**對應一組穩定語意；禁止重複登錄。

2-2. **完整性**：程式碼、測試、API 文件、Log 範例中出現之每一個 `ErrorCode`，**必須**存在於下表；禁止「僅寫在程式、未登錄」。

2-3. **同步更新**：Pull Request 若新增 `throw`／`Result.Failure`／API 錯誤回應等使用新碼，**必須**含本檔表格變更；Code Review 以本表為準。

2-4. **廢止**：不得刪除已發佈之代碼列；須標 `Status=Deprecated` 並註明取代碼與生效版本。

2-5. **命名建議**：`<領域>-<動作或情境>-<序號>`（例：`ACTIVITY-CREATE-001`）；Log 基礎設施碼可用 `LOG-*` 前綴。

2-6. **驗證（建議）**：專案應以腳本或測試比對「程式內宣告之 ErrorCode 集合」與本檔；CI 失敗即視為未通過維護規則（實作方式由專案 SD 定義）。

---

## 3. 登錄表（SSOT）

> 專案複製公版後，**刪除範例列**並填入實際代碼。欄位說明見 §4。

| ErrorCode | Status | 領域 | LogLevel | HTTP | 說明（內部） | 建議 EventCode | 使用者訊息鍵（i18n） | 備註 |
|-----------|--------|------|----------|------|--------------|----------------|----------------------|------|
| `LOG-CONFIG-001` | Active | LOG | Error | — | Log 設定缺失；缺欄位見 Log | `LOG-CONFIG-001` | — | 停止啟動或部署；**禁止** fallback |
| `ACTIVITY-CREATE-001` | Active | API | Error | 400 | 建立活動驗證失敗（範例） | `API-ERROR-001` | `errors.activity.create.validation` | 範例列；實作時替換 |
| `TIME_TIMEZONE_REQUIRED` | Active | CFG | Error | 400 | 時間輸入缺時區且無「＝台北」書面契約 | `TIME-TZ-REQUIRED` | `errors.time.timezoneRequired` | 禁止假設本機／瀏覽器時區 |
| `TIME_TIMESTAMP_INVALID` | Active | CFG | Error | 400 | 時間字串無法解析 | `TIME-TZ-INVALID` | `errors.time.timestampInvalid` | — |
| `CFG-ENDPOINT-001` | Active | CFG | Error | — | Required Web/Api URL or Port key missing | `CFG-ENDPOINT-001` | — | Stop build/deploy/start; no fallback |
| `CFG-ENDPOINT-002` | Active | CFG | Error | — | EnvironmentName mismatches appsettings filename env | `CFG-ENDPOINT-002` | — | Stop; no fallback |
| `CFG-ENDPOINT-003` | Active | CFG | Error | — | URL host-port disagrees with declared Port | `CFG-ENDPOINT-003` | — | Stop; no fallback |
| `CFG-ENDPOINT-004` | Active | CFG | Error | — | Config file missing or invalid JSON | `CFG-ENDPOINT-004` | — | Stop; no fallback |
| `CFG-SCHEMA-001` | Active | CFG | Error | — | Schema file missing or invalid | `CFG-SCHEMA-001` | — | Stop; no fallback |
| `CFG-SCHEMA-002` | Active | CFG | Error | — | Config missing path or type vs schema | `CFG-SCHEMA-002` | — | Stop; no fallback |
| `CFG-PARITY-001` | Active | CFG | Error | — | TEST/PROD key sets differ | `CFG-PARITY-001` | — | Stop CI/pack; no fallback |
| `CFG-HARDCODE-001` | Active | CFG | Error | — | Config value/pattern hardcoded without dual gate | `CFG-HARDCODE-001` | — | Scan fail |

---

## 4. 欄位定義

| 欄位 | 必填 | 說明 |
|------|------|------|
| `ErrorCode` | 是 | 唯一鍵；與 Log、API 一致 |
| `Status` | 是 | `Active`／`Deprecated` |
| `領域` | 是 | 如 LOG、API、DB、AUTH、CFG、REL、i18n |
| `LogLevel` | 是 | 建議寫入 Log 之等級 |
| `HTTP` | 否 | 若為 API 錯誤，對應狀態碼；非 API 填 `—` |
| `說明（內部）` | 是 | 維運／開發查閱用簡述 |
| `建議 EventCode` | 否 | 常配對之 `EventCode`（見 `02-Log.md`） |
| `使用者訊息鍵（i18n）` | 否 | 前端顯示用資源鍵；無則 `—` |
| `備註` | 否 | 是否可重試、是否寫 Audit 等 |

---

## 5. 與其他公版文件

| 文件 | 關聯 |
|------|------|
| `02-Log.md` | `ErrorCode` 欄位、非阻塞寫入、動作識別 |
| `01-Config.md` | `LOG-CONFIG-*` 與 Config 驗證失敗 |
| `09-驗收.md` | 錯誤碼一致性、Log 與 API 對照驗收 |
| `06-切換語系.md` | 如 `LOCALE_MESSAGE_UNAVAILABLE` 須登錄於本表 |
| `12-資訊安全.md` | API 安全失敗須有穩定 ErrorCode（§13） |
| `11-專案架構.md` | API 契約與 Contracts 分層 |
| `需求規格.md` | 〈公版引用矩陣〉代碼 **10** |

---

## 6. 驗收要點（ERR）

可執行驗收案例（`ERR-001`～`ERR-003`）**唯一**維護於 [`09-驗收.md` §6-3-1](09-驗收.md#6-3-1-錯誤碼驗收案例僅當-err-適用)。本檔為 `ErrorCode` 登錄表 SSOT；**不得**於本檔複製案例整表。
