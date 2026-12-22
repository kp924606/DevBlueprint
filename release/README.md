# 發行完整性與乾淨套件

## Receiver-controlled staging

For automated handoff use [stage](../tools/release_delivery.py) with the
[receiver contract](../docs/governance/AGENT-HANDOFF.md#deliver-a-reviewed-file).
Configure the host paths as for the [native audit](../docs/governance/HOST-SMOKE.md).
Use a trusted, reviewed Git checkout and an approved published operation
(`change-handoff` in the supplied configuration). The audit runs checkout
code. Hold a private lease on both the checkout and a separate output
directory. Pin the reviewed ZIP digest independently before staging.

The receiver builds in private and runs the official audit. Missing evidence
or ineligibility withholds the file. Supply independent measurements for
the original checks and keep publication credentials outside worker access.
A local file proves only staging. Direct packaging, Git and GitHub commands
remain separate operator actions. Keep remote verification below.

## Check the bytes that Git will publish

1. Finish source edits and synchronize contracts and Skills. Run
   `python -B tools/release.py lock` from a clean, trusted checkout.
   Correct any line endings that disagree with Git attributes before locking.
2. Stage only reviewed paths including the lock. Run
   `python -B tools/release.py verify --git`. This compares the working
   files, the lock and the actual staged blob identities. A normal Git diff
   can hide line ending changes. An archive without Git uses plain `verify`.
3. Review the staged diff. Recheck the committed tree in a fresh checkout.
   Build the ZIP there. Extract and verify it, initialize a project and test
   a customized upgrade before publishing. Stop if a required result changes.
4. Pin the tag to the reviewed commit. Compare the remote branch and tag
   with that commit. Download the asset and checksum, verify the archive,
   then compare every member with the reviewed source. Publish a new version
   for corrections. Keep previous releases available for rollback.

Keep the build directory under the receiver's control. Packaging uses
exclusive hard-link creation by default, even if another writer creates
the destination during the build. Only explicit `--overwrite` requests
replacement. Building an archive alone grants no release authority.

When required evidence is unavailable or the clean suite times out,
`tools/audit.py` checks installation and both destination guards from a
fresh extraction of the same verified ZIP. Inspect `local_bootstrap` for
these diagnostics. Formal runtime checks still require the complete run.

## 發行與驗證

本目錄的 manifest／hash lock 只保護可重用基底的發行內容，不是工作流程閘門，
不會由 Hook 自動執行，也不證明未來代理會話或衍生產品行為正確。

```powershell
# 唯讀驗證目前工件與 lock 一致
python tools/release.py verify

# 明確維護版本時才更新 lock
python tools/release.py lock

# 驗證後產生可重現 zip；輸出路徑必須在 checkout 外且明確指定
python tools/release.py package --output <outside-checkout>/DevBlueprint-<version>.zip
```

套件只包含 `manifest.json` 明列的檔案，排除 `.git`、cache、bytecode、local report、
治理 ledger／state、既有 zip，以及實際 `release/evidence/*.json` 收據。lock 漂移只會由
上述手動命令回報，不會阻斷 Cursor、Codex 或一般 shell 工作。package 與 bootstrap 會在
每個檔案實際讀取時再次核對 lock，完成複製後再驗來源；驗鎖後發生的競態變更會中止且不
發布半成品。四個 canonical evidence 路徑仍由工具寫入，但公開 Git／ZIP 不含收據位元組；
驗收工作複本需從獨立 sidecar materialize。任意非 canonical output 會被拒絕。
程式與文件定稿後執行 `lock`，再凍結提交進入驗收。之後若修改受保護檔案，須重新建立
lock 並確認受影響的驗收證據。正式 Host 流程共用
`DEVBLUEPRINT_CURSOR_AGENT_DIR` 與 `--cursor-model auto`。

`release/evidence/host-smoke.json` 是明確發行稽核的 schema 11 真機收據；它包含 root/subdir
discovery 與 `.cursor/standards/agent-behavior-cases.json` 的 Cursor／Codex read-only
行為矩陣，不是持續寫入的 task state。Receipt 以同目錄 temporary file 原子取代；正式 record
只可稱 matrix capture，不能在獨立 review 前聲稱 release PASS。`host-smoke-independent-review.json` 將獨立評審的
逐列語意判定綁到完整 receipt SHA、recorder、reviewer、時間與 tool/model；精確覆蓋所有 passing／attempted rows、
空 audit-level unverified 及 recorder/reviewer 分離是滿分必要條件。它仍不是 E5 真實產品任務。若規則、Skills、案例、
方法學、標準或 Host 版本改變，須完整重錄並重新獨立審查才能重評滿分。
`agent-assets-independent-review.json` 是第二層逐資產 final re-score，必須由不同於 recorder 與逐列
語意 reviewer 的評估者完成；schema 3 worksheet 要逐 Skill 的 15 個評分維度各自列 rationale 與 evidence，
不是換名稱的滿分模板。分數按子分數上限、總和與既定權重重算；每個 face、desk/session 都至少 99
才達 excellence，全部 100 才能稱 perfect。缺少它時，audit 不給 Skills 最後 3 分。兩份 worksheet 都由工具產生
綁定欄位，但預設為 pending／blocked，不能自動填 PASS：

```powershell
python tools/host_smoke.py review-scaffold --output release/evidence/host-smoke.json --review-output release/evidence/host-smoke-independent-review.json
python tools/audit.py --asset-review-scaffold release/evidence/agent-assets-independent-review.json
```

若 Host discovery 已是非 PASS，runner 會保留未執行案例 identity 並標示
`attempted=false`，且不啟動任一 Host 的 behavior。若 behavior 中途外部失效，peer Host 只完成
當下已發出的一案，之後也停止；未執行列不計分。
正式 `record` 內含獨立預檢，無須另跑 `preflight`。先核對雙主機的原生交付判讀，再比對兩階段同一代表案的派工輸入，正式首案必須各自重新通過，才會繼續後續案例。單獨預檢僅作雙 Host 診斷，
不建立或更新 release evidence。裸 timeout 是 fail；只有明確 usage／rate／quota／capacity／spend
marker 才是 pending-external。正式收據另要求 Host 版號在完整矩陣前後完全一致，且 Cursor 的
非專案 Hooks 明確列為不可由本 repository 斷言。

Schema 11 將 Codex discovery 的原生 metadata 與 behavior 的正文取證拆開。Behavior 的
invocation-only stdio MCP `read_skill(name)` 僅開放六個 canonical 名稱，先由模型按 metadata 選技能，
再返回正文；runner 核對完整返回內容、精確 path/body SHA 與完成早於 delivery，收據只保留
path/digest 摘要，不保存正文或 call/request id。Probe 停用 shell_tool／Hooks／web search；
`--disable unified_exec` 保留為舊版相容請求，Codex 0.162.0-alpha.17.2 將一般 false 請求正規化為啟用。
該版 shell_tool=false 仍在原生 shell handler 註冊前返回；其他 utility 工具可能存在，
behavior telemetry 僅接受上述 reader 的實際調用。不修改全域或專案設定。
這是 capability-assisted evidence，不是預設 native body loading 的保證。
正式 Host 執行 profile 由操作者在本機選定已核對的完整 Codex build；請將該 runtime
放在 checkout 外的本機目錄，不納入 release ZIP，也不下載、安裝或改寫全域設定。
host-spec-snapshot 只記錄當次官方來源／native 相容摘要；完整真機 receipt 仍須重新取得並獨立審查。

Receipt 新增 reader、inventory checker、共用排除語義的 release consumer 與 first-party Agent inventory 的 hash 綁定；深層未評估
`AGENTS.md`／override、legacy Rule／`.mdc`、orphan Agent Skill、project Hooks 與治理 state 都拒絕。
Manifest 排除項不能隱藏 first-party Host-visible 來源；第三方／快取剪枝且不可未評估打包。
一般產品 state 與非 Agent 文件不誤判。掃描只在明確 audit／preflight 執行，不是工作閘門。
