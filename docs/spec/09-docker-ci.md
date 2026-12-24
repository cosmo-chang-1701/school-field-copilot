## 9. Docker 與 CI 規格

- `docker compose up --build` 一條指令啟動（免本機 Python/Node）。
- `web` 服務對外預設 Port `8080`（可由 `.env` 的 `WEB_PORT` 覆寫），等待 `api` 的 `GET /healthz` 通過後啟動。
- SQLite 掛載於 named volume `app-data`，重建容器資料不遺失。
- 容器以非 root 使用者運行；`.dockerignore` 排除 `.env`、`node_modules`、`*.db`、建置產物。
- `mcp` 服務使用 profile：`docker compose --profile tools run --rm mcp`。
- GitHub Actions CI（`.github/workflows/ci.yml`）：執行後端 `pytest` + 前端 `tsc --noEmit && npm run build` + `docker compose build`。
