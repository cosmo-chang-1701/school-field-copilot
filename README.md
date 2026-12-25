# 校園現場陪跑助理 Field Copilot

給學校教師與行政人員的校園知識查詢與文書草稿助理。

本專案是開源 demo：情境中的學校為虛構，所有內容皆為合成資料。

## 目前進度

M1、M2、M3 已完成，M4（MCP、Docker、CI）尚未完成。M1 包含資料層、種子資料、檢索、抽取式問答（引文校驗與拒答）與評估；M2 加上 HTTP API（知識庫、提問與回饋、未解問題、草稿流程、看板指標）與選配 LLM；M3 加上五個頁面的前端。

### 已知限制

- 口語問法仍常被拒答，作答的內容也不一定包含回答問題所需的關鍵段落；評估驗收為第四次嘗試才通過（見 [評估報告](backend/eval/results.md)）。
- 角色切換只是示範，不是真正的身分驗證：任何人都能自行指定 `X-Demo-Role`。
- 上傳大型文件會明顯拖慢問答。
- 更新文件需封存舊檔，再以新標題上傳。
- 核准與自評確認的版本比對只在前端：草稿頁會在送出前重新讀取並比對內容，但 API 不比對版本；讀取與送出之間的修改，或直接呼叫 API，仍可能放行修改後的內容。
- 低風險草稿被退回後，修改即可自評確認並匯出，不必再經主管。
- 首次下載模型期間，提問與建立草稿會排隊等待。
- 開啟 LLM 後，引文校驗只比對字詞重疊，仍可能放行與原文不符甚至相反的改寫；預設的抽取式答案是逐字原文，沒有這個問題。LLM 潤飾的草稿也需人工核對事實。

完整規劃見 [規格文件](docs/SPEC.md)。

## 後端

需要 Python 3.12 以上。以下指令在專案根目錄執行。

```bash
# 安裝
python3 -m venv .venv
source .venv/bin/activate
pip install -e "backend[dev]"

# 寫入種子資料（可重複執行）
python -m app.seed

# 檢索與引文評估（會更新 backend/eval/results.md）
python backend/eval/run_eval.py

# 啟動開發伺服器（健康檢查：http://localhost:8000/healthz）
uvicorn app.main:app --app-dir backend --reload --port 8000

# 測試
pytest backend/tests
```

首次執行檢索（例如跑評估）需下載約 1 GB 的重排序模型 `BAAI/bge-reranker-base`（MIT 授權），之後離線可用，不需任何 API Key。模型預設存放於 `backend/data/models`，可用環境變數 `FIELD_COPILOT_MODEL_DIR` 指定位置。模型尚未下載時，需要模型的測試會略過。

實測結果與限制見 [評估報告](backend/eval/results.md)。

### HTTP API

開發伺服器啟動時會自動建立資料表並寫入種子資料（可重複執行）。互動式文件在 http://localhost:8000/docs ，端點、角色權限與錯誤格式見 [API 契約](docs/spec/11-api.md)。

角色由 `X-Demo-Role` 標頭指定，可為 `teacher`、`admin`、`manager`；未帶時視為 `teacher`，其他值回 403。

提問範例（首次提問可能需要先下載模型）：

```bash
curl -X POST http://localhost:8000/api/questions \
  -H 'Content-Type: application/json' \
  -H 'X-Demo-Role: teacher' \
  -d '{"query": "事假要提前幾天申請？"}'
```

### 選配 LLM

預設關閉，不設定任何變數即可使用。`LLM_BASE_URL` 與 `LLM_MODEL` 都有值時才開啟。

| 環境變數 | 說明 |
|---|---|
| `LLM_BASE_URL` | OpenAI-compatible 服務的基底網址，例如 `http://localhost:11434/v1`；程式會接上 `/chat/completions` |
| `LLM_MODEL` | 模型名稱 |
| `LLM_API_KEY` | 服務需要驗證時填寫 |
| `LLM_TIMEOUT_SECONDS` | 逾時秒數，預設 15 |
| `LLM_MAX_CONCURRENT_CALLS` | 同時進行的 LLM 呼叫上限，預設 8；超過時該次不呼叫 LLM，改用未開啟 LLM 的做法 |

開啟後，提問、相關文件段落與草稿內容會送往所設定的服務。執行評估（`run_eval.py`）時應保持關閉。

## 前端

需要 Node.js `^20.19.0` 或 `>=22.12.0`。先依上一節在 8000 埠啟動後端，再另開終端機啟動前端開發伺服器，瀏覽 http://localhost:5173 ；`/api` 請求由開發伺服器轉送到後端。

```bash
cd frontend
npm install          # 安裝
npm run dev          # 開發伺服器
npx tsc --noEmit     # 型別檢查
npm run build        # 正式建置
```

五個頁面：

- 總覽看板：六項即時指標，可切換是否包含合成 demo 數據。
- 問知識庫：提問、展開引文原文、拒答提示與回饋。
- 文件草稿：產生草稿（含術語替換）、核准或自評確認、下載 Markdown 與複製 LINE 純文字。
- 校園導入計畫：虛構學校的試辦計畫；除另有註明者外，數字皆為假設或目標。
- 知識庫管理：文件清單與上傳、狀態管理、唯讀術語表與未解問題處理。

## 授權

[MIT License](LICENSE)
