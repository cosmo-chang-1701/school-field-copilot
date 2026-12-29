# 校園現場陪跑助理 Field Copilot

給學校教師與行政人員的校園知識查詢與文書草稿助理。

本專案是開源 demo：情境中的學校為虛構，所有內容皆為合成資料。

## 目前進度

M1 至 M4 已完成。M1 包含資料層、種子資料、檢索、抽取式問答（引文校驗與拒答）與評估；M2 加上 HTTP API（知識庫、提問與回饋、未解問題、草稿流程、看板指標）與選配 LLM；M3 加上五個頁面的前端；M4 加上 MCP server、Docker Compose、CI 與公開檢核。

### 已知限制

- 口語問法仍常被拒答，作答的內容也不一定包含回答問題所需的關鍵段落；評估驗收為第四次嘗試才通過（見 [評估報告](backend/eval/results.md)）。
- 角色切換只是示範，不是真正的身分驗證：任何人都能自行指定 `X-Demo-Role`。
- 回答上的「檢索相關度」只反映段落與問題的相關程度，不代表答案正確。
- 上傳大型文件會明顯拖慢問答。
- 更新文件需封存舊檔，再以新標題上傳。
- 低風險草稿被退回後，修改即可自評確認並匯出，不必再經主管。MCP 工具建立的草稿例外：不可自評確認（含退回後修改），一律須主管核准。
- 首次下載模型期間或同時提問的人較多時，提問與建立草稿可能回 503（系統忙碌或模型準備中），請稍後再試。觸發下載的那一個請求會一直等到完成。
- 答案與引文是從原文逐字截取的片段：句中換行會接回，以冒號結尾的引導句會和其後的清單一起引用，但仍不保證語意完整。引導句未以冒號結尾（例如「下列行為禁止」之後直接列清單）時，項目可能少了「不得」「禁止」等前提，看起來甚至與原意相反；清單跨兩個分塊時，後面的項目同樣沒有引導句；沒有標點的欄位行（例如「地點：…」換行「對象：…」）會併在一起；引用區塊（`>`）內的換行仍會切開；引導句後面若是沒有清單符號的逐行文字，第二句起會失去引導句；引導句後空一行才接一般文字時，兩者分開引用；長文件分塊切在行尾時，硬換行的句子可能只顯示講到一半的部分，下一塊的片段也可能從行中開始；分塊切在行中時，重疊開頭落在引導句清單內會使下一塊的整個清單被略過，被修掉最後一行的片段也可能不完整；「○」開頭的代稱與清單符號只能依後接字詞判斷，可能誤判。預設的抽取式與開啟 LLM 都有這些限制。展開引文只會看到該片段、文件與章節名稱，重要事項請到「知識庫管理」頁檢視原文件的前後文。
- 開啟 LLM 後，問答時模型只負責挑選原文片段，不撰寫答案；但仍可能挑到不切題的內容，或漏掉例外條款。LLM 潤飾的草稿也需人工核對事實。

完整規劃見 [規格文件](docs/SPEC.md)。

## Docker 快速開始

只需要 Docker 與 Docker Compose v2，不需本機的 Python 或 Node.js，也不需任何 API Key。在專案根目錄執行：

```bash
docker compose up --build
```

啟動後瀏覽 http://localhost:8080 。需要改埠號或啟用 LLM 時，複製 [`.env.example`](.env.example) 為 `.env` 再修改（`.env` 不進版本控制）。

### 重排序模型

模型 `BAAI/bge-reranker-base`（MIT 授權）約 1 GB，不含在映像內。首次提問時下載，或在提問前先執行：

```bash
make model
# 沒有 make 時
docker compose run --rm api python -m app.download_model
```

下載完成後存放於 `model-cache` volume，之後離線可用。下載期間瀏覽器若先逾時，稍後重試即可。

忙碌時的行為由兩個後端環境變數控制。知識庫愈大，每個請求處理愈久，503 會增加：

| 環境變數 | 說明 |
|---|---|
| `RERANK_MAX_PENDING` | 同時進行問答、建立草稿的請求上限，預設 8；超過立即回 503。不可接近伺服器執行緒池大小（約 40），否則其他功能也會停住 |
| `RERANK_WAIT_SECONDS` | 等待模型載入、等待推論名額的期限（秒），兩段各自計算，預設 30；逾時回 503 |

`docker-compose.yml` 目前只轉傳 LLM 相關變數，寫在 `.env` 的上述兩項與其他一般常數不會傳入容器；需要時在 `docker-compose.override.yml` 的 `api`（及 `mcp`）服務加上 `environment`。

### 資料保存

