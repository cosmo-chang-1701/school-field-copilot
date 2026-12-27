"""資料結構定義。

職責：定義 API 與服務層使用的 Pydantic schemas。
規格章節：第 3、5 節
實作里程碑：M1（問答結果：引文、答案句、回答）、M2（API 請求與回應、草稿、回饋等其餘結構）
"""

from datetime import date as Date
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import config

Role = Literal["teacher", "admin", "manager"]
DocumentStatus = Literal["active", "needs_update", "archived"]
UnansweredStatus = Literal["open", "resolved", "dismissed"]
Rating = Literal["helpful", "unhelpful", "needs_human"]
SavedMinutes = Literal[5, 10, 15, 30]
DraftType = Literal["parent_notice", "activity_record", "weekly_summary"]
RiskLevel = Literal["high", "low"]
DraftStatus = Literal[
    "draft", "pending_review", "approved", "rejected", "self_confirmed", "exported"
]


class Citation(BaseModel):
    """一則引文：quote 為指定分塊的逐字片段。"""

    id: str
    chunk_id: int
    document_id: int
    document_title: str
    section_path: str
    quote: str


class AnswerSentence(BaseModel):
    """一句答案與其引用的引文 id。"""

    text: str
    citation_ids: list[str]


class AnswerResult(BaseModel):
    """一次提問的回答或拒答結果。"""

    question_id: int | None
    query: str
    refused: bool
    confidence: Literal["high", "medium", "low"]
    message: str
    sentences: list[AnswerSentence]
    citations: list[Citation]
    top_score: float


class ErrorResponse(BaseModel):
    """統一的錯誤回應。"""

    error_code: str
    message: str


class DocumentSummary(BaseModel):
    """知識庫文件摘要。"""

    id: int
    title: str
    category: str
    doc_version: str
    published_date: str
    owner_role: str
    status: DocumentStatus
    is_seed: bool
    needs_update: bool
    created_at: str
    updated_at: str


class DocumentDetail(DocumentSummary):
    """含內文的知識庫文件。"""

    content: str


class ChunkDetail(BaseModel):
    """一個分塊的原文與所屬文件資訊。"""

    chunk_id: int
    content: str
    section_path: str
    document_id: int
    document_title: str
    doc_version: str
    published_date: str
    owner_role: str
    status: DocumentStatus
    needs_update: bool


class DocumentPaste(BaseModel):
    """貼上純文字入庫的請求。"""

    title: str
    content: str
    category: str | None = Field(default=None, max_length=100)
    owner_role: str | None = Field(default=None, max_length=100)
    doc_version: str | None = Field(default=None, max_length=100)
    published_date: Date | None = None


class DocumentStatusUpdate(BaseModel):
    """變更文件狀態的請求。"""

    status: DocumentStatus


class GlossaryTerm(BaseModel):
    """一組對照詞。"""

    id: int
    source_term: str
    target_term: str
    note: str | None


class QuestionRequest(BaseModel):
    """提問請求。"""

    query: str = Field(max_length=config.QUERY_MAX_CHARS)


class FeedbackRequest(BaseModel):
    """回饋請求；只有 helpful 可附帶自評省時。"""

    rating: Rating
    saved_minutes: SavedMinutes | None = None

    @model_validator(mode="after")
    def _saved_minutes_requires_helpful(self) -> Self:
        """非 helpful 的回饋不得帶 saved_minutes。"""
        if self.rating != "helpful" and self.saved_minutes is not None:
            raise ValueError("只有 helpful 回饋可以填寫 saved_minutes")
        return self


class FeedbackResult(BaseModel):
    """已記錄的回饋。"""

    question_id: int
    rating: Rating
    saved_minutes: int | None


class UnansweredQuestion(BaseModel):
    """一筆未解問題。"""

    id: int
    question_id: int
    query: str
    ask_count: int
    status: UnansweredStatus
    resolution_note: str | None
    linked_document_id: int | None
    linked_document_title: str | None
    is_seed: bool
    created_at: str
    updated_at: str


class UnansweredClose(BaseModel):
    """結案未解問題的請求。"""

    status: Literal["resolved", "dismissed"]
    resolution_note: str | None = Field(default=None, max_length=1000)
    linked_document_id: int | None = Field(default=None, ge=1, le=2**63 - 1)


class DraftCreate(BaseModel):
    """建立草稿的結構化欄位。"""

    draft_type: DraftType
    title: str = Field(min_length=1, max_length=120)
    date: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    audience: str = Field(default="", max_length=200)
    contact: str = Field(default="", max_length=200)
    points: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        min_length=1, max_length=20
    )


class DraftUpdate(BaseModel):
    """編輯草稿的請求。"""

    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=20000)


class ReleaseRequest(BaseModel):
    """放行動作的請求：呼叫端看過的草稿版本。"""

    content_version: str


class ReviewRequest(ReleaseRequest):
    """核准或退回的版本與備註。"""

    note: str = Field(default="", max_length=1000)


class GlossaryReplacement(BaseModel):
    """一組術語替換紀錄；JSON 欄位名稱為 from、to、count。"""

    model_config = ConfigDict(
        validate_by_name=True, validate_by_alias=True, serialize_by_alias=True
    )

    from_term: str = Field(alias="from")
    to: str
    count: int


class SourceDocument(BaseModel):
    """草稿引用的文件。"""

    id: int
    title: str


class AuditEntry(BaseModel):
    """一筆稽核紀錄。"""

    action: str
    actor_role: str
    note: str | None
    created_at: str


class DraftSummary(BaseModel):
    """草稿摘要。"""

    id: int
    title: str
    draft_type: DraftType
    risk_level: RiskLevel
    status: DraftStatus
    created_by_role: str
    is_seed: bool
    created_at: str
    updated_at: str


class DraftDetail(DraftSummary):
    """草稿完整內容。"""

    content: str
    content_version: str
    input_payload: dict[str, Any]
    source_documents: list[SourceDocument]
    glossary_replacements: list[GlossaryReplacement]
    audit_log: list[AuditEntry]


class ExportRequest(BaseModel):
    """匯出草稿的請求。"""

    format: Literal["md", "line"]
    saved_minutes: SavedMinutes = Field(
        default_factory=lambda: config.EXPORT_DEFAULT_SAVED_MINUTES
    )


class ExportResult(BaseModel):
    """匯出結果。"""

    draft_id: int
    format: Literal["md", "line"]
    filename: str | None
    content: str
    status: DraftStatus


class MetricsResponse(BaseModel):
    """看板指標；分母為 0 的比率為 None。"""

    include_seed: bool
    generated_at: str
    questions_last_7_days: int
    cited_answer_rate: float | None
    refusal_rate: float | None
    draft_approval_rate: float | None
    open_unanswered: int
    saved_minutes: int


class Passage(BaseModel):
    """一個達到檢索門檻的段落。"""

    chunk_id: int
    document_id: int
    document_title: str
    section_path: str
    content: str
    score: float


class SearchResult(BaseModel):
    """知識搜尋結果；沒有達門檻的段落時 found 為 False。"""

    found: bool
    message: str
    passages: list[Passage]


class UnansweredList(BaseModel):
    """未解問題清單。"""

    items: list[UnansweredQuestion]


class DraftReceipt(BaseModel):
    """經 MCP 建立草稿的回執；刻意不含草稿內文。"""

    id: int
    title: str
    draft_type: DraftType
    risk_level: RiskLevel
    status: DraftStatus
    glossary_replacements: list[GlossaryReplacement]
    source_documents: list[SourceDocument]
    message: str
