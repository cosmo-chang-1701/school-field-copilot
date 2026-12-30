## 11. HTTP API 契約

### 錯誤格式
所有錯誤回應皆為 `{"error_code": str, "message": str}`。

| 狀態 | `error_code` | 情境 |
| :-- | :-- | :-- |
| 403 | `INVALID_ROLE` | `X-Demo-Role` 不是 `teacher`、`admin`、`manager`（完全相符；未帶視為 `teacher`） |
| 403 | `FORBIDDEN` | 角色無權執行 |
| 403 | `CROSS_SITE` | `/api` 的寫入請求（GET、HEAD、OPTIONS 以外的方法）來自其他來源（判斷規則見下） |
| 421 | `HOST_NOT_ALLOWED` | 任何路徑（含 `/healthz`、`/docs`）的 `Host` 缺少或不在允許清單（重複的 `Host` 由 uvicorn 先回 400） |
| 413 | `CONTENT_TOO_LARGE` | `/api` 的請求本體超過 `UPLOAD_MAX_BYTES * 3 + 65536` 位元組（不論有無 `Content-Length`） |
| 422 | `VALIDATION_ERROR` | 請求欄位不符；`message` 只列欄位位置與原因，不回傳輸入內容 |
| 500 | `INTERNAL_ERROR` | 未預期的錯誤；固定訊息，例外內容只記 log |
| 其他 | `HTTP_<status>` | 框架層錯誤（如 404 路徑不存在、405），保留原 headers |

業務錯誤的 `error_code` 見下方端點表。

`Host` 允許清單（防 DNS rebinding，與 `frontend/nginx.conf` 一致）：`localhost`（不分大小寫）、IPv4 位址、方括號 IPv6 位址，埠號可有可無。

`CROSS_SITE` 判斷順序：
1. 帶有 `Sec-Fetch-Site` 時，只接受 `same-origin` 或 `none`。
2. 否則帶有 `Origin` 時，其主機與埠號須與 `Host` 相同（主機不分大小寫；省略的埠號依 `Origin` 的協定視為 80 或 443；埠號限 1 至 5 位數字；`null` 拒絕）。
3. 兩者皆無時放行（非瀏覽器呼叫端）。

`MODEL_UNAVAILABLE`（503）發生於模型載入失敗，或系統忙碌、模型準備中（見 [5.2](05-algorithms.md)）；此時不寫入任何資料，可稍後再試。

### 端點

