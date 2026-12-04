# 資安域對照（DOMAIN-MAP）

> 將 ACS 系技能庫的**域**對照到公版 `12` 章節與 `/cybersecurity-router` 關鍵字。  
> **範例 skill-id** 僅供定位（每列最多數個）；完整庫約 817 項，位於 `.agents/skills/<id>/SKILL.md`。  
> 盤點時勾「適用／N/A」；深挖時把「Router 關鍵字」交給 `/cybersecurity-router`，**不要**一次列出上百個 id。

圖例：**建置**＝產品開發／發行常態必盤點；**營運**＝依 L1 裁剪；**敏感**＝見 [`OFFENSIVE-BOUNDARY.md`](OFFENSIVE-BOUNDARY.md)。

## 1. 產品建置優先

| 域（subdomain） | 對應 `12` | 類 | Router 關鍵字 | 範例 skill-id |
|-----------------|-----------|----|---------------|---------------|
| web-application-security | §13、§19、併 `05` | 建置 | XSS, OWASP, IDOR, CSRF | `exploiting-idor-vulnerabilities`, `bypassing-authentication-with-forced-browsing` |
| api-security | §13、§19 | 建置 | BOLA, OWASP API, API auth | `testing-api-for-broken-object-level-authorization`, `detecting-broken-object-property-level-authorization` |
| devsecops | §8～§10、併 `04` | 建置 | CI, code signing, SAST, Trivy | `securing-github-actions-workflows`, `implementing-code-signing-for-artifacts` |
| supply-chain-security | §9～§10 | 建置 | SBOM, dependency confusion | `analyzing-sbom-for-supply-chain-vulnerabilities`, `detecting-dependency-confusion` |
| cryptography | §12、§14 | 建置 | TLS, HSM, encryption | `configuring-tls-1-3-for-secure-communications`, `configuring-hsm-for-key-storage` |
| identity-access-management | §13 | 建置 | OAuth, Entra, RBAC, PAM | `attacking-oauth-with-device-code-phishing`, `building-identity-governance-lifecycle-process` |
| identity-and-access-management | §13 | 建置 | hardware key, PAW | `implementing-hardware-security-key-authentication` |
| container-security | §9～§10、§11 | 建置* | Kubernetes, Falco, image | `auditing-kubernetes-rbac-privilege-escalation`, `scanning-containers-with-trivy-in-cicd` |
| cloud-security | §4、§9、§13 | 建置* | AWS, Azure, GCP, CIS | `auditing-aws-s3-bucket-permissions`, `auditing-cloud-with-cis-benchmarks` |
| vulnerability-management | §8、§19 | 建置 | vulnerability, patch, SLA | `building-vulnerability-aging-and-sla-tracking` |
| application-security | §8、§19 | 建置 | RASP, fuzzing, DevSecOps scan | `implementing-devsecops-security-scanning` |
| zero-trust-architecture | §4、§13 | 建置* | zero trust, ZTNA, IAP | `configuring-microsegmentation-for-zero-trust` |
| zero-trust | §4、§13 | 建置* | BeyondCorp | `implementing-zero-trust-with-beyondcorp` |
| ai-security | §20、本檢查表 C | 建置† | prompt injection, MCP, guardrails | `detecting-ai-model-prompt-injection-attacks`, `auditing-mcp-servers-for-tool-poisoning`, `defending-llms-with-guardrails` |
| data-protection | §14、§18 | 建置 | DLP | `implementing-data-loss-prevention-with-microsoft-purview` |

\* 僅當架構含容器／雲／ZT 時必盤點。  
† 含 LLM／Agent／MCP／RAG 時**必須**盤點。

## 2. 合規與治理

| 域 | 對應 `12` | 類 | Router 關鍵字 | 範例 skill-id |
|----|-----------|----|---------------|---------------|
| compliance-governance | §6、§19、L1 | 營運 | NIST, CMMC, ISO 27001, GDPR | `conducting-cyber-risk-assessment-with-nist-800-30`, `achieving-cmmc-level-2-compliance` |
| governance-risk-compliance | §6、L1 | 營運 | SOC2 | `performing-soc2-type2-audit-preparation` |
| privacy-compliance | §14、`08` | 營運 | GDPR DSAR, PIA | `implementing-gdpr-data-subject-access-request` |

## 3. 偵測、應變與威脅情報

