## 2. 技術棧與專案架構

| 層級 | 技術規格 |
|---|---|
| 前端 | React + Vite + TypeScript；頁面層級狀態管理（不引入 Redux/Zustand 等大型狀態庫） |
| 後端 | Python 3.12 + FastAPI + Pydantic + uvicorn |
| 資料庫 | SQLite（Python 標準函式庫 `sqlite3`，不使用 ORM 遷移框架，以建表 SQL + 冪等 Seed 初始化） |
| MCP Server | Python stdio server，與 FastAPI 共用同一層 `service` 邏輯 |
| 容器部署 | Docker Compose（`web`: Node build → nginx 靜態服務 + `/api` 反代；`api`: FastAPI 內部服務；`mcp`: Compose profile `tools`） |

### 建議目錄結構
```text
school-field-copilot/
├── .claude/
│   └── CLAUDE.md              # AI 開發代理指引
├── docs/
│   ├── SPEC.md                # 規格索引
│   ├── deployment.md          # 部署與設定（操作說明）
│   ├── development.md         # 本機開發（操作說明）
│   ├── limitations.md         # 已知限制
│   └── spec/                  # 規格各章節
├── backend/
│   ├── app/
│   │   ├── config.py          # 集中管理門檻、環境變數、常數
│   │   ├── db.py              # SQLite 連線 (WAL, FK, busy_timeout) 與 schema 初始化
│   │   ├── seed.py            # 冪等種子資料腳本（5份校園文件、術語表、合成 events）
│   │   ├── seed_data.py       # 種子資料內容
│   │   ├── download_model.py  # 預先下載重排序模型
│   │   ├── models.py          # Pydantic schemas
│   │   ├── services/          # 核心業務邏輯（API 與 MCP 共用）
│   │   │   ├── retriever.py   # Retriever Protocol + char n-gram + BM25 混合檢索
│   │   │   ├── reranker.py    # 本機 cross-encoder 重排序
│   │   │   ├── text.py        # 共用文字正規化與 n-gram
│   │   │   ├── qa.py          # 抽取式組裝、引文校驗、拒答、回饋與未解問題
│   │   │   ├── draft.py       # 範本草稿生成、術語替換、狀態機、LINE 純文字轉換
│   │   │   ├── kb.py          # 文件分塊、上傳/貼上入庫、防 XSS 與格式檢查
│   │   │   ├── metrics.py     # 看板即時指標計算
│   │   │   ├── llm.py         # 選配 LLM adapter（預設關閉）
│   │   │   └── errors.py      # 服務層例外類別
│   │   ├── routers/           # FastAPI 路由
│   │   │   ├── deps.py        # 資料庫連線、X-Demo-Role 檢查與跨站請求阻擋
│   │   │   ├── errors.py      # 例外轉為統一錯誤格式
│   │   │   ├── documents.py   # 知識庫文件
│   │   │   ├── glossary.py    # 術語表（唯讀）
│   │   │   ├── questions.py   # 提問與回饋
│   │   │   ├── unanswered.py  # 未解問題
│   │   │   ├── drafts.py      # 文件草稿
│   │   │   └── metrics.py     # 看板指標
│   │   └── main.py            # FastAPI 入口與 /healthz
│   ├── mcp_server/
│   │   ├── server.py          # Python stdio MCP server + 單行 JSON 遙測 log
│   │   └── snapshot.py        # 產生工具契約快照
│   ├── contracts/
│   │   └── tools.snapshot.json
│   ├── eval/
│   │   ├── dataset.json       # 15 題評估集（12 可答 + 3 不可答）
│   │   ├── calibration.json   # 門檻校準集
│   │   ├── hard.json          # 口語化困難題（不設門檻）
│   │   ├── run_eval.py
│   │   └── results.md         # 執行評估後產出的實測報告
│   ├── tests/                 # pytest 測試套件
│   ├── Dockerfile             # api 與 mcp 共用映像
│   ├── .dockerignore
│   └── pyproject.toml         # 後端套件與依賴設定
├── frontend/
│   ├── src/
│   │   ├── pages/             # 總覽、問知識庫、文件草稿、校園導入計畫、知識庫（共 5 頁）
│   │   ├── App.tsx            # 固定標示與頁面導覽
│   │   ├── main.tsx           # React 入口
│   │   ├── styles.css         # 全域樣式
│   │   └── ...
│   ├── Dockerfile             # Node 建置 → 非 root nginx
│   ├── .dockerignore
│   ├── nginx.conf             # 靜態檔、/api 反代、安全標頭
│   ├── index.html             # 前端入口 HTML
│   ├── package.json           # 前端依賴與指令（含 package-lock.json）
│   ├── tsconfig.json          # TypeScript 設定
│   └── vite.config.ts         # Vite 設定
├── docker-compose.yml
├── docker-compose.override.yml.example
├── .env.example               # Compose 設定範例
├── Makefile
├── scripts/
│   └── check_public.py        # 公開檢核
├── README.md
├── LICENSE
├── .gitignore
└── .github/workflows/ci.yml
```
