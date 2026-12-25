# MCP 工具契約

`tools.snapshot.json` 由 MCP server 的工具定義產出，`tests/test_mcp_contract.py` 會比對兩者。

修改工具名稱、說明、參數、回傳結構或 annotations 後，在 repo 根目錄的虛擬環境重新產生，並檢視差異：

```bash
python -m mcp_server.snapshot
```

產生時不要設定 `QUERY_MAX_CHARS` 等覆寫環境變數，否則快照中的參數上限會跟著改變。
