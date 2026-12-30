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
7. `events`：`id`, `event_type`, `role`, `payload_json`, `is_seed`, `created_at`（`is_seed` 沿用事件的來源提問或草稿）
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