```bash
docker compose --profile tools down      # 停止服務，保留資料與模型
docker compose --profile tools down -v   # 連同 volume 刪除：資料庫與模型都會消失
```

資料庫存放於 `app-data` volume，重建映像或容器後仍保留。仍連著的 MCP client 會讓 MCP 容器繼續佔住 volume，刪除 volume 前請先關閉。

### 安全

- 預設只綁定 `127.0.0.1`，其他電腦無法連線。
- 在 `.env` 設定 `WEB_BIND=0.0.0.0` 會開放給區網。本專案沒有身分驗證，且連線未加密：能連到的人都能自行指定角色（包含主管）、讀取與修改資料。只在可信任的網路使用，不要開放到網際網路。
- 網頁與後端 API 都只接受以 `localhost` 或 IP 位址連線（防 DNS rebinding），區網內請用 `http://<主機 IP>:8080`；使用主機名稱或網域會得到 421。
- 其他網站透過瀏覽器送出的寫入請求回 403；命令列等非瀏覽器呼叫端不受此限。
- `api` 服務預設不對外開埠。需要時參考 [`docker-compose.override.yml.example`](docker-compose.override.yml.example)，其中也說明如何連線主機上的 LLM。

### 常用指令

`make up`（背景啟動）、`make logs`、`make down`、`make mcp`、`make model`。`make test`、`make typecheck`、`make snapshot` 使用本機開發環境（見下節）；`make check-public` 執行公開檢核。

## MCP

MCP server 以 stdio 提供四個工具，不提供核准、匯出與刪除：

| 工具 | 用途 |
|---|---|
| `search_knowledge` | 搜尋知識庫原文段落（唯讀） |
| `get_citation` | 取得引文原文與文件資訊（唯讀） |
| `list_unanswered` | 列出未解問題（唯讀） |
| `create_draft` | 建立草稿並送審 |

`create_draft` 建立的草稿一律為待主管審核，且不回傳內文；須由主管在網頁核准後才可匯出。

使用前先啟動服務並下載模型：

```bash
docker compose up --build -d
docker compose run --rm api python -m app.download_model
```

MCP client 設定範例（路徑換成實際的專案位置）：

```json
{
  "mcpServers": {
    "field-copilot": {
      "command": "docker",
      "args": [
        "compose", "-f", "/path/to/school-field-copilot/docker-compose.yml",
        "--profile", "tools", "run", "--rm", "-T", "mcp"
      ]
    }
  }
}
```

若使用 `docker-compose.override.yml`，在 `args` 的第一個 `-f` 之後再加 `"-f", "/path/to/school-field-copilot/docker-compose.override.yml"`。

不經 Docker 時，在本機開發環境執行 `python -m mcp_server.server`。

## 本機開發：後端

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
| `LLM_BASE_URL` | OpenAI-compatible 服務的基底網址，例如 `http://localhost:11434/v1`；程式會接上 `/chat/completions`。使用 Docker 時，`localhost` 指容器本身，主機上的服務請用 `host.docker.internal`（見 [`docker-compose.override.yml.example`](docker-compose.override.yml.example)） |
| `LLM_MODEL` | 模型名稱 |
| `LLM_API_KEY` | 服務需要驗證時填寫 |
| `LLM_TIMEOUT_SECONDS` | 逾時秒數，預設 15 |
| `LLM_MAX_CONCURRENT_CALLS` | 同時進行的 LLM 呼叫上限，預設 8；超過時該次不呼叫 LLM，改用未開啟 LLM 的做法 |

開啟後，問答由模型從檢索到的段落挑選原文句子（不撰寫答案），草稿由模型潤飾；提問、相關文件段落與草稿內容會送往所設定的服務。執行評估（`run_eval.py`）時應保持關閉。

## 本機開發：前端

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
- 文件草稿：產生草稿（含術語替換）、核准或自評確認（MCP 建立的草稿只能由主管核准）、下載 Markdown 與複製 LINE 純文字。
- 校園導入計畫：虛構學校的試辦計畫；除另有註明者外，數字皆為假設或目標。
- 知識庫管理：文件清單與上傳、狀態管理、唯讀術語表與未解問題處理。

頁面以網址的 `#` 區分（例如 `#ask`），可重新整理與使用上一頁／下一頁；有尚未儲存的內容時會先詢問。

種子草稿中，以建立資料庫當天為準，活動紀錄與週報的日期落在過去、通知的活動日期落在未來，每份草稿的稽核紀錄以「建立」開頭。種子資料只寫入一次，調整內容只影響新建立的資料庫；既有資料庫須刪除後重建才會套用；重建會一併刪除自行建立的文件、提問、草稿與紀錄。

## 授權

[MIT License](LICENSE)