| 方法與路徑 | 角色 | 請求 | 成功 | 錯誤碼 |
| :-- | :-- | :-- | :-- | :-- |
| GET /healthz | 全部 | — | 200 `{"status":"ok"}` | — |
| GET /api/documents | 全部 | — | 200 `DocumentSummary[]`，依 id | — |
| GET /api/documents/{id} | 全部 | — | 200 `DocumentDetail` | 404 `DOCUMENT_NOT_FOUND` |
| POST /api/documents/upload | admin、manager | multipart：`file`；選填 `title`、`category`、`owner_role`、`doc_version`、`published_date` | 201 `DocumentSummary` | 400 `UNSUPPORTED_FILE_TYPE`、`EMPTY_CONTENT`、`INVALID_ENCODING`、`BINARY_CONTENT`、`INVALID_TITLE`、`INVALID_FIELD`；409 `DOCUMENT_TITLE_EXISTS`、`KNOWLEDGE_BASE_FULL`；413 `CONTENT_TOO_LARGE`、`TOO_MANY_CHUNKS` |
| POST /api/documents/paste | admin、manager | `DocumentPaste` | 201 `DocumentSummary` | 400 `EMPTY_CONTENT`、`BINARY_CONTENT`、`INVALID_TITLE`、`INVALID_FIELD`；409 `DOCUMENT_TITLE_EXISTS`、`KNOWLEDGE_BASE_FULL`；413 `CONTENT_TOO_LARGE`、`TOO_MANY_CHUNKS` |
| PATCH /api/documents/{id}/status | admin、manager | `DocumentStatusUpdate` | 200 `DocumentSummary` | 404 `DOCUMENT_NOT_FOUND`；409 `KNOWLEDGE_BASE_FULL` |
| GET /api/glossary | 全部 | — | 200 `GlossaryTerm[]`，依 id | — |
| POST /api/questions | 全部 | `QuestionRequest` | 200 `AnswerResult`（拒答也是 200） | 400 `EMPTY_QUERY`；503 `MODEL_UNAVAILABLE` |
| POST /api/questions/{id}/feedback | 全部 | `FeedbackRequest` | 201 `FeedbackResult` | 404 `QUESTION_NOT_FOUND`；409 `FEEDBACK_EXISTS` |
| GET /api/unanswered | 全部 | query `status: UnansweredStatus`（選填，其他值 422） | 200 `UnansweredQuestion[]`，`open` 在前，再依 `ask_count`、`updated_at`、`id` 遞減 | — |
| PATCH /api/unanswered/{id} | admin、manager | `UnansweredClose` | 200 `UnansweredQuestion` | 404 `UNANSWERED_NOT_FOUND`、`DOCUMENT_NOT_FOUND`；409 `UNANSWERED_ALREADY_CLOSED` |
| POST /api/drafts | 全部 | `DraftCreate` | 201 `DraftDetail` | 503 `MODEL_UNAVAILABLE` |
| GET /api/drafts | 全部 | query `status: DraftStatus`（選填，其他值 422） | 200 `DraftSummary[]`，新到舊 | — |
| GET /api/drafts/{id} | 全部 | — | 200 `DraftDetail` | 404 `DRAFT_NOT_FOUND` |
| PUT /api/drafts/{id} | 全部 | `DraftUpdate` | 200 `DraftDetail` | 404 `DRAFT_NOT_FOUND`；409 `DRAFT_NOT_EDITABLE` |
| POST /api/drafts/{id}/submit | 全部 | — | 200 `DraftDetail` | 404 `DRAFT_NOT_FOUND`；409 `INVALID_TRANSITION` |
| POST /api/drafts/{id}/confirm | 全部 | `ReleaseRequest` | 200 `DraftDetail` | 404 `DRAFT_NOT_FOUND`；409 `INVALID_TRANSITION`、`DRAFT_REQUIRES_APPROVAL`、`DRAFT_CHANGED` |
| POST /api/drafts/{id}/approve | manager | `ReviewRequest` | 200 `DraftDetail` | 404 `DRAFT_NOT_FOUND`；409 `INVALID_TRANSITION`、`DRAFT_CHANGED` |
| POST /api/drafts/{id}/reject | manager | `ReviewRequest` | 200 `DraftDetail` | 400 `REJECT_NOTE_REQUIRED`；404 `DRAFT_NOT_FOUND`；409 `INVALID_TRANSITION`、`DRAFT_CHANGED` |
| POST /api/drafts/{id}/export | 全部 | `ExportRequest` | 200 `ExportResult` | 404 `DRAFT_NOT_FOUND`；409 `DRAFT_NOT_APPROVED`、`EXPORT_EMPTY` |
| GET /api/metrics | 全部 | query `include_seed`（預設 `true`） | 200 `MetricsResponse` | — |

放行與退回（confirm、approve、reject）的共同規則：
- 請求本體與其中的 `content_version` 必填，缺少時回 422 `VALIDATION_ERROR`。值取自呼叫端看過的 `DraftDetail.content_version`。
- MCP 代理建立的草稿呼叫 confirm 一律回 409 `DRAFT_REQUIRES_APPROVAL`（與高風險草稿同一判斷層，先於狀態與版本）。
- 版本與目前的標題、內文不符時回 409 `DRAFT_CHANGED`，狀態與稽核不變。
- 判斷順序：`DRAFT_NOT_FOUND` → 風險與狀態（`DRAFT_REQUIRES_APPROVAL`、`INVALID_TRANSITION`）→ `DRAFT_CHANGED` → `REJECT_NOTE_REQUIRED`。

匯出（export）：MCP 代理建立的草稿沒有主管核准的稽核紀錄時（含舊資料的 `self_confirmed` 與 `exported`），回 409 `DRAFT_NOT_APPROVED`。

匯出 `parent_notice`，或 `input_payload.audience` 含「家長」的草稿時，`ExportResult.content`（兩種格式）不含系統附加的參考依據，規則見第 5.4 節；`DraftDetail.content` 與 `content_version` 不受影響。移除後內容為空時回 409 `EXPORT_EMPTY`，不寫入任何資料。

