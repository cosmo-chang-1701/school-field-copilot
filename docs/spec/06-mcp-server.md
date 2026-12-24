## 6. MCP Server 規格

- 傳輸方式：Python `stdio` server，共用後端 `services`。
- 暴露工具（僅此 4 項，**禁止**暴露核准、匯出、刪除工具）：
  1. `search_knowledge`（`readOnlyHint: true`）
  2. `get_citation`（`readOnlyHint: true`）
  3. `list_unanswered`（`readOnlyHint: true`）
  4. `create_draft`（`readOnlyHint: false`, `destructiveHint: false`）— 建立的草稿狀態固定為 `pending_review`，`created_by_role = "mcp_agent"`，套用術語替換並寫入 `audit_log`。
- 契約快照：產出 `backend/contracts/tools.snapshot.json` 並撰寫契約測試，工具 Schema 變更時測試必須失敗。
- 遙測 Log：每次呼叫輸出單行 JSON 至 stderr/log：`{"tool": "...", "latency_ms": 12.3, "success": true}`，**禁止**記錄使用者輸入全文。
