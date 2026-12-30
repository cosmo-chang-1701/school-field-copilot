# 校園現場陪跑助理 Field Copilot

[![CI](https://github.com/cosmo-chang-1701/school-field-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/cosmo-chang-1701/school-field-copilot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

給學校教師與行政人員的校園知識查詢與文書草稿助理：問校內規定附上原文出處，撰寫通知與紀錄先產生草稿、經人確認後才可匯出。

> **開源 demo｜虛構情境與合成資料**：情境中的學校為虛構，內容皆為合成資料。預設不需 API Key，本機重排序模型首次下載後可離線使用。

![總覽看板（合成資料示範畫面）](docs/assets/overview.png)

*總覽看板示範畫面（合成資料，非真實學校數據；MIT License — Copyright (c) 2026 Cosmo Chang）。*

## 核心功能

- **問知識庫（附引文與拒答）**：以中文提問並附上最多三則原文引文；依據不足時明確拒答並列入未解問題（見[功能與操作說明](docs/deployment.md#功能與操作說明)）。
- **文件草稿與放行流程**：套用範本起草家長通知、活動紀錄與週報摘要；家長通知與 MCP 草稿須由主管核准，未放行不可匯出（[操作細節](docs/deployment.md#功能與操作說明)）。
- **匯出與安全界線**：支援 Markdown 下載與 LINE 純文字複製，不會自動寄送訊息；含家長對象的草稿匯出時移除系統參考依據（例外見[已知限制](docs/limitations.md)）。
- **術語、知識庫與未解問題**：建稿自動套用術語替換，支援 `.md`/`.txt` 上傳、狀態管理與未解問題追蹤。
- **總覽看板與導入計畫**：即時顯示六項指標，預設含合成 demo 數據，可切換只看本次操作數據；另含虛構學校試辦計畫。
- **MCP 代理整合**：提供查詢與起草四個工具，不提供核准、匯出與刪除（見 [MCP 設定](docs/deployment.md#mcp)）。
- **選配 LLM**：預設關閉，啟用後協助挑選原文句子與潤飾草稿，內容會送往設定的服務（見[選配 LLM](docs/deployment.md#選配-llm)）。

<details>
<summary>預覽：文件草稿與放行畫面</summary>

![文件草稿與放行流程（合成資料示範畫面）](docs/assets/drafts.png)

</details>

## 快速開始

需要 Git、Docker（含 Docker Compose v2 以上）與網路連線；重排序模型約 1.1 GB，執行時約需 2 GB 記憶體（見[系統需求](docs/deployment.md#系統需求)）。

```bash
git clone https://github.com/cosmo-chang-1701/school-field-copilot.git
cd school-field-copilot
docker compose up --build -d
docker compose run --rm api python -m app.download_model
```

看到「重排序模型已備妥。」後，開啟 http://localhost:8080 。頁首「示範角色」可切換教師、行政人員、主管。

停止服務（保留資料與模型）：`docker compose --profile tools down`。埠號衝突或進階設定見[部署與設定](docs/deployment.md)，本機開發見[本機開發](docs/development.md)。

## 使用前提醒

本專案**無身分驗證**、**不可開放到網際網路**、**請勿輸入或上傳真實個人資料**；答案為原文片段可能缺前提，**匯出前請自行確認內容**。完整注意事項見[已知限制](docs/limitations.md)。

## 文件

| 文件 | 內容 |
|---|---|
| [部署與設定](docs/deployment.md) | 系統需求、操作說明、環境變數、安全、MCP 設定 |
| [本機開發](docs/development.md) | 開發環境、測試與評估、版本鎖定更新、HTTP API |
| [已知限制](docs/limitations.md) | 完整使用限制與注意事項 |
| [規格文件](docs/SPEC.md) | 功能、資料模型、演算法與驗收標準 |
| [評估報告](backend/eval/results.md) | 檢索與引文的實測結果 |

## 授權

MIT License — Copyright (c) 2026 Cosmo Chang，詳見 [LICENSE](LICENSE)。
