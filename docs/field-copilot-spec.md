# SPEC: school-field-copilot (校園現場陪跑助理 Field Copilot)

> **給 AI 開發代理（Claude Code）的執行指引**：本文件為單一事實來源（Single Source of Truth）。實作時須嚴格遵守所有架構約束、安全規範與驗收門檻；未列入實作範圍的功能一律不得自行擴充。

---

## 1. 專案定位與核心約束

- **專案名稱**：`school-field-copilot`（公開 Repo，MIT License）
- **產品定位**：給學校教師與行政人員的校園知識與文書助理。
- **模擬情境**：虛構「山海示範學校」，全部使用合成資料。
- **核心原則**：
  1. **本機優先（Local-First）**：預設路徑必須零外部服務、零 API Key 即可完整運行（不需 API Key；本機重排序模型首次下載後可離線）。
  2. **可查證（Verifiable）**：問答每句必須綁定引文（Citation），且引文必須通過原文子字串與重疊校驗。
  3. **誠實拒答（Honest Refusal）**：檢索分數不足或校驗失敗時，必須明確拒答並自動建立未解問題。
  4. **風險分級的人在迴路（Tiered Human-in-the-Loop）**：對外通知須主管核准、內部紀錄須建立者確認；未放行前 UI 與 API 雙重阻擋匯出／複製；系統不提供自動寄送功能。
  5. **量測驅動（Metric-Driven）**：所有互動寫入 `events`，看板指標即時計算，禁止寫死數據。

### 公開與安全紅線（MUST NOT VIOLATE）
- 全 Repo **禁止**出現真實學校或組織名稱、標誌、真實個資、個人背景或製作動機。
- 僅允許連結以下公開專案：`spec-ops-pipeline`、`nexus-seeker`、`sc-translation-pack`；其餘設計模式僅描述概念，不寫名稱。
- Repo 與 Docker Image **禁止**包含任何密鑰、本機絕對路徑或真實資料庫檔案。
- 每頁介面必須固定標示：`開源 demo｜虛構情境與合成資料`。

