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
- **可選 LLM Adapter**：透過環境變數開啟（OpenAI-compatible API，timeout 15 秒）。模型只負責挑選原文句子，不撰寫答案；顯示的答案與引文一律取自原文切分出的片段（下稱原句；答案去除行內標記），不使用模型撰寫的文字。原句以 `。！？` 與換行切分，不保證語意完整：句中硬換行，或依賴前面引導句的清單項目（例如「下列行為禁止：」），可能失去「不得」「禁止」等前提而看似相反；抽取式組裝有相同限制。
  - 模型只輸出 `{"citations": [{"chunk_id": 1, "quote": "段落原文"}]}`，依相關性排列；找不到依據時回 `{"citations": []}`。缺 `citations` 或型別錯誤視為格式不符；多餘欄位忽略，模型撰寫的文字不得出現在回答中。
  - 每則引文的 `chunk_id` 須為提供給模型的分塊，且 `quote` 通過下述子字串校驗，否則丟棄。
  - 原句切分與抽取式相同。`NFKC`＋空白正規化後，`quote` 為某原句的子字串、或某原句為 `quote` 的子字串，即選中該原句；只跨到兩句各一部分的 `quote` 不選任何句子。
  - 依模型給的順序輸出（同一 `quote` 涵蓋多句時依原文順序），重複原句（去標點後相同）只留一次，最多 `ANSWER_MAX_SENTENCES` 句；每句原句產生一句答案與一則引文（id 自 `c1` 連號），之後同樣經引文校驗。
  - 連線失敗、逾時或回應格式錯誤時退回抽取式組裝；未選中任何原句則拒答，不退回抽取式。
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
  - 每個提問只收一次回饋；`needs_human` 只記事件。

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
  - 狀態變更與放行動作皆寫入 `audit_log`；匯出／複製寫入 `events`（可帶入 `saved_minutes`，預設 `15`）。同一草稿只有首次匯出計省時。

### 5.5 知識庫上傳與安全防護
- 支援兩種入庫方式：檔案上傳（`.md` / `.txt`）與直接貼上純文字表單。
- 驗證規則：
  - 副檔名白名單（`.md`, `.txt`，不分大小寫）。
  - 大小上限 **1 MB**（超過回 `413`），空內容回 `400`。
  - 強制 UTF-8 解碼（容忍 BOM），含二進位控制字元回 `400`。
  - 同名文件回 `409 Conflict`。
  - 上傳選填欄位預設值：`title` 為去除副檔名的檔名、`category` 為「未分類」、`owner_role` 為「未指定」、`doc_version` 為 `1.0`、`published_date` 為當日（UTC）。
  - 單一文件分塊數上限為 `MAX_CHUNKS_PER_DOCUMENT`；未封存文件的分塊總數不超過 `RERANK_CANDIDATES`。
- **防 XSS**：後端僅存純文字；前端**禁止**使用 `dangerouslySetInnerHTML`，若使用 Markdown 渲染器須關閉 raw HTML（不使用 `rehype-raw`），僅允許 `http:`、`https:`、`mailto:` 協議。
- **待更新文件判定**：`status == 'needs_update'` 或 `published_date` 距今超過 **180 天**。封存文件不列待更新。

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
