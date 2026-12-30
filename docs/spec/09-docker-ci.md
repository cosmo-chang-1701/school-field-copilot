## 9. Docker 與 CI 規格

- `docker compose up --build` 一條指令啟動（免本機 Python/Node）。
- `web` 服務對外預設綁定 `127.0.0.1:8080`，可由 `.env` 的 `WEB_BIND`、`WEB_PORT` 覆寫；等待 `api` 的 `GET /healthz` 通過後啟動。`api` 不對外開埠。
- `web`（nginx）只接受 `Host` 為 `localhost` 或 IP 位址字面值的請求，其他回 421；`api` 本身也以相同的允許清單檢查 `Host`（含直接開放埠號時）；`/api/` 請求本體上限與後端一致。
- SQLite 掛載於 named volume `app-data`，重排序模型掛載於 `model-cache`，重建容器不遺失。模型不放進映像，首次使用時下載。
- 版本固定：Python 依賴由含雜湊的鎖定檔（`backend/requirements.lock`、`requirements-dev.lock`）以 `--require-hashes` 安裝；基底映像固定到多架構 index digest；GitHub Actions 固定到 commit SHA，checkout 不保留憑證；重排序模型固定到 Hugging Face commit（`RERANK_REVISION` 可覆寫，下載時核對伺服器回傳的 commit）。更新步驟見[本機開發](../development.md#版本鎖定與更新)。
- 容器以非 root 使用者運行，移除所有 capabilities 並設 `no-new-privileges`；`.dockerignore` 採允許清單，映像不含測試、評估資料、模型、資料庫與 `.env`。
- `mcp` 服務使用 profile：`docker compose --profile tools run --rm mcp`；與 `api` 共用映像與兩個 volume，等 `api` 健康後啟動。
- GitHub Actions CI（`.github/workflows/ci.yml`）：
  - 後端 `pytest`、前端 `tsc --noEmit && npm run build`。
  - 公開檢核 `scripts/check_public.py`（取得完整 git 歷史）。
  - `docker compose build`、`up -d --wait`，並經 `web` 讀取 `/api/documents`。
  - 不下載模型、不執行模型評估。
  - 過期報告檢查（`backend/tests/test_eval_report.py`，隨 `pytest` 執行、不略過）：比對 `backend/eval/results.md` 記錄的題庫與種子文件 SHA-256、報告所列設定的預設值（`config.py`）、模型名稱與 revision、`requirements.lock` 的 fastembed 與 onnxruntime 版本，並確認校準結果仍與門檻一致、逐題結果列與驗收題庫一致、三項驗收指標仍達標。程式邏輯改動不會被偵測，仍須在本機重跑評估。
