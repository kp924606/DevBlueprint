# Release evidence paths (canonical, not packaged)

正式 Host／資產證據只寫入下列四個 **canonical** 路徑。公開 Git 歷史與 release ZIP
**不包含**實際收據內容；收據僅存在於隔離驗收工作複本，或獨立命名的
`release-evidence-sidecar/`（倉庫外／由 release manifest 排除的 sidecar）。

| Canonical path | Purpose |
|---|---|
| `release/evidence/host-smoke.json` | Host smoke receipt (schema 11) |
| `release/evidence/host-spec-snapshot.json` | Official Host/docs compatibility snapshot |
| `release/evidence/host-smoke-independent-review.json` | Independent semantic review of receipt rows |
| `release/evidence/agent-assets-independent-review.json` | Independent Rule/Skill final re-score |

`tools/audit.py` 在解壓並驗證乾淨 ZIP lock 之後，只會把來源工作複本中經正規檔案
（非 symlink／junction／alias）驗證的上述四檔，複製到測試暫存複本的同名路徑。
缺檔、alias 或 hash／責任分離失敗時不得以 fixture 或舊收據冒充正式證據。

Materialize from a sidecar before acceptance (example):

```powershell
python tools/evidence_sidecar.py materialize --sidecar <sidecar-root> --root <repository-root>
```
