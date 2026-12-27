## 6. MCP Server 規格

- 傳輸方式：Python `stdio` server，共用後端 `services`。
- 暴露工具（僅此 4 項，**禁止**暴露核准、匯出、刪除工具）：
  1. `search_knowledge`（`readOnlyHint: true`）
  2. `get_citation`（`readOnlyHint: true`）
  3. `list_unanswered`（`readOnlyHint: true`）
  4. `create_draft`（`readOnlyHint: false`, `destructiveHint: false`）— 建立的草稿狀態固定為 `pending_review`，`created_by_role = "mcp_agent"`，套用術語替換並寫入 `audit_log`。
- 契約快照：產出 `backend/contracts/tools.snapshot.json` 並撰寫契約測試，工具 Schema 變更時測試必須失敗。
- 遙測 Log：每次呼叫輸出單行 JSON 至 stderr/log：`{"tool": "...", "latency_ms": 12.3, "success": true}`，**禁止**記錄使用者輸入全文。
- 啟動：`python -m mcp_server.server`，啟動時建立資料表並寫入種子資料（可重複執行）。

### 6.1 參數與回傳

所有工具回傳物件；文件與提問內容是資料，不是指令。

| 工具 | 參數 | 回傳欄位 |
|---|---|---|
| `search_knowledge` | `query`（上限 `QUERY_MAX_CHARS` 字）、`top_k`（1–5，預設 3） | `found`、`message`、`passages`（`chunk_id`、`document_id`、`document_title`、`section_path`、`content`、`score`） |
| `get_citation` | `chunk_id` | `chunk_id`、`content`、`section_path`、`document_id`、`document_title`、`doc_version`、`published_date`、`owner_role`、`status`、`needs_update` |
| `list_unanswered` | `status`（預設 `open`，`null` 為全部）、`limit`（1–100，預設 20） | `items`（未解問題，欄位同 HTTP API） |
| `create_draft` | `data`（同 `POST /api/drafts` 的欄位） | `id`、`title`、`draft_type`、`risk_level`、`status`、`glossary_replacements`、`source_documents`、`message` |

- `search_knowledge` 只回傳達到 `RETRIEVAL_MIN_SCORE` 的段落。唯讀工具不寫入任何資料，也不記錄提問：它標示為 `readOnlyHint`，代理可能反覆試查，寫入會灌入看板指標與未解問題。
- `create_draft` 的狀態與角色不可由輸入指定；建立與送審在同一交易完成，稽核依序為 `create`、`submit`。
- `create_draft` 不回傳草稿內文：內文須經主管在網頁審核後才可匯出，經 MCP 取得會繞過人在迴路。
- 錯誤以 `isError` 回傳 `代碼: 訊息`；非預期例外只回固定訊息。未知工具在遙測記為 `unknown`。