| 域 | 對應 `12` | 類 | Router 關鍵字 | 範例 skill-id |
|----|-----------|----|---------------|---------------|
| incident-response | §18 | 營運 | IR, containment, timeline | `building-incident-response-playbook` |
| soc-operations | §18 | 營運 | SIEM, Sigma, SOC | `building-detection-rules-with-sigma` |
| security-operations | §18、`02` | 營運 | log triage, CT | `analyzing-web-server-logs-for-intrusion` |
| threat-hunting | §18 | 營運 | hunt, LOTL, credential dumping | `building-threat-hunt-hypothesis-framework` |
| threat-detection | §18 | 營運 | detection, PtT, golden ticket | `detecting-living-off-the-land-attacks` |
| threat-intelligence | §5、§18 | 營運 | IOC, ATT&CK, kill chain | `analyzing-indicators-of-compromise` |
| phishing-defense | §13、§18 | 營運 | BEC, phishing | `detecting-business-email-compromise` |
| social-engineering-defense | §5 | 營運 | vishing, deepfake | `detecting-deepfake-audio-in-vishing-attacks` |
| ransomware-defense | §18、§17 | 營運 | ransomware | `detecting-ransomware-precursors-in-network` |
| endpoint-security | §11、§18 | 營運 | EDR, HIDS | `deploying-osquery-for-endpoint-monitoring` |
| network-security | §4、§12 | 營運 | firewall, VLAN, PCAP | `configuring-network-segmentation-with-vlans` |
| deception-technology | §18 | 營運 | honeytoken, canary | `deploying-honeytokens-and-canarytokens` |

## 4. 取證與惡意程式（防禦分析）

| 域 | 對應 `12` | 類 | Router 關鍵字 | 範例 skill-id |
|----|-----------|----|---------------|---------------|
| digital-forensics | §18 | 營運 | memory, disk, Volatility | `performing-memory-forensics-with-volatility3`, `acquiring-disk-image-with-dd-and-dcfldd` |
| malware-analysis | §18 | 營運／敏感 | malware, Ghidra, C2 | `analyzing-golang-malware-with-ghidra` |

## 5. 行動、無線、韌體、OT、鏈上

| 域 | 對應 `12` | 類 | Router 關鍵字 | 範例 skill-id |
|----|-----------|----|---------------|---------------|
| mobile-security | §11、§13 | 建置* | mobile, deeplink, Objection | `analyzing-ios-app-security-with-objection` |
| wireless-security | §4 | 營運* | Bluetooth, wireless | `performing-bluetooth-security-assessment` |
| hardware-firmware-security | §11 | 營運* | UEFI, TPM, CHIPSEC | `auditing-uefi-firmware-with-chipsec` |
| firmware-security / firmware-analysis | §11 | 營運* | bootkit, binwalk | `analyzing-uefi-bootkit-persistence` |
| ot-ics-security / ot-security | §4、L1 | 營運* | Modbus, SCADA, ICS | `detecting-modbus-command-injection-attacks` |
| blockchain-security | L1 | 營運* | smart contract, Foundry | `auditing-foundry-smart-contract-security` |

## 6. 攻擊性／雙用（盤點用）

| 域 | 對應 `12` | 類 | Router 關鍵字 | 範例 skill-id |
|----|-----------|----|---------------|---------------|
| penetration-testing | §19 | 敏感 | pentest, authorized | `conducting-api-security-testing`, `conducting-network-penetration-test` |
| red-teaming / red-team | §19 | 敏感 | red team, C2, ADCS | `abusing-shadow-credentials-for-privesc` |
| offensive-security | §5、§19 | 敏感 | attack surface | `implementing-attack-surface-management` |
| purple-team | §19 | 敏感 | purple team, atomic | `performing-purple-team-atomic-testing` |
| identity-security | §13 | 敏感／建置 | AD ACL | `analyzing-active-directory-acl-abuse` |

## 7. 與 `12` 章節的快速索引

| `12` 章節 | 優先開啟之域 |
|-----------|----------------|
| §4 信任邊界 | network-security, zero-trust-architecture, cloud-security |
| §7～§8 Secret／SDLC | devsecops, supply-chain-security |
| §9～§10 供應鏈／發行 | supply-chain-security, devsecops, container-security |
| §12～§14 TLS／Auth／資料 | cryptography, identity-access-management, api-security, web-application-security |
| §18 事件 | incident-response, soc-operations, threat-hunting |
| §19 測試 | web-application-security, api-security, penetration-testing（授權） |
| §20 AI／Agent | ai-security |

## 8. 庫存量（盤點事實）

| 項目 | 值（本 Sample 倉） |
|------|-------------------|
| ACS 系 Apache-2.0 skill 約數 | 817 |
| 單一入口 | `.agents/skills/cybersecurity-router/SKILL.md`（`/cybersecurity-router`） |
| 公版契約 | `../12-資訊安全.md` |
| 本對照 | 域級；非 817 全文 |

子專案若未同步技能庫：仍使用本表做**域盤點**；Router 欄標 N/A。
