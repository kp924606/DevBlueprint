# 攻擊／雙用內容邊界

> 適用於本附件、`/cybersecurity-router`、以及 `.agents/skills/` 內 ACS 系專項技能。

## 原則

1. **僅授權使用。** 攻擊性、紅隊、利用、C2、釣魚模擬等步驟，只可對**自有**或**書面授權**之系統執行。  
2. **規劃 ≠ 執行。** SA／SD 可用域名稱做**盤點**（「我們有沒有 API 越權風險？」）；**不得**在未授權時展開利用 Workflow。  
3. **契約優先。** 產品建置契約以 [`../12-資訊安全.md`](../12-資訊安全.md) 為準；技能不得降低 `12`／`09` 要求。  
4. **子專案繼承。** 複製 `docs/public-spec/` 會帶上本檔；**不會**自動授權攻擊測試。

## 規劃期允許

- 將 `red-teaming`、`penetration-testing`、`offensive-security` 等域標為：適用／N/A／外部供應商。  
- 記錄「發行前是否需要授權滲透（S3 必須）」——對應 `12` §19。  
- 要求對防禦控制（AuthZ、WAF、監控）做設計，而非複製 exploit。

## 規劃期禁止

- 在公版或 L1 貼上可用於未授權攻擊的逐步 exploit／payload 清單。  
- 把「已安裝 817 skills」寫成「已通過資安驗收」。  
- 指示代理人對第三方系統執行攻擊性技能。

## 執行期（有 `/cybersecurity-router` 時）

1. 先陳述目標、授權範圍；範圍不明 → **停止**。  
2. Router 選 1～3 個 skill；遵守該 skill 的 Verification。  
3. 產出須分離 `verified`／`unverified`；不得偽造通過。

## 標示為高敏感（盤點用）的域（示例）

| 域（subdomain） | 規劃用途 | 執行預設 |
|-----------------|----------|----------|
| red-teaming / red-team | 是否需要紅隊／AD 評估 | 需書面授權 |
| penetration-testing | S2／S3 滲透範圍 | 需書面授權 |
| offensive-security | 攻擊面管理 | 需書面授權 |
| malware-analysis | 樣本分析能力（防禦） | 僅限提供之樣本 |
| social-engineering-defense | 防禦設計 | 社工測試需授權 |

防禦向域（web／api／devsecops／supply-chain／cryptography／ai-security 等）為產品建置**預設適用**盤點對象；仍須遵守授權與資料保護。