---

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
│   └── field-copilot-spec.md  # 本規格文件
├── backend/
│   ├── app/
│   │   ├── config.py          # 集中管理門檻、環境變數、常數
│   │   ├── db.py              # SQLite 連線 (WAL, FK, busy_timeout) 與 schema 初始化
│   │   ├── seed.py            # 冪等種子資料腳本（5份校園文件、術語表、合成 events）
│   │   ├── seed_data.py       # 種子資料內容
│   │   ├── models.py          # Pydantic schemas
│   │   ├── services/          # 核心業務邏輯（API 與 MCP 共用）
│   │   │   ├── retriever.py   # Retriever Protocol + char n-gram + BM25 混合檢索
│   │   │   ├── reranker.py    # 本機 cross-encoder 重排序
│   │   │   ├── text.py        # 共用文字正規化與 n-gram
│   │   │   ├── qa.py          # 抽取式組裝、選配 LLM adapter、引文校驗、拒答邏輯
│   │   │   ├── draft.py       # 範本草稿生成、術語替換、狀態機、LINE 純文字轉換
│   │   │   ├── kb.py          # 文件分塊、上傳/貼上入庫、防 XSS 與格式檢查
│   │   │   └── metrics.py     # 看板即時指標計算
│   │   ├── routers/           # FastAPI 路由
│   │   └── main.py            # FastAPI 入口與 /healthz
│   ├── mcp_server/
│   │   └── server.py          # Python stdio MCP server + 單行 JSON 遙測 log
│   ├── contracts/
│   │   └── tools.snapshot.json
│   ├── eval/
│   │   ├── dataset.json       # 15 題評估集（12 可答 + 3 不可答）
│   │   ├── calibration.json   # 門檻校準集
│   │   ├── hard.json          # 口語化困難題（不設門檻）
│   │   ├── run_eval.py
│   │   └── results.md         # 執行評估後產出的實測報告
│   ├── tests/                 # pytest 測試套件
│   └── pyproject.toml         # 後端套件與依賴設定
├── frontend/
│   ├── src/
│   │   ├── pages/             # 總覽、問知識庫、文件草稿、校園導入計畫、知識庫（共 5 頁）
│   │   ├── App.tsx            # 固定標示與頁面導覽
│   │   ├── main.tsx           # React 入口
│   │   ├── styles.css         # 全域樣式
│   │   └── ...
│   ├── nginx.conf
│   ├── index.html             # 前端入口 HTML
│   ├── package.json           # 前端依賴與指令（含 package-lock.json）
│   ├── tsconfig.json          # TypeScript 設定
│   └── vite.config.ts         # Vite 設定
├── docker-compose.yml
├── docker-compose.override.yml.example
├── Makefile
├── README.md
├── LICENSE
├── .gitignore
└── .github/workflows/ci.yml
```

---

## 3. 資料層規格（SQLite）

### 連線初始化（強制）
每次建立 SQLite 連線時必須執行，避免 `api` 與 `mcp` 並發鎖死：
```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
```

### 資料表實體（8 張表）
1. `documents`：`id`, `title`, `category`, `doc_version`, `published_date`, `owner_role`, `content`, `status` (`active` | `needs_update` | `archived`), `is_seed`, `created_at`, `updated_at`
2. `chunks`：`id`, `document_id` (FK), `section_path`, `chunk_index`, `content`, `char_count`
3. `questions`：`id`, `query`, `confidence` (`high` | `medium` | `low`), `refused` (BOOL), `answer_json`, `citations_json`, `role`, `is_seed`, `created_at`
4. `unanswered_questions`：`id`, `question_id` (FK), `query`, `normalized_query`, `ask_count`, `status` (`open` | `resolved` | `dismissed`), `resolution_note`, `linked_document_id`, `created_at`, `updated_at`（不設 `is_seed`；是否為合成資料由 `question_id` → `questions.is_seed` 推得）
5. `drafts`：`id`, `title`, `draft_type` (`parent_notice` | `activity_record` | `weekly_summary`), `risk_level` (`high` | `low`), `input_payload_json`, `content`, `source_document_ids_json`, `glossary_replacements_json`, `status` (`draft` | `pending_review` | `approved` | `rejected` | `self_confirmed` | `exported`), `created_by_role`, `is_seed`, `created_at`, `updated_at`
6. `audit_log`：`id`, `entity_type`, `entity_id`, `action`, `actor_role`, `note`, `created_at`
7. `events`：`id`, `event_type`, `role`, `payload_json`, `is_seed`, `created_at`
8. `glossary`：`id`, `source_term`, `target_term`, `note`

### 種子資料（冪等 Seed）
- **5 份虛構校園文件**（含章節標題、日期、負責處室／角色）：
  1. 校外教學申請 SOP
  2. 計畫與活動經費核銷注意事項
  3. 家長通知撰寫範本
  4. 教師請假與調代課規則
  5. 會議紀錄格式與追蹤方式
  - *注意*：其中至少 1 份文件的 `published_date` 須設為距今超過 **180 天**，確保啟動時「待更新文件」清單有資料可演示。
- **術語表**：至少 10 組校園常用對照詞（例如統一處室名稱、學生與家長稱謂、行政流程用詞）。
- **合成指標資料**：預置 `is_seed = 1` 的 `events`、`questions`、`drafts`、`unanswered_questions`。

---

## 4. 權限控制（RBAC）

- 前端提供角色切換下拉選單，所有 API 請求於 Header 帶入 `X-Demo-Role: teacher | admin | manager`（缺省視為 `teacher`）。
- 角色對應校園職能：`teacher`（教師）、`admin`（行政人員）、`manager`（處室主任／主管）。
- 後端依 `X-Demo-Role` 執行權限驗證，未授權一律回傳 `403 Forbidden`。

| 操作 | `teacher` | `admin` | `manager` |
|---|:---:|:---:|:---:|
| 提問、提交回饋 | ✓ | ✓ | ✓ |
| 建立草稿、編輯 `draft`/`rejected`、送審 | ✓ | ✓ | ✓ |
| 低風險草稿自評確認 (`self_confirmed`) | ✓ | ✓ | ✓ |
| 高風險草稿核准／退回 (`approved`/`rejected`) | ✗ | ✗ | ✓ |
| 匯出 `.md`／複製 LINE 純文字 | ✓ | ✓ | ✓ |
| 上傳／貼上文件、標記文件狀態 | ✗ | ✓ | ✓ |
| 結案未解問題 (`unanswered_questions`) | ✗ | ✓ | ✓ |
| 檢視看板與校園導入計畫頁 | ✓ | ✓ | ✓ |

---

## 5. 核心演算法與業務邏輯

### 5.1 文件分塊（Chunking）
- `.md`：依標題層級（`#`、`##`、`###`）切分，保留 `文件標題 > 章節路徑` 作為 `section_path`。
- `.txt` 或純文字貼上：依雙換行（`\n\n`）切分。
- 單一 chunk 超過 **450 字（中文字元）** 時，依句號／換行做滑動切分，overlap 設為 **60 字**。

