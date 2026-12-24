## 8. 明確排除（Out of Scope）

以下功能**不得**實作，僅在文件或介面註記：
- 多語系（僅繁體中文）、即時串流回答（SSE/WebSocket）
- 學生學習診斷、評量或輔導建議
- 自動寄送 Email / LINE / 簡訊
- SSO、真實帳號密碼系統、多校／多組織權限
- 向量資料庫（Qdrant）與 Embedding（Ollama）：仍不建立向量資料庫與 embedding 索引；§5.2 的本機重排序模型不在排除之列
- `.docx` / `.pdf` 自動解析、雲端硬碟 / 校務系統外部串接
- 文件版本控管、多人協作編輯、術語表 CRUD 編輯
- MCP HTTP/SSE 遠端傳輸、雲端 K8s 部署、公開 Docker Registry 發布
