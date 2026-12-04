# 資安知識附件（12-sec-knowledge）

> **公版附件** — 隨 `docs/public-spec/` 複製至子專案。供 SA／SD／規劃／開發在**讀取公版**時取得可盤點的資安知識層。  
> **非**驗收案例 SSOT（案例仍只在 `09-驗收.md`）。**非**技能正文倉庫（Workflow 仍在 `.agents/skills/`）。

## 何時生效（操作模型，已裁決）

| 情境 | 做法 |
|------|------|
| **建立或規劃專案**（SA／SD／規劃） | **必須**指示代理人讀取 `docs/public-spec/`（含本目錄與 `12-資訊安全.md`）——資安規劃知識**此時才生效** |
| **其他資安深挖**（授權滲透、IR、forensics、特定 OWASP 等） | 使用 `/cybersecurity-router`（專案已安裝技能庫時） |
| 未安裝 `.agents/skills` | `12`＋本附件仍有效；router 標 **N/A** |

**不採用**「未讀公版、未呼叫 router 即自動注入全部資安知識」的 ambient 模式。

## 權威順序（衝突時）

1. `12-資訊安全.md`（契約 MUST／SHOULD、S1～S3）
2. `09-驗收.md`（可執行驗收案例）
3. `01-Config.md` Only-1（Secret／環境／禁止 fallback）
4. **本目錄**（規劃檢查與域對照——輔助，不取代契約）
5. `/cybersecurity-router` 與 ACS 專項 skill（執行期工具——**非**契約權威）

## 建議閱讀順序（規劃／SA／SD）

1. [`../12-資訊安全.md`](../12-資訊安全.md) — 契約全文（至少 §3～§8、§12～§14、§19；有 AI／Agent 時加 §20）
2. 本檔
3. [`PLANNING-CHECKLIST.md`](PLANNING-CHECKLIST.md) — 規劃期勾選
4. [`DOMAIN-MAP.md`](DOMAIN-MAP.md) — 域 ↔ `12` 章節 ↔ router 關鍵字
5. [`OFFENSIVE-BOUNDARY.md`](OFFENSIVE-BOUNDARY.md) — 攻擊／雙用內容邊界

## 何時呼叫 `/cybersecurity-router`

當專案已安裝 `.agents/skills/cybersecurity-router`（及 ACS 專項技能），且需要**授權範圍內**的深挖（滲透測試步驟、IR playbook、forensics、特定 OWASP 檢查）時：

- 使用者或代理人呼叫 `/cybersecurity-router` + 明文需求  
- Router **最多**選 1～3 個專項 skill 執行 Workflow／Verification  
- **禁止**在對話中傾印數百個技能名稱（見 router 鐵則）

若子專案**未**安裝技能庫：本附件與 `12` 仍完整有效；router 相關列標 **N/A**，改以人工／外部資安流程補足。

## 本目錄檔案

| 檔案 | 用途 |
|------|------|
| `README.md` | 本入口 |
| `PLANNING-CHECKLIST.md` | SA／SD 規劃檢查表 |
| `DOMAIN-MAP.md` | 域對照與範例 skill-id |
| `OFFENSIVE-BOUNDARY.md` | 合法使用與攻擊域治理 |

## 上游出處（資訊性）

專項技能庫源自社群專案 [Anthropic-Cybersecurity-Skills](https://github.com/mukul975/Anthropic-Cybersecurity-Skills)（Apache-2.0；非 Anthropic PBC 官方）。本附件**不**複製其 Workflow 全文；僅保留規劃用對照與檢查項。
