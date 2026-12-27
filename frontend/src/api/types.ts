// HTTP API 的列舉與結構（docs/spec/11-api.md、backend/app/models.py）。欄位維持 snake_case。

export type Role = "teacher" | "admin" | "manager";
export type DocumentStatus = "active" | "needs_update" | "archived";
export type UnansweredStatus = "open" | "resolved" | "dismissed";
export type Rating = "helpful" | "unhelpful" | "needs_human";
export type SavedMinutes = 5 | 10 | 15 | 30;
export type DraftType = "parent_notice" | "activity_record" | "weekly_summary";
export type RiskLevel = "high" | "low";
export type DraftStatus =
  | "draft"
  | "pending_review"
  | "approved"
  | "rejected"
  | "self_confirmed"
  | "exported";

export type ErrorResponse = {
  error_code: string;
  message: string;
};

export type DocumentSummary = {
  id: number;
  title: string;
  category: string;
  doc_version: string;
  published_date: string;
  owner_role: string;
  status: DocumentStatus;
  is_seed: boolean;
  needs_update: boolean;
  created_at: string;
  updated_at: string;
};

export type DocumentDetail = DocumentSummary & {
  content: string;
};

export type DocumentPaste = {
  title: string;
  content: string;
  category?: string | null;
  owner_role?: string | null;
  doc_version?: string | null;
  published_date?: string | null;
};

export type DocumentStatusUpdate = {
  status: DocumentStatus;
};

export type GlossaryTerm = {
  id: number;
  source_term: string;
  target_term: string;
  note: string | null;
};

export type QuestionRequest = {
  query: string;
};

export type Citation = {
  id: string;
  chunk_id: number;
  document_id: number;
  document_title: string;
  section_path: string;
  quote: string;
};

export type AnswerSentence = {
  text: string;
  citation_ids: string[];
};

export type AnswerResult = {
  question_id: number | null;
  query: string;
  refused: boolean;
  confidence: "high" | "medium" | "low";
  message: string;
  sentences: AnswerSentence[];
  citations: Citation[];
  top_score: number;
};

export type FeedbackRequest = {
  rating: Rating;
  saved_minutes?: SavedMinutes | null;
};

export type FeedbackResult = {
  question_id: number;
  rating: Rating;
  saved_minutes: number | null;
};

export type UnansweredQuestion = {
  id: number;
  question_id: number;
  query: string;
  ask_count: number;
  status: UnansweredStatus;
  resolution_note: string | null;
  linked_document_id: number | null;
  linked_document_title: string | null;
  is_seed: boolean;
  created_at: string;
  updated_at: string;
};

export type UnansweredClose = {
  status: "resolved" | "dismissed";
  resolution_note?: string | null;
  linked_document_id?: number | null;
};

export type DraftCreate = {
  draft_type: DraftType;
  title: string;
  date?: string;
  location?: string;
  audience?: string;
  contact?: string;
  points: string[];
};

export type DraftUpdate = {
  title: string;
  content: string;
};

export type ReleaseRequest = {
  content_version: string;
};

export type ReviewRequest = ReleaseRequest & {
  note?: string;
};

export type GlossaryReplacement = {
  from: string;
  to: string;
  count: number;
};

export type SourceDocument = {
  id: number;
  title: string;
};

export type AuditEntry = {
  action: string;
  actor_role: string;
  note: string | null;
  created_at: string;
};

export type DraftSummary = {
  id: number;
  title: string;
  draft_type: DraftType;
  risk_level: RiskLevel;
  status: DraftStatus;
  created_by_role: string;
  is_seed: boolean;
  created_at: string;
  updated_at: string;
};

export type DraftDetail = DraftSummary & {
  content: string;
  content_version: string;
  input_payload: Record<string, unknown>;
  source_documents: SourceDocument[];
  glossary_replacements: GlossaryReplacement[];
  audit_log: AuditEntry[];
};

export type ExportRequest = {
  format: "md" | "line";
  saved_minutes?: SavedMinutes;
};

export type ExportResult = {
  draft_id: number;
  format: "md" | "line";
  filename: string | null;
  content: string;
  status: DraftStatus;
};

export type MetricsResponse = {
  include_seed: boolean;
  generated_at: string;
  questions_last_7_days: number;
  cited_answer_rate: number | null;
  refusal_rate: number | null;
  draft_approval_rate: number | null;
  open_unanswered: number;
  saved_minutes: number;
};