### 5.2 檢索（Retrieval）
- 定義 `Retriever` Protocol（便於未來替換實作）。
- 預設實作為本機兩段式檢索，不需 API Key；本機重排序模型首次下載後可離線：
  1. **字面檢索**：中文 char n-gram（1-gram / 2-gram / 3-gram）+ BM25 混合評分，取出所有字面分數大於 0 的段落作為候選（上限 `RERANK_CANDIDATES`，預設值不小於語料分塊總數）。
  2. **重排序**：本機 cross-encoder（`BAAI/bge-reranker-base`，MIT）重新評分排序，段落分數為 `sigmoid(logit)`。
- 門檻集中定義於 `config.py`（可由環境變數覆寫）：`RETRIEVAL_MIN_SCORE`、`RETRIEVAL_HIGH_SCORE`，由校準集 `eval/calibration.json` 以固定公式決定（`run_eval.py --calibrate`）：
  - `MIN = sigmoid(logit(u) + 0.5)`，`u` 為校準集不可答題的最高 Top-1 分數。
  - `HIGH` 取校準集可答題 Top-1 中位數與 `MIN + 0.001` 的較大者。

### 5.3 問答與引文校驗（QA & Citation Verification）
- **預設模式**：抽取式組裝，僅使用檢索命中的原文片段，每句綁定 `citation_ids`。
- **可選 LLM Adapter**：透過環境變數開啟（OpenAI-compatible API，timeout 15 秒）；輸出必須經過相同的引文校驗，失敗或逾時則退回抽取式組裝或拒答。
- **引文校驗規則（每句執行）**：
  1. **子字串校驗**：對 `quote` 與目標 `chunk.content` 執行 Unicode `NFKC` 正規化並將連續空白壓縮為單一空格；`quote in normalized_chunk` 必須為 `True`，且 `len(quote) >= 6`。
  2. **4-gram 重疊檢查**：比對「答案句 (`sentence.text`)」與「該句綁定之 `quote` 聯集」（去除標點符號後），計算答案句字元 4-gram 在 quote 4-gram 中的覆蓋率，須 `>= 0.25`。
  3. **短句例外**：去除標點後答案句長度 `< 4` 字時，改檢核完整子字串是否存於 `quote`，不通過則濾除。
- **部分失敗與拒答**：
  - 採「逐句過濾，全滅拒答」。
  - 若檢索 Top-1 低於 `RETRIEVAL_MIN_SCORE`，或校驗後有效句子數為 `0`：回傳 `refused: true`、`confidence: "low"`，明確告知找不到依據，並寫入（或累加 `ask_count` 至）`unanswered_questions`。
- **回饋與自評省時**：
  - 回饋選項：`helpful` | `unhelpful` | `needs_human`。
  - 點選 `helpful` 時可附帶 `saved_minutes`（選項 `5 / 10 / 15 / 30`，預設 `5`），寫入 `events`。

### 5.4 文件草稿、術語替換與狀態機
- **三種草稿與風險分級**：
  - `parent_notice`（家長通知）→ `risk_level: "high"`（強制主管核准）
  - `activity_record`（活動紀錄）→ `risk_level: "low"`（可自評確認或送審）
  - `weekly_summary`（週報摘要）→ `risk_level: "low"`（可自評確認或送審）
- **雙模式生成**：
  - 預設（無 LLM）：依草稿類型接收結構化欄位（標題、日期、地點、對象、要點清單、聯絡人等），結合檢索到的 SOP／範本 chunk 填入骨架，列出引用文件。
  - 可選（開啟 LLM）：潤飾為自然流暢草稿，逾時或失敗自動退回範本模式。
