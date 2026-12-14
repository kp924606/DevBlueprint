# 接入 Agent 資源收尾判定

當專案需要在完成或暫停工作時判定資源是否已收尾，可呼叫 `closeout_report`。套件提供 Python 判定函式和 JSON Schema。專案選擇從哪個工作階段呼叫它，並負責觀察、保留及釋放自己的資源。函式隨呼叫執行，套件安裝後無需常駐程序。

## 設定工作階段

在採用後的專案中保存政策設定。下例允許暫停時保留 `worker`，完成時要求所有資源已釋放。`finish`、`checkpoint` 和 `worker` 由呼叫端命名。

```json
{
  "schema_version": 1,
  "phases": {
    "finish": {"allow_retained": false},
    "checkpoint": {"allow_retained": true, "retained_kinds": ["worker"]}
  }
}
```

以 [政策 Schema](../../config/agent-resource-lifecycle.schema.json) 驗證設定。`allow_retained` 適用於該工作階段。省略 `retained_kinds` 時，允許保留任何資源種類。設定空陣列時，該階段的所有資源仍需釋放。

## 用實際觀察判定是否可收尾

1. 啟動資源時，在可移除工作樹之外保存擁有者、執行個體、資源識別及控制端點。資源仍活躍時，保留它所需的工作樹及控制資訊。
2. 使用專案現有的觀察程式核對資源身分。只有確知該資源已釋放時，傳入 `released`。身分或狀態無法證實時，傳入 `unknown`。
3. 將每個觀察項目轉成 `ResourceObservation`。對於有期限的保留，傳入 `retained`、接手者 `successor`、附時區的 `retain_until` 和 `retain_reason`。
4. 把政策、工作階段、觀察清單、含 UTC 位移的現在時間傳入 `closeout_report`。用報告的 `ready` 決定能否結案。當 `ready` 為 `false`，向操作員顯示 `resources` 內的 `reason` 和 `next_action`。

```python
from datetime import datetime, timezone

from tools.agent_resource_lifecycle import ResourceObservation, closeout_report


def finish_report(policy, verified_resource_id, observed_state):
    return closeout_report(
        policy,
        "finish",
        [ResourceObservation("worker", verified_resource_id, observed_state)],
        datetime.now(timezone.utc),
    )
```

`closeout_report` 回傳 `phase`、`ready` 和逐資源的 `resources`。每筆資源保留 `kind` 和 `resource_id`；請使用這兩欄回查專案的觀察證據。重複資源識別、不合法設定和未設定階段會引發 `ValueError`。觀察端證實無資源時，可傳入空清單。

## 釋放後重查

當專案需要讓工作與回收走同一入口，可選用 [共用收尾模組](../../tools/resource_closeout.py)。`closeout_report` 與既有政策繼續提供結案判定。新模組接受呼叫端提供的資源範圍、已核准的資源與操作介面。

1. 建立資源前，先登記擁有者、當次執行與端點。將登記放在不會隨資源一同移除的位置。建立流程取得確切識別後立刻補入登記，即使後續初始化可能失敗。測試資源若有獨立的生命週期，為它登記自己的執行，讓共用服務照常運作。
2. 觀察介面以 `ResourceScope(owner, run, endpoint)` 查詢實況。只有已核對同一端點與範圍，而且盤點涵蓋整個範圍時，才標示 `Inventory.complete=True`。查詢失敗或範圍不明時，回傳不完整的盤點或回報錯誤。
3. 將外部授權涵蓋的 `ResourceRef(kind, identity)` 依安全釋放順序傳入。識別應對應確切執行個體，使用可區分資源重建的識別。每次實際操作時，釋放介面再核對身分、權限與相依資源。操作介面無法同時確保身分與寫入安全時，保留資源並回報有待處理。
4. 用 `run_with_closeout` 把工作和收尾組合在一起。工作正常回傳、回傳非零狀態或拋出例外時都會執行收尾。兩邊都拋出例外時，收尾錯誤保留原工作錯誤為原因。程序遭作業系統強制終止後，由下一次執行依原登記和實況續作。
5. `reconcile_resources` 在每次變更後重新觀察，確認該資源確實消失且其他項目符合預期，最後回傳已核對的空盤點。重跑時會略過已確認不存在的資源。遇到未核准項目、身分不符、盤點不完整或資源發生意外變動，停止本次作業並保留仍待處理的項目。以現有 `closeout_report` 判定工作階段的資源是否全數釋放，或是否符合保留政策。

```python
from tools.resource_closeout import reconcile_resources, run_with_closeout


def run_and_close(plan, adapter, work):
    def closeout():
        return reconcile_resources(
            plan.scope,
            plan.approved,
            observe=adapter.observe,
            release=adapter.release,
        )

    return run_with_closeout(work, closeout)
```

採用端從設定或登記取得 `plan.scope` 和 `plan.approved`，並選用該資源的觀察與釋放介面。換成程序、暫存檔或其他資源時，調整計畫與介面即可沿用上述收尾流程。將工作回傳值和實際盤點分開記錄，讓操作員同時看見工作結果和資源狀態。
