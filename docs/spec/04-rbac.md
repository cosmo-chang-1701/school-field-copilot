## 4. 權限控制（RBAC）

- 前端提供角色切換下拉選單，所有 API 請求於 Header 帶入 `X-Demo-Role: teacher | admin | manager`（缺省視為 `teacher`）。
- 角色對應校園職能：`teacher`（教師）、`admin`（行政人員）、`manager`（處室主任／主管）。
- 後端依 `X-Demo-Role` 執行權限驗證，未授權一律回傳 `403 Forbidden`。

| 操作 | `teacher` | `admin` | `manager` |
|---|:---:|:---:|:---:|
| 提問、提交回饋 | ✓ | ✓ | ✓ |
| 建立草稿、編輯 `draft`/`rejected`、送審 | ✓ | ✓ | ✓ |
| 低風險草稿自評確認 (`self_confirmed`)；MCP 代理建立的草稿除外 | ✓ | ✓ | ✓ |
| 高風險草稿核准／退回 (`approved`/`rejected`) | ✗ | ✗ | ✓ |
| 匯出 `.md`／複製 LINE 純文字 | ✓ | ✓ | ✓ |
| 上傳／貼上文件、標記文件狀態 | ✗ | ✓ | ✓ |
| 結案未解問題 (`unanswered_questions`) | ✗ | ✓ | ✓ |
| 檢視看板與校園導入計畫頁 | ✓ | ✓ | ✓ |

- MCP 代理建立的草稿（`created_by_role = "mcp_agent"`）不論風險等級、任何角色都不可自評確認（含退回後修改者），須送審並由 `manager` 核准。`mcp_agent` 不是 `X-Demo-Role` 的可用值。

- 角色切換不是身分驗證。後端另有兩項與角色無關的防護：只接受以 `localhost` 或 IP 位址連線，以及阻擋其他網站透過瀏覽器送出的寫入請求（見 [API 契約](11-api.md)）。非瀏覽器呼叫端不受後者限制。
