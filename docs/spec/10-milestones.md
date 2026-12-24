## 10. 實作里程碑與驗收定義（DoD）

### M1：資料層 + 檢索 + 種子資料 + 評估
- 完成 `db.py`、`seed.py`、`retriever.py`、`reranker.py`、`qa.py`（抽取式組裝、引文校驗、拒答與未解問題）、`eval/run_eval.py`。
- **驗收**：評估集 15 題執行通過並產出 `eval/results.md`，滿足 `Recall@3 >= 0.85`、引文有效率 `100%`、拒答正確率 `3/3`。可答題作答率只報告，不設門檻。

### M2：後端 API + 核心測試
- 完成所有 FastAPI 路由與服務層（問答服務剩選配 LLM adapter 與回饋）。
- **驗收**：`pytest` 全過，涵蓋：引文校驗（含短句與 mock 幻覺拒答）、RBAC `403`、草稿風險分級與未放行 `409`、術語單次最長優先替換、上傳大小／UTF-8／重複檔名檢查、看板即時計算。

### M3：前端五頁
- 完成 React + Vite + TS 介面，對接後端 API。
- **驗收**：`typecheck` 與 `production build` 通過；無 `dangerouslySetInnerHTML`；無 LLM Key 下可走完「提問 → 引文展開 → 草稿（含術語替換）→ 核准／確認 → 下載 `.md` 與複製 LINE 純文字 → 看板更新」全流程。

### M4：MCP + Docker + CI + 公開檢核
- 完成 `mcp_server`、契約測試、Docker Compose、Makefile、README 與 CI。
- **驗收**：
  - `docker compose up --build` 正常啟動且重建後資料留存。
  - MCP 4 工具與 `tools.snapshot.json` 契約測試通過。
  - 全 Repo 關鍵字搜尋確認無密鑰、無真實學校或組織名與個資。
