# 衍生專案採用指南

## 1. 驗證來源並一鍵身分化

在來源 DevBlueprint 目錄先唯讀驗證 release lock，再由 bootstrap 建立一個「尚不存在」的目標目錄。
lock 相符只證明來源位元組未漂移；來源是否已達可釋出標準另依第 4 節驗證，不能由 bootstrap 成功推論。

```powershell
Set-Location <repository-root>
python tools/release.py verify
python tools/bootstrap.py `
  --destination C:\Project\MyProduct `
  --project-id my-product `
  --project-name MyProduct `
  --display-name "My Product"
```

bootstrap 只複製 manifest 鎖定內容，不帶入 `.git`、快取、bytecode、本機報告、ledger、
`state.json` 或舊 zip；同時產生 `.project-profile.json`、專案 L1 契約與
`docs/projects/<project-id>/追溯矩陣.md`。來源 lock 另存為 `release/base-lock.json` 供 provenance
核對，不作衍生專案工作閘門。
bootstrap 不建立目標的 `release/lock.json`；產品身分、需求、L1 與追溯矩陣已改變，
不能以來源 lock、receipt 或評分報告當作目標產品已通過驗收的證據。

為避免蓋掉既有專案，目標路徑只要已存在就拒絕執行。若要導入既有 repository，先盤點
碰撞並依 `template-adoption` 逐項合併，不得用 bootstrap 強制覆寫。

## 2. 建立需求與決策基線

- 將外部需求放入 `docs/incoming/`。
- 填寫 `docs/public-spec/需求規格.md`。
- 從 `docs/templates/l1/` 複製適用的 L1 契約到 `docs/`。
- 建立專案特有驗收項目；未由人類裁決的決策保持 unresolved。
- 初期架構與後續增刪改先用 `implementation-quality` 找既有 owner 與最小完整方案；
  再以 impact/domain/debug/verification Skills 組合，不把整套程序塞進 Always Rule。

## 3. 選擇技術，不複製 Sample 身分

`docs/public-spec` 是跨專案約束與範本，不代表衍生專案已實作任何 DB、API、UI、部署或安全功能。以 ADR 記錄技術選型，移除不適用領域並留下 N/A 理由。

需要在工作完成或暫停時核對專案所擁有的資源，可依 [Agent 資源收尾接入指南](RESOURCE-LIFECYCLE.md) 設定政策及觀察端。

既有產品合法的 Rules／Skills、build／test／deploy 與架構 owner 要透過碰撞、相容性與風險決策保留，
不要為了符合來源的「六 Skills／空 Rules」清單就刪除。該清單只界定本基底發行時已評估的來源；
採用或擴充後由人明確依 standards 重評產品實際 inventory，保持每個關切只有一個權威。
阻斷式 Hooks、治理狀態寫入與自動續跑仍不得被導入，合法擴充不是豁免這些底線。

## 4. 分開驗證來源與目標產品

在來源提交的隔離驗收副本匯入與該提交相符的四份證據，再執行正式稽核。
取證及環境設定請見 [Host 驗收指南](HOST-SMOKE.md)。

```powershell
Set-Location <repository-root>
$env:PYTHONDONTWRITEBYTECODE = "1"
python -B tools/evidence_sidecar.py materialize --sidecar "C:/path/to/release-evidence" --root .
python tools/release.py verify
# 需在此副本診斷回歸失敗時，才單獨執行 pytest。
python -m pytest -q
python tools/audit.py --root .
```

來源 audit 必須實際通過，才能宣稱採用「已驗證的可釋出基底」；未通過或缺證據時如實標記來源保證
unverified，不阻止獨立且已授權的目標盤點與規劃。來源自測與分數都不能取代目標產品行為驗收。

目標產品依原 owner 執行既有 build、test、lint、E2E、部署與產品驗收，並驗證合併後的 agent contract、
雙 Host 每項 Skill 僅載入一次、舊工具所需鏡像與來源一致、碰撞／適用性決策、身分化需求、L1 與追溯關聯。不要要求目標通過來源 pytest
或原來源版本、封閉 inventory 的 audit；採用治理成功與產品持續可用各自需要證據。

若產品保留 release 工具，由產品 owner 定義自己的 manifest／版本、`.project-profile.json` 的
`test_commands`、實際 Agent inventory 與證據生命週期，再建立自己的 lock 和 release 驗收。
`release/base-lock.json` 只保留來源 provenance；複製過來的來源 receipt／review 只能作來源參考，
不能移植成產品 PASS。逐 Rule／Skill 重評依 `.cursor/standards/` 的方法，案例要符合產品實際評估範圍；
只有明確要求的獨立 release 取證才執行 `tools/host_smoke.py record`，不由 Hooks 或一般工作自動觸發。

## 5. Rollback 與升級

- bootstrap 在最終搬移前都於同一父目錄的暫存 staging 建立；失敗不會留下半套目標。
- 尚未開始產品變更時，可刪除整個新目標後重跑；不得刪除 DevBlueprint 來源或既有專案。
- 已開始產品變更後，以 `release/base-lock.json` 對照來源版本，在新分支／worktree 逐檔合併；
  不得重新 bootstrap 覆寫。
- 升級先比較新的 `release/manifest.json`／`lock.json` 與現有 base lock，再走影響分析與完整回歸。