- **術語替換**：
  - 依 `source_term` 長度由長到短排序，編譯為**單一正則表達式（single-pass alternation）**執行一次掃描替換，杜絕二次嵌套替換。
  - 記錄並回傳 `[{ "from": "...", "to": "...", "count": N }]`。
- **狀態轉換規則**：
  - 高風險：`draft` → `pending_review` → `approved` | `rejected` → `exported`
  - 低風險：`draft` → `self_confirmed` → `exported`（亦允許走 `pending_review`）
  - `rejected` 必須填寫退回備註；允許退回者／建立者修改後轉回 `draft` 或直接重新 `pending_review`。
  - **鎖定防呆**：進入 `approved`、`self_confirmed`、`exported` 後禁止編輯內容。
  - **匯出閘門**：非 `approved` / `self_confirmed` / `exported` 狀態呼叫匯出或複製 API，一律回傳 `409 Conflict`（`{"error_code": "DRAFT_NOT_APPROVED"}`）。
  - **匯出格式**：
    1. 下載 `.md` 檔案。
    2. 一鍵複製 LINE 純文字（後端或共用函式移除 `#`、`**`、連結語法等 Markdown 標記，轉為適合手機閱讀的純文字分段）。
  - 狀態變更與放行動作皆寫入 `audit_log`；匯出／複製寫入 `events`（可帶入 `saved_minutes`，預設 `15`）。

### 5.5 知識庫上傳與安全防護
- 支援兩種入庫方式：檔案上傳（`.md` / `.txt`）與直接貼上純文字表單。
- 驗證規則：
  - 副檔名白名單（`.md`, `.txt`，不分大小寫）。
  - 大小上限 **1 MB**（超過回 `413`），空內容回 `400`。
  - 強制 UTF-8 解碼（容忍 BOM），含二進位控制字元回 `400`。
  - 同名文件回 `409 Conflict`。
- **防 XSS**：後端僅存純文字；前端**禁止**使用 `dangerouslySetInnerHTML`，若使用 Markdown 渲染器須關閉 raw HTML（不使用 `rehype-raw`），僅允許 `http:`、`https:`、`mailto:` 協議。
- **待更新文件判定**：`status == 'needs_update'` 或 `published_date` 距今超過 **180 天**。

### 5.6 看板即時指標公式
| 指標 | 計算公式 |
|---|---|
| 本週提問數 | 過去 7 日 `COUNT(questions)` |
| 有引文回答率 | 有效引文數 `>= 1` 的提問數 / 總提問數（分母 0 顯示 `—`） |
| 拒答率 | `refused = 1` 提問數 / 總提問數（分母 0 顯示 `—`） |
| 草稿核准率 | `COUNT(status IN ('approved','self_confirmed','exported')) / COUNT(status IN ('approved','self_confirmed','exported','rejected'))` |
| 未解問題數 | `COUNT(unanswered_questions WHERE status = 'open')` |
| 自評省時（分鐘） | `SUM(events.payload.saved_minutes)` |

- 看板須標示「含合成 demo 數據」，並提供切換開關「僅看本次操作數據」（過濾 `is_seed = 0`）。

---

## 6. MCP Server 規格

- 傳輸方式：Python `stdio` server，共用後端 `services`。
- 暴露工具（僅此 4 項，**禁止**暴露核准、匯出、刪除工具）：
  1. `search_knowledge`（`readOnlyHint: true`）
  2. `get_citation`（`readOnlyHint: true`）
  3. `list_unanswered`（`readOnlyHint: true`）
  4. `create_draft`（`readOnlyHint: false`, `destructiveHint: false`）— 建立的草稿狀態固定為 `pending_review`，`created_by_role = "mcp_agent"`，套用術語替換並寫入 `audit_log`。
- 契約快照：產出 `backend/contracts/tools.snapshot.json` 並撰寫契約測試，工具 Schema 變更時測試必須失敗。
- 遙測 Log：每次呼叫輸出單行 JSON 至 stderr/log：`{"tool": "...", "latency_ms": 12.3, "success": true}`，**禁止**記錄使用者輸入全文。

