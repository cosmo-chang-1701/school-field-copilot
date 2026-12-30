# 本機開發

本機開發、評估、版本鎖定與 HTTP API 入口。本文件是操作說明，不是規格；規格見 [SPEC.md](SPEC.md)。常用的 `make` 目標見[部署與設定](deployment.md#常用指令)。

## 目前進度

M1 至 M4 已完成。M1 包含資料層、種子資料、檢索、抽取式問答（引文校驗與拒答）與評估；M2 加上 HTTP API（知識庫、提問與回饋、未解問題、草稿流程、看板指標）與選配 LLM；M3 加上五個頁面的前端；M4 加上 MCP server、Docker Compose、CI 與公開檢核。各里程碑的驗收定義見[規格 10](spec/10-milestones.md)。

## 後端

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

## 評估

實測結果與限制見 [評估報告](../backend/eval/results.md)。

CI 不跑評估，只用不需模型的測試檢查報告是否過期：能抓到題庫、種子文件、報告所列設定的預設值、模型版本、fastembed 與 onnxruntime 版本的變更，以及驗收指標未達標；抓不到程式邏輯改動，改到檢索或問答程式時仍須在本機重跑評估。完整範圍見 [評估說明](../backend/eval/README.md#過期報告檢查)。

開啟 LLM（`LLM_BASE_URL` 與 `LLM_MODEL` 都有值，見[選配 LLM](deployment.md#選配-llm)）時 `run_eval.py` 不執行評估，請先清除這些變數。

## 版本鎖定與更新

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

## HTTP API

開發伺服器啟動時會自動建立資料表並寫入種子資料（可重複執行）。互動式文件在 http://localhost:8000/docs ，端點、角色權限與錯誤格式見 [API 契約](spec/11-api.md)。

角色由 `X-Demo-Role` 標頭指定，可為 `teacher`、`admin`、`manager`；未帶時視為 `teacher`，其他值回 403。

提問範例（首次提問可能需要先下載模型）：

```bash
curl -X POST http://localhost:8000/api/questions \
  -H 'Content-Type: application/json' \
  -H 'X-Demo-Role: teacher' \
  -d '{"query": "事假要提前幾天申請？"}'
```

## 前端

需要 Node.js `^20.19.0` 或 `>=22.12.0`。先依[後端](#後端)一節在 8000 埠啟動後端，再另開終端機啟動前端開發伺服器，瀏覽 http://localhost:5173 ；`/api` 請求由開發伺服器轉送到後端。

```bash
cd frontend
npm ci               # 依 lock 檔安裝
npm run dev          # 開發伺服器
npx tsc --noEmit     # 型別檢查
npm run build        # 正式建置
```

頁面與行為規格見[規格 07](spec/07-frontend.md)。
