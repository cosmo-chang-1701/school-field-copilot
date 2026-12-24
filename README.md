# 校園現場陪跑助理 Field Copilot

給學校教師與行政人員的校園知識查詢與文書草稿助理。

本專案是開源 demo：情境中的學校為虛構，所有內容皆為合成資料。

## 目前進度

M1 已完成，M2–M4 未開始。M1 包含資料層、種子資料、檢索、抽取式問答（引文校驗與拒答）與評估，目前只能透過程式與指令使用；HTTP API 仍只有 `/healthz` 健康檢查，前端只有頁面導覽與占位內容。

已知限制：口語問法仍常被拒答，作答的內容也不一定包含回答問題所需的關鍵段落；驗收為第四次嘗試才通過（見 [評估報告](backend/eval/results.md)）。

完整規劃見 [規格文件](docs/field-copilot-spec.md)。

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

## 前端

需要 Node.js `^20.19.0` 或 `>=22.12.0`。

```bash
cd frontend
npm install          # 安裝
npm run dev          # 開發伺服器
npx tsc --noEmit     # 型別檢查
npm run build        # 正式建置
```

## 授權

[MIT License](LICENSE)