---

## 7. 前端與視覺規格

- **5 個頁面**：總覽看板、問知識庫、文件草稿、校園導入計畫（PoC）、知識庫管理（含唯讀術語表與未解問題處理）。
- **視覺風格**：紙感底色（如 `#F8F6F1`）、深綠主色 + 墨色文字、大字級、高對比；**禁止**使用漸層、玻璃擬態（glassmorphism）與機器人圖示。
- **響應式與無障礙**：手機寬度可用；所有狀態標籤必須附帶文字，不可僅靠顏色區分。
- **預置範例**：問知識庫頁面須提供可直接點選的範例問題（至少 1 題可答、1 題不可答）。
- **校園導入計畫（PoC）頁**：具體呈現校園行政觀察、待驗證假設、最小試辦範圍、成功指標、停損／擴大決策點（須含具體數字，無空話）。

---

## 8. 明確排除（Out of Scope）

以下功能**不得**實作，僅在文件或介面註記：
- 多語系（僅繁體中文）、即時串流回答（SSE/WebSocket）
- 學生學習診斷、評量或輔導建議
- 自動寄送 Email / LINE / 簡訊
- SSO、真實帳號密碼系統、多校／多組織權限
- 向量資料庫（Qdrant）與 Embedding（Ollama）：仍不建立向量資料庫與 embedding 索引；§5.2 的本機重排序模型不在排除之列
- `.docx` / `.pdf` 自動解析、雲端硬碟 / 校務系統外部串接
- 文件版本控管、多人協作編輯、術語表 CRUD 編輯
- MCP HTTP/SSE 遠端傳輸、雲端 K8s 部署、公開 Docker Registry 發布

---

## 9. Docker 與 CI 規格

- `docker compose up --build` 一條指令啟動（免本機 Python/Node）。
- `web` 服務對外預設 Port `8080`（可由 `.env` 的 `WEB_PORT` 覆寫），等待 `api` 的 `GET /healthz` 通過後啟動。
- SQLite 掛載於 named volume `app-data`，重建容器資料不遺失。
- 容器以非 root 使用者運行；`.dockerignore` 排除 `.env`、`node_modules`、`*.db`、建置產物。
- `mcp` 服務使用 profile：`docker compose --profile tools run --rm mcp`。
- GitHub Actions CI（`.github/workflows/ci.yml`）：執行後端 `pytest` + 前端 `tsc --noEmit && npm run build` + `docker compose build`。

---

## 10. 實作里程碑與驗收定義（DoD）

### M1：資料層 + 檢索 + 種子資料 + 評估
- 完成 `db.py`、`seed.py`、`retriever.py`、`reranker.py`、`qa.py`（抽取式組裝、引文校驗、拒答與未解問題）、`eval/run_eval.py`。
- **驗收**：評估集 15 題執行通過並產出 `eval/results.md`，滿足 `Recall@3 >= 0.85`、引文有效率 `100%`、拒答正確率 `3/3`。可答題作答率只報告，不設門檻。

### M2：後端 API + 核心測試
- 完成所有 FastAPI 路由與服務層（問答服務剩選配 LLM adapter 與回饋）。
- **驗收**：`pytest` 全過，涵蓋：引文校驗（含短句與 mock 幻覺拒答）、RBAC `403`、草稿風險分級與未放行 `409`、術語單次最長優先替換、上傳大小／UTF-8／重複檔名檢查、看板即時計算。

### M3：前端五頁
- 完成 React + Vite + TS 介面，對接後端 API。
- **驗收**：`typecheck` 與 `production build` 通過；無 `dangerouslySetInnerHTML`；無 LLM Key 下可走完「提問 → 引文展開 → 草稿（含術語替換）→ 核准／確認 → 下載 `.md` 與複製 LINE 純文字 → 看板更新」全流程。

### M4：MCP + Docker + CI + 公開檢核
- 完成 `mcp_server`、契約測試、Docker Compose、Makefile、README 與 CI。
- **驗收**：
  - `docker compose up --build` 正常啟動且重建後資料留存。
  - MCP 4 工具與 `tools.snapshot.json` 契約測試通過。
  - 全 Repo 關鍵字搜尋確認無密鑰、無真實學校或組織名與個資。