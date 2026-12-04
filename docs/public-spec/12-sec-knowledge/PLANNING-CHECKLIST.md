# SA／SD 資安規劃檢查表

> 搭配 [`../12-資訊安全.md`](../12-資訊安全.md)。每列填：`適用`／`N/A`／`風險接受(ADR)`／`待補`。  
> 完成後可將摘要寫入 `需求規格.md`〈已套用預設摘要〉／待補列，或專案自建之威脅模型／ADR（路徑由專案自定；**公版交付不依賴** `docs/adr/` 是否存在）。  
> **不得**把本表當作 `09` 驗收案例替代品。  
> **引用邊界：** 本附件僅引用 `docs/public-spec/` 與（執行期）`.agents/skills/`；不依賴 `docs/superpowers/`。

## A. 契約基線（對應 `12`）

| ID | 檢查項 | 對應 `12` | 結果 |
|----|--------|-----------|------|
| PC-01 | 已宣告安全等級 S1／S2／S3（預設 S3） | §6 | |
| PC-02 | 信任邊界表已起草（開發者↔Git↔CI↔發行↔API↔DB↔金鑰） | §4 | |
| PC-03 | STRIDE／濫用案例已對專案裁剪 | §5 | |
| PC-04 | Secret 不進 Git；注入路徑符合 Only-1 | §7、`01` | |
| PC-05 | SDLC Gate（需求→維運）「不通過」條件已理解 | §8 | |
| PC-06 | 依賴鎖版、SCA、SBOM 策略已定 | §9 | |
| PC-07 | 建置／發行簽章與 Hash Manifest（依等級） | §10 | |
| PC-08 | TLS 與憑證驗證（禁明文 Token） | §12 | |
| PC-09 | AuthN／AuthZ／敏感操作／Session | §13 | |
| PC-10 | 資料分類、加密、金鑰生命週期（禁客戶端簽發私鑰） | §14 | |
| PC-11 | DB 最小權限、Audit 不可任意 DELETE | §15、`03` | |
| PC-12 | 設定／快取完整性 Fail-closed | §16、`01` | |
| PC-13 | 安全事件欄位與遮罩（併 `02`） | §18 | |
| PC-14 | 發行前閘門與 `09` SEC 案例 ID 已對照 | §19、`09` | |

## B. 產品建置強化（建議必做）

| ID | 檢查項 | DOMAIN-MAP 域 | Router 關鍵字（有技能庫時） | 結果 |
|----|--------|---------------|---------------------------|------|
| PB-01 | Web／前端：XSS、CSRF、CSP、強制瀏覽 | web-application-security | XSS, OWASP, IDOR | |
| PB-02 | API：BOLA／BFLA、過曝、注入、影子端點 | api-security | BOLA, OWASP API, auth | |
| PB-03 | CI／CD：code signing、IaC／映像掃描、workflow 鎖定 | devsecops | GitHub Actions, Trivy, code signing | |
| PB-04 | 供應鏈：SBOM、依賴混淆、惡意套件 | supply-chain-security | SBOM, dependency confusion | |
| PB-05 | 身分：OAuth／OIDC、權限最小化、PAM | identity-access-management | Entra, OAuth, RBAC | |
| PB-06 | 密碼學：TLS 1.2+、金鑰存放、禁自製密碼學 | cryptography | TLS, HSM, encryption | |
| PB-07 | 容器／K8s（若適用）：RBAC、映像、runtime | container-security | Kubernetes, Falco, image scan | |
| PB-08 | 雲端（若適用）：IAM、儲存公開、CIS | cloud-security | AWS, Azure, GCP, CIS | |
| PB-09 | 漏洞管理：掃描→分級→SLA→例外追蹤 | vulnerability-management | vulnerability, patch | |
| PB-10 | Zero Trust 方向（若 L1 宣告） | zero-trust-architecture | zero trust, ZTNA | |

## C. AI／Agent／MCP（公版強化缺口）

若專案含 LLM、RAG、Agent、MCP、技能路由或提示詞驅動自動化，**必須**完成：

| ID | 檢查項 | 說明 | 結果 |
|----|--------|------|------|
| AI-01 | 威脅模型含 prompt injection／tool abuse | 不可假設「模型會守規矩」 | |
| AI-02 | MCP／工具呼叫：最小權限、允許清單、不可對未授權目標攻擊 | 併 [`OFFENSIVE-BOUNDARY.md`](OFFENSIVE-BOUNDARY.md) | |
| AI-03 | 機密不進提示詞／Log；輸出遮罩 | 併 `02`、`12` §18 | |
| AI-04 | RAG／嵌入資料：投毒與越權讀取控管 | | |
| AI-05 | Agent 變更生產系統須人類核准閘門（高風險動作） | | |
| AI-06 | （有技能庫）以 `/cybersecurity-router` 做 AI security 深挖 | 例：prompt injection、MCP poisoning、guardrails | |

## D. 營運／應變（依專案裁剪）

| ID | 檢查項 | 域 | 結果 |
|----|--------|-----|------|
| OP-01 | IR playbook／升級路徑 | incident-response | |
| OP-02 | 偵測／獵捕假設（高價值資產） | threat-hunting / threat-detection | |
| OP-03 | 釣魚／BEC 防護（有郵件流時） | phishing-defense | |
| OP-04 | 勒索軟體前置偵測與復原 | ransomware-defense | |
| OP-05 | OT／ICS（僅當 L1 宣告） | ot-ics-security | |

## E. 規劃完成定義

- [ ] A 區全部非空  
- [ ] 適用之 B／C／D 已填  
- [ ] 待補項有 owner 與日期  
- [ ] 已開啟 [`DOMAIN-MAP.md`](DOMAIN-MAP.md) 核對未漏域  
- [ ] 若需深挖：已記錄將使用 `/cybersecurity-router` 的場景（或 N/A）
