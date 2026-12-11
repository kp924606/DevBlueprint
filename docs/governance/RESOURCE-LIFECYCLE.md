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

將 `next_action` 當作提示。停止服務、刪除工作樹或釋放名額之前，仍由專案的操作程式核對當次擁有者、執行個體和授權。對 Docker 等資源，先核對端點及資源標籤。需要清理的項目處理完後，重新觀察並呼叫 `closeout_report`。

例如，採用此函式的 MVD 工作樹流程仍由原有的 supervisor、Docker 和堆疊協調器觀察及回收資源。其他專案可從自己擁有的程序控制代碼或資源登記表組裝觀察項目。更換資源種類、工作階段及保留規則時，更新專案設定和對應觀察端。