回饋與匯出產生的事件，`is_seed` 沿用來源提問或草稿。

上傳與貼上的共同限制：
- `category`、`owner_role`、`doc_version` 各限 100 字，超過回 422 `VALIDATION_ERROR`。
- `title` 為空白、超過 200 字或含控制字元時回 400 `INVALID_TITLE`。
- `category`、`owner_role`、`doc_version` 含控制字元（含 tab 與換行）時回 400 `INVALID_FIELD`。

### 欄位
名稱與型別即契約，定義於 `backend/app/models.py`。

#### 列舉型別

| 名稱 | 值 |
| :-- | :-- |
| `Role` | `teacher`、`admin`、`manager` |
| `DocumentStatus` | `active`、`needs_update`、`archived` |
| `UnansweredStatus` | `open`、`resolved`、`dismissed` |
| `Rating` | `helpful`、`unhelpful`、`needs_human` |
| `SavedMinutes` | `5`、`10`、`15`、`30` |
| `DraftType` | `parent_notice`、`activity_record`、`weekly_summary` |
| `RiskLevel` | `high`、`low` |
| `DraftStatus` | `draft`、`pending_review`、`approved`、`rejected`、`self_confirmed`、`exported` |

#### 結構

```text
ErrorResponse: error_code: str; message: str

DocumentSummary: id: int; title, category, doc_version, published_date, owner_role: str;
    status: DocumentStatus; is_seed: bool; needs_update: bool; created_at, updated_at: str
DocumentDetail(DocumentSummary): content: str
DocumentPaste: title: str; content: str; category, owner_role, doc_version: str | None = None (max 100);
    published_date: date | None = None
DocumentStatusUpdate: status: DocumentStatus
GlossaryTerm: id: int; source_term, target_term: str; note: str | None

QuestionRequest: query: str (max_length=QUERY_MAX_CHARS，預設 500)
Citation: id: str; chunk_id, document_id: int; document_title, section_path, quote: str
AnswerSentence: text: str; citation_ids: list[str]
AnswerResult: question_id: int | None; query: str; refused: bool;
    confidence: "high" | "medium" | "low"; message: str; sentences: AnswerSentence[];
    citations: Citation[]; top_score: float
FeedbackRequest: rating: Rating; saved_minutes: SavedMinutes | None = None
    （rating 不是 helpful 卻帶 saved_minutes → 422）
FeedbackResult: question_id: int; rating: Rating; saved_minutes: int | None
UnansweredQuestion: id, question_id: int; query: str; ask_count: int; status: UnansweredStatus;
    resolution_note: str | None; linked_document_id: int | None; linked_document_title: str | None;
    is_seed: bool; created_at, updated_at: str
UnansweredClose: status: "resolved" | "dismissed"; resolution_note: str | None = None (max 1000);
    linked_document_id: int | None = None (1 至 2^63-1)

DraftCreate: draft_type: DraftType; title: str (1–120); date, location, audience, contact: str = "" (max 200);
    points: list[str] (1–20 項，每項 1–500 字)
DraftUpdate: title: str (1–120); content: str (1–20000)
ReleaseRequest: content_version: str（必填）
ReviewRequest(ReleaseRequest): note: str = "" (max 1000)
GlossaryReplacement: from: str（Python 屬性名稱 from_term）; to: str; count: int
SourceDocument: id: int; title: str
AuditEntry: action, actor_role: str; note: str | None; created_at: str
DraftSummary: id: int; title: str; draft_type: DraftType; risk_level: RiskLevel; status: DraftStatus;
    created_by_role: str; is_seed: bool; created_at, updated_at: str
DraftDetail(DraftSummary): content: str; content_version: str（標題與內文的 SHA-256）; input_payload: object;
    source_documents: SourceDocument[]; glossary_replacements: GlossaryReplacement[];
    audit_log: AuditEntry[]
ExportRequest: format: "md" | "line"; saved_minutes: SavedMinutes = 15
ExportResult: draft_id: int; format: "md" | "line"; filename: str | None; content: str; status: DraftStatus
    （format="line" 時 filename 為 null）

MetricsResponse: include_seed: bool; generated_at: str; questions_last_7_days: int;
    cited_answer_rate, refusal_rate, draft_approval_rate: float | None;
    open_unanswered: int; saved_minutes: int
```
