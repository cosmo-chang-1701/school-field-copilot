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
- 家長通知，以及參與對象（活動紀錄）或分送對象（週報摘要）欄位含「家長」的草稿，匯出時只移除「## 參考依據」標題下（到下一個標題為止）符合系統格式、且出處為知識庫章節的引文。標題被刪改、引文與該標題之間插入其他標題，或引文格式、出處被改動時，該內容會照常匯出，請先確認匯出內容。判斷依據是建立草稿時填寫的欄位，事後在內文改對象不影響；以「家長」以外的稱呼（例如監護人、爸媽）填寫時不會移除；移除後沒有任何內容時拒絕匯出（`EXPORT_EMPTY`）。
- 低風險草稿被退回後，修改即可自評確認並匯出，不必再經主管。MCP 工具建立的草稿例外：不可自評確認（含退回後修改），一律須主管核准。
- 首次下載模型期間或同時提問的人較多時，提問與建立草稿可能回 503（系統忙碌或模型準備中），請稍後再試。觸發下載的那一個請求會一直等到完成。
- 答案與引文是從原文逐字截取的片段，不保證語意完整：清單可能缺少「不得」「禁止」等前提而看似與原意相反，長文件的分塊處也可能只顯示半句或漏掉清單；預設的抽取式與開啟 LLM 都有此限制。展開引文只會看到片段、文件與章節名稱，重要事項請到「知識庫管理」頁檢視原文件的前後文。各種情形見[規格 05 §5.3](docs/spec/05-algorithms.md#53-問答與引文校驗qa--citation-verification)。
- 開啟 LLM 後，問答時模型只負責挑選原文片段，不撰寫答案；但仍可能挑到不切題的內容，或漏掉例外條款。LLM 潤飾的草稿也需人工核對事實。

完整規劃見 [規格文件](docs/SPEC.md)。

## Docker 快速開始

### 系統需求

- Git、Docker（Engine 或 Desktop）與 Docker Compose（v2 以上）。不需本機的 Python 或 Node.js，也不需任何 API Key；`make` 可有可無。
- 磁碟：映像約 0.6 GB（後端 539 MB、網頁 90.5 MB），重排序模型快取約 1.1 GB；建置快取另計。
- 記憶體：`api` 容器載入模型前約 60 MB，載入後約 1.5 GB，實測高峰約 1.9 GB。MCP 容器執行搜尋時會另外載入一份模型，再占約 1.4 GB。量測時只有種子資料，高峰含一輪 8 個同時提問；文件較多或同時提問較多時可能更高，這些數字不是上限。
- 首次建置與下載模型需要網路。

以上為 linux/amd64 的實測值（`docker image ls`、模型目錄大小、`docker stats` 與 cgroup 的 `memory.peak`），其他環境可能不同。

### 啟動步驟

```bash
git clone https://github.com/cosmo-chang-1701/school-field-copilot.git
cd school-field-copilot
docker compose up --build -d                              # 建置並在背景啟動
docker compose run --rm api python -m app.download_model  # 下載模型（或 make model）
```

下載成功時最後會顯示「重排序模型已備妥。」。若顯示「重排序模型暫時無法使用，請稍後再試。」（可能伴隨錯誤堆疊），請確認網路與磁碟空間後重新執行同一個指令。

接著用瀏覽器開啟 http://localhost:8080 。若 8080 已被占用（啟動時出現埠號衝突錯誤），把 `.env.example` 複製為 `.env`、修改 `WEB_PORT`，重新執行 `docker compose up -d`，網址也改用新的埠號。

停止服務（保留資料與模型）：

```bash
docker compose --profile tools down
```

需要改埠號或啟用 LLM 時，複製 [`.env.example`](.env.example) 為 `.env` 再修改。`.env` 不進版本控制，且只有 Docker Compose 會讀取；本機開發的後端不讀，需自行設定環境變數。

### 重排序模型

模型 `BAAI/bge-reranker-base`（MIT 授權）約 1.1 GB，不含在映像內。略過上面的下載步驟時，會在首次需要模型時才下載：提問、建立草稿，或透過 MCP 搜尋知識庫、建立草稿。

程式固定下載 Hugging Face 上的 commit `2cfc18c9415c912f9d8155881c133215df768a70`（見 `backend/app/config.py`），快取中已有這個版本時不重複下載。環境變數 `RERANK_REVISION` 可改用其他版本（請填完整的 commit SHA）。以 `RERANK_MODEL` 改用其他模型而未指定 `RERANK_REVISION` 時不固定版本，由 fastembed 下載當時的最新版。換模型或版本後，門檻與評估結果不再適用，須重新校準與評估。

固定版本時，快取中缺檔、檔案大小不符或下載紀錄格式異常會重新下載（紀錄異常但檔案齊全而無法連網時沿用現有檔案）；連線類錯誤最多嘗試三次，但累計超過 `MODEL_DOWNLOAD_RETRY_BUDGET_SECONDS`（預設 120 秒；`docker-compose.yml` 不轉傳）後不再開始下一次。伺服器回傳的 commit 與固定的 commit SHA 不一致時下載失敗。為了讓下載有逾時，不使用 Hugging Face 的 Xet 傳輸。

`docker-compose.yml` 不轉傳 `RERANK_MODEL`、`RERANK_REVISION`，只寫在 `.env` 不會生效。Docker 下要改，請在 `docker-compose.override.yml` 同時設定 `api` 與 `mcp`，之後重新執行 `docker compose up -d` 與下載指令：

```yaml
services:
  api:
    environment:
      RERANK_REVISION: 完整的 commit SHA
  mcp:
    environment:
      RERANK_REVISION: 完整的 commit SHA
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
# 安裝（依鎖定檔安裝固定版本並核對雜湊）
python3 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r backend/requirements-dev.lock
pip install --no-deps -e backend

# 寫入種子資料（可重複執行）
python -m app.seed

# 檢索與引文評估（會更新 backend/eval/results.md）
python backend/eval/run_eval.py

# 啟動開發伺服器（健康檢查：http://localhost:8000/healthz）
uvicorn app.main:app --app-dir backend --reload --port 8000

# 測試
pytest backend/tests
```

首次執行檢索（例如跑評估）需下載約 1.1 GB 的重排序模型 `BAAI/bge-reranker-base`（MIT 授權），之後離線可用，不需任何 API Key。模型預設存放於 `backend/data/models`，可用環境變數 `FIELD_COPILOT_MODEL_DIR` 指定位置。模型尚未下載時，需要模型的測試會略過。

實測結果與限制見 [評估報告](backend/eval/results.md)。

CI 不跑評估，只用不需模型的測試檢查報告是否過期：能抓到題庫、種子文件、報告所列設定的預設值、模型版本、fastembed 與 onnxruntime 版本的變更，以及驗收指標未達標；抓不到程式邏輯改動，改到檢索或問答程式時仍須在本機重跑評估。完整範圍見 [評估說明](backend/eval/README.md#過期報告檢查)。

### 版本鎖定與更新

| 項目 | 固定方式 |
|---|---|
| Python 套件 | `backend/requirements.lock`（映像）與 `backend/requirements-dev.lock`（開發與 CI），含雜湊 |
| 前端套件 | `frontend/package-lock.json` |
| 基底映像 | 兩個 `Dockerfile` 的 `FROM` 使用 `tag@sha256`（多架構 index digest） |
| GitHub Actions | `uses` 使用完整 commit SHA，後方註解版本 |
| 重排序模型 | `backend/app/config.py` 的 `DEFAULT_RERANK_REVISION` |

安裝本專案本身時（`pip install --no-deps -e backend`），pip 會另外下載建置工具 `setuptools`；版本固定在 `backend/pyproject.toml`，但不核對雜湊。

固定版本不會自動取得安全修正，需定期更新。修改 `backend/pyproject.toml` 的依賴後，以 [uv](https://docs.astral.sh/uv/) 重新產生兩個鎖定檔（順序不可對調，執行期版本跟隨開發版）：

```bash
uv pip compile backend/pyproject.toml --extra dev --universal --python-version 3.12 --generate-hashes -o backend/requirements-dev.lock
uv pip compile backend/pyproject.toml -c backend/requirements-dev.lock --universal --python-version 3.12 --generate-hashes -o backend/requirements.lock
```

既有版本會保留。要升級時，在第一個指令加 `--upgrade`（全部）或 `--upgrade-package 套件名稱`，再執行第二個指令。更新後請執行測試、評估與 `docker compose build`。

基底映像的新 digest 以 `docker buildx imagetools inspect <image>:<tag>` 查詢（取最上層的 `Digest`）；Actions 的 SHA 以 `gh api repos/<owner>/<repo>/commits/<版本 tag> --jq .sha` 查詢。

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
| `DRAFT_POLISH_MAX_CHARS` | 草稿潤飾回覆的字數上限，預設 15000；超過時沿用範本骨架。`docker-compose.yml` 不轉傳，Docker 下須以 `docker-compose.override.yml` 設定 |
| `LLM_MAX_CONCURRENT_CALLS` | 同時進行的 LLM 呼叫上限，預設 8；超過時該次不呼叫 LLM，改用未開啟 LLM 的做法 |

開啟後，問答由模型從檢索到的段落挑選原文句子（不撰寫答案），草稿由模型潤飾；提問、相關文件段落與草稿內容會送往所設定的服務。開啟時 `run_eval.py` 不執行評估，請先清除這些變數。

## 本機開發：前端

需要 Node.js `^20.19.0` 或 `>=22.12.0`。先依上一節在 8000 埠啟動後端，再另開終端機啟動前端開發伺服器，瀏覽 http://localhost:5173 ；`/api` 請求由開發伺服器轉送到後端。

```bash
cd frontend
npm ci               # 依 lock 檔安裝
npm run dev          # 開發伺服器
npx tsc --noEmit     # 型別檢查
npm run build        # 正式建置
```

五個頁面：

- 總覽看板：六項即時指標，可切換是否包含合成 demo 數據。僅看本次操作數據時，對合成草稿匯出、對合成提問回饋也不計入。
- 問知識庫：提問、展開引文原文、拒答提示與回饋。
- 文件草稿：產生草稿（含術語替換）、核准或自評確認（MCP 建立的草稿只能由主管核准）、下載 Markdown 與複製 LINE 純文字（家長通知與對象含「家長」的草稿匯出時不含參考依據）。
- 校園導入計畫：虛構學校的試辦計畫；除另有註明者外，數字皆為假設或目標。
- 知識庫管理：文件清單與上傳、狀態管理、唯讀術語表與未解問題處理。

頁面以網址的 `#` 區分（例如 `#ask`），可重新整理與使用上一頁／下一頁；有尚未儲存的內容時會先詢問。

種子草稿中，以建立資料庫當天為準，活動紀錄與週報的日期落在過去、通知的活動日期落在未來，每份草稿的稽核紀錄以「建立」開頭。種子資料只寫入一次，調整內容只影響新建立的資料庫；既有資料庫須刪除後重建才會套用；重建會一併刪除自行建立的文件、提問、草稿與紀錄。

## 授權

[MIT License](LICENSE)
