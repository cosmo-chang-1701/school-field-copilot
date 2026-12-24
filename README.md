# 校園現場陪跑助理 Field Copilot

給學校教師與行政人員的校園知識查詢與文書草稿助理。

本專案是開源 demo：情境中的學校為虛構，所有內容皆為合成資料。

## 目前進度

專案骨架已建立，里程碑 M1–M4 尚未開始。目前後端只有 `/healthz` 健康檢查，前端只有頁面導覽與占位內容。

完整規劃見 [規格文件](docs/field-copilot-spec.md)。

## 後端

需要 Python 3.12 以上。以下指令在專案根目錄執行。

```bash
# 安裝
python3 -m venv .venv
source .venv/bin/activate
pip install -e "backend[dev]"

# 啟動開發伺服器（健康檢查：http://localhost:8000/healthz）
uvicorn app.main:app --app-dir backend --reload --port 8000

# 測試
pytest backend/tests
```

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
