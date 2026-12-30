# 部署與設定

以 Docker Compose 部署時的需求、模型、環境變數、資料保存、安全與 MCP 設定。本文件是操作說明，不是規格；規格見 [SPEC.md](SPEC.md)。

## 系統需求

- Git、Docker（Engine 或 Desktop）與 Docker Compose（v2 以上）。不需本機的 Python 或 Node.js，也不需任何 API Key；`make` 可有可無。
- 磁碟：映像約 0.6 GB（後端 539 MB、網頁 90.5 MB），重排序模型快取約 1.1 GB；建置快取另計。
- 記憶體：`api` 容器載入模型前約 60 MB，載入後約 1.5 GB，實測高峰約 1.9 GB。MCP 容器執行搜尋時會另外載入一份模型，再占約 1.4 GB。量測時只有種子資料，高峰含一輪 8 個同時提問；文件較多或同時提問較多時可能更高，這些數字不是上限。
- 首次建置與下載模型需要網路。

以上為 linux/amd64 的實測值（`docker image ls`、模型目錄大小、`docker stats` 與 cgroup 的 `memory.peak`），其他環境可能不同。

## 啟動步驟

```bash
git clone https://github.com/cosmo-chang-1701/school-field-copilot.git
cd school-field-copilot
docker compose up --build -d                              # 建置並在背景啟動
docker compose run --rm api python -m app.download_model  # 下載模型（或 make model）
```

下載成功時最後會顯示「重排序模型已備妥。」。若顯示「重排序模型暫時無法使用，請稍後再試。」（可能伴隨錯誤堆疊），請確認網路與磁碟空間後重新執行同一個指令。

接著用瀏覽器開啟 http://localhost:8080 。頁首的「示範角色」可切換（教師、行政人員、主管）。若 8080 已被占用（啟動時出現埠號衝突錯誤），把 `.env.example` 複製為 `.env`、修改 `WEB_PORT`，重新執行 `docker compose up -d`，網址也改用新的埠號。

停止服務（保留資料與模型）：

```bash
docker compose --profile tools down
```

需要改埠號或啟用 LLM 時，複製 [`.env.example`](../.env.example) 為 `.env` 再修改。`.env` 不進版本控制，且只有 Docker Compose 會讀取；本機開發的後端不讀，需自行設定環境變數。

## 功能與操作說明

### 問知識庫

- 用中文提問，答案由知識庫原文的片段組成（最多三則），每則可展開引文，查看原文、文件名稱與章節。
- 回答附「檢索相關度」，只表示段落與問題的相關程度，不代表答案正確。
- 找不到足夠依據時明確拒答、不提供答案，並自動列入「未解問題」。
- 可回饋「有幫助」「沒有幫助」「需要人工協助」；拒答時只有後兩項。

### 文件草稿

- 填寫標題、日期、地點、對象、聯絡窗口與事項要點，套用範本產生草稿；知識庫中找得到相關條文時，附在「參考依據」。
- 放行規則：

| 草稿 | 放行方式 |
|---|---|
| 家長通知（高風險） | 須由主管核准 |
| 活動紀錄、週報摘要（低風險） | 自評確認，或送審由主管核准 |
| MCP 代理建立的任何草稿 | 一律須由主管核准 |

- 主管可核准或退回（退回須填備註）。未放行前不能匯出；放行後內容鎖定。每份草稿保留稽核紀錄。

![文件草稿與放行流程](assets/drafts.png)

*合成資料示範畫面：示範角色為「主管」，草稿清單顯示風險等級與放行狀態。*

### 匯出

- 下載 Markdown，或複製適合貼到 LINE 的純文字。系統不會自動寄送任何訊息。
- 家長通知，以及對象欄位含「家長」的草稿，匯出時不含系統附加的參考依據（有例外情形，見[已知限制](limitations.md)）。

### 術語替換

- 建立草稿時，依術語表自動把原用詞換成統一用詞，並列出替換了什麼、幾次；引用的原文不替換。術語表在畫面上只能檢視。

### 知識庫與未解問題

- 上傳 `.md`、`.txt` 檔（1 MB 以內）或直接貼上文字。
- 文件可標記為「使用中」「待更新」「已封存」；封存後不再用於問答，發布超過 180 天的文件會列為待更新。
- 未解問題依詢問次數排列，可填寫處理說明、關聯文件後標記已解決，或標記不處理。
- 上傳、標記狀態與結案需行政人員或主管角色。

### 總覽看板與導入計畫

