# CLAUDE.md — school-field-copilot

本專案為「校園現場陪跑助理 Field Copilot」（公開 Repo，MIT License），面向一般學校教師與行政人員的知識查詢與文書草稿助理。
完整功能、資料模型、演算法與驗收標準請以 **`docs/field-copilot-spec.md`** 為唯一事實來源（Single Source of Truth）。

## 1. 常用開發與驗證指令

部分指令對應的檔案由後續里程碑建立，目前進度見 `README.md`。

### 後端（Python 3.12 + FastAPI）

```bash
# 建立虛擬環境並安裝後端（含開發依賴）
python3 -m venv .venv
source .venv/bin/activate
pip install -e "backend[dev]"

# 啟動本機開發伺服器
uvicorn app.main:app --app-dir backend --reload --port 8000

# 執行冪等種子資料
python -m app.seed

# 執行單元與契約測試
pytest backend/tests

# 執行檢索與引文評估（會更新 backend/eval/results.md）
python backend/eval/run_eval.py
```

### 前端（React + Vite + TypeScript）

```bash
cd frontend
npm install
npm run dev          # 開發伺服器
npx tsc --noEmit     # 型別檢查（必過）
npm run build        # 正式建置（必過）
```

### MCP Server 與 Docker

```bash
# 本機測試 MCP stdio server
python -m mcp_server.server

# Docker 一鍵啟動（預設對外 Port 8080）
docker compose up --build

# 透過 Docker 執行 MCP 工具
docker compose --profile tools run --rm mcp
```

## 2. 架構與程式碼規範

### 後端（Python）

* **架構分層**：路由（`routers/`）僅處理 HTTP 進出與 `X-Demo-Role` 權限檢查；所有業務邏輯放在 `services/`，供 FastAPI 與 `mcp_server/` 共用。
* **資料庫**：僅使用標準函式庫 `sqlite3`，不引入 ORM 或遷移框架。所有連線初始化必須執行：
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA foreign_keys = ON;
  PRAGMA busy_timeout = 5000;
  ```
* **設定管理**：檢索分數門檻、4-gram 門檻、timeout 等常數統一放於 `backend/app/config.py`，並支援環境變數覆寫。
* **引文與術語**：
  * 引文校驗必須執行 NFKC + 空白正規化子字串比對與 4-gram 重疊檢查（含短句例外與全滅拒答）。
  * 術語替換必須使用「依長度由長到短排序之單次掃描正則（single-pass alternation）」，禁止迴圈逐一 replace。
* **MCP 契約**：修改工具定義時須同步檢視 `backend/contracts/tools.snapshot.json`；遙測 log 僅輸出單行 JSON（`tool`, `latency_ms`, `success`），**禁止記錄輸入全文**。

### 前端（TypeScript / React）

* **狀態管理**：僅使用 React 原生頁面層級狀態，不引入 Redux / Zustand 等大型狀態庫。
* **視覺規範**：紙感底色（`#F8F6F1`）、深綠主色 + 墨色文字、大字級、響應式；**禁止**漸層、玻璃擬態（glassmorphism）與機器人圖示；狀態不可僅靠顏色區分。
* **固定標示**：每頁皆須顯示 `開源 demo｜虛構情境與合成資料`。
* **防 XSS**：**禁止**使用 `dangerouslySetInnerHTML`；Markdown 渲染須關閉 raw HTML（不使用 `rehype-raw`），連結協議僅允許 `http:`、`https:`、`mailto:`。

## 3. 絕對不可違反的紅線

1. **零外部依賴預設路徑**：在未設定任何 LLM API Key 的狀態下，所有核心功能（問答、引文、拒答、草稿生成、術語替換、核准、匯出、看板）必須完整運作（不需 API Key；本機重排序模型首次下載後可離線）。
2. **嚴守 Out of Scope**：禁止實作 `docs/field-copilot-spec.md` 第 8 節明確排除之項目（如自動寄送訊息、SSO、向量資料庫、`.docx`/`.pdf` 解析、SSE 串流等）。
3. **人在迴路雙重擋**：高風險草稿未經 `manager` 核准、低風險草稿未經確認前，UI 按鈕 disabled 且 API 回傳 `409 Conflict`；放行後鎖定不可編輯。
4. **公開與安全規範**：
   * 全 Repo 禁止出現真實學校或組織名稱、標誌、個資、密鑰或本機絕對路徑。
   * 僅可連結公開專案：`spec-ops-pipeline`、`nexus-seeker`、`sc-translation-pack`。

## 4. 開發與驗收工作流

* 依 `docs/field-copilot-spec.md` 的里程碑順序推進：**M1（資料層＋檢索＋評估）→ M2（後端 API＋測試）→ M3（前端五頁）→ M4（MCP＋Docker＋CI）**。
* 每次完成一個里程碑或重大修改後，必須執行對應檢查並確認全數通過：
  1. `pytest backend/tests`
  2. `cd frontend && npx tsc --noEmit && npm run build`
  3. 涉及檢索或問答修改時，重跑 `python backend/eval/run_eval.py` 確認 `Recall@3 >= 0.85`、引文有效率 `100%`、拒答 `3/3`。