- 六項即時指標：本週提問數、有引文回答率、拒答率、草稿核准率、未解問題數、自評省時（分鐘；是使用者自評值，非實測）。
- 預設含合成 demo 數據，可切換為「僅看本次操作數據」（對合成草稿匯出、對合成提問回饋也不計入）。
- 「校園導入計畫」頁是虛構學校的試辦計畫；除另有註明者外，數字皆為假設或目標。

## 重排序模型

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

## 忙碌保護的設定

忙碌時的行為由兩個後端環境變數控制。知識庫愈大，每個請求處理愈久，503 會增加：

| 環境變數 | 說明 |
|---|---|
| `RERANK_MAX_PENDING` | 同時進行問答、建立草稿的請求上限，預設 8；超過立即回 503。不可接近伺服器執行緒池大小（約 40），否則其他功能也會停住 |
| `RERANK_WAIT_SECONDS` | 等待模型載入、等待推論名額的期限（秒），兩段各自計算，預設 30；逾時回 503 |

`docker-compose.yml` 目前只轉傳 LLM 相關變數，寫在 `.env` 的上述兩項與其他一般常數不會傳入容器；需要時在 `docker-compose.override.yml` 的 `api`（及 `mcp`）服務加上 `environment`。

## 選配 LLM

預設關閉，不設定任何變數即可使用。`LLM_BASE_URL` 與 `LLM_MODEL` 都有值時才開啟。

| 環境變數 | 說明 |
|---|---|
| `LLM_BASE_URL` | OpenAI-compatible 服務的基底網址，例如 `http://localhost:11434/v1`；程式會接上 `/chat/completions`。使用 Docker 時，`localhost` 指容器本身，主機上的服務請用 `host.docker.internal`（見 [`docker-compose.override.yml.example`](../docker-compose.override.yml.example)） |
| `LLM_MODEL` | 模型名稱 |
| `LLM_API_KEY` | 服務需要驗證時填寫 |
| `LLM_TIMEOUT_SECONDS` | 逾時秒數，預設 15 |
| `DRAFT_POLISH_MAX_CHARS` | 草稿潤飾回覆的字數上限，預設 15000；超過時沿用範本骨架。`docker-compose.yml` 不轉傳，Docker 下須以 `docker-compose.override.yml` 設定 |
| `LLM_MAX_CONCURRENT_CALLS` | 同時進行的 LLM 呼叫上限，預設 8；超過時該次不呼叫 LLM，改用未開啟 LLM 的做法 |

開啟後，問答由模型從檢索到的段落挑選原文句子（不撰寫答案），草稿由模型潤飾；提問、相關文件段落與草稿內容會送往所設定的服務。開啟時 `run_eval.py` 不執行評估，請先清除這些變數。

## 資料保存

```bash
docker compose --profile tools down      # 停止服務，保留資料與模型
docker compose --profile tools down -v   # 連同 volume 刪除：資料庫與模型都會消失
```

資料庫存放於 `app-data` volume，重建映像或容器後仍保留。仍連著的 MCP client 會讓 MCP 容器繼續佔住 volume，刪除 volume 前請先關閉。

### 種子資料

種子草稿中，以建立資料庫當天為準，活動紀錄與週報的日期落在過去、通知的活動日期落在未來，每份草稿的稽核紀錄以「建立」開頭。種子資料只寫入一次，調整內容只影響新建立的資料庫；既有資料庫須刪除後重建才會套用；重建會一併刪除自行建立的文件、提問、草稿與紀錄。

## 安全

- 預設只綁定 `127.0.0.1`，其他電腦無法連線。
- 在 `.env` 設定 `WEB_BIND=0.0.0.0` 會開放給區網。本專案沒有身分驗證，且連線未加密：能連到的人都能自行指定角色（包含主管）、讀取與修改資料。只在可信任的網路使用，不要開放到網際網路。
- 請勿輸入或上傳真實個人資料。
- 網頁與後端 API 都只接受以 `localhost` 或 IP 位址連線（防 DNS rebinding），區網內請用 `http://<主機 IP>:8080`；使用主機名稱或網域會得到 421。
- 其他網站透過瀏覽器送出的寫入請求回 403；命令列等非瀏覽器呼叫端不受此限。
- `api` 服務預設不對外開埠。需要時參考 [`docker-compose.override.yml.example`](../docker-compose.override.yml.example)，其中也說明如何連線主機上的 LLM。

## 常用指令

`make up`（背景啟動）、`make logs`、`make down`、`make mcp`、`make model`。`make test`、`make typecheck`、`make snapshot` 使用本機開發環境（見[本機開發](development.md)）；`make check-public` 執行公開檢核。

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

不經 Docker 時，在[本機開發環境](development.md)執行 `python -m mcp_server.server`。
