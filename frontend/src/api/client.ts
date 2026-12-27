import type {
  AnswerResult,
  DocumentDetail,
  DocumentPaste,
  DocumentStatus,
  DocumentSummary,
  DraftCreate,
  DraftDetail,
  DraftStatus,
  DraftSummary,
  DraftUpdate,
  ErrorResponse,
  ExportRequest,
  ExportResult,
  FeedbackRequest,
  FeedbackResult,
  GlossaryTerm,
  MetricsResponse,
  ReleaseRequest,
  ReviewRequest,
  Role,
  UnansweredClose,
  UnansweredQuestion,
  UnansweredStatus,
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const UNREACHABLE = "無法連線到後端服務，請確認服務已啟動後再試。";

function isErrorResponse(body: unknown): body is ErrorResponse {
  if (typeof body !== "object" || body === null) return false;
  const { error_code, message } = body as Partial<ErrorResponse>;
  return typeof error_code === "string" && typeof message === "string";
}

function unreadable(status: number): ApiError {
  const message = [502, 503, 504].includes(status)
    ? `${UNREACHABLE}（HTTP ${status}）`
    : `伺服器回應格式無法辨識（HTTP ${status}），請稍後再試。`;
  return new ApiError(status, `HTTP_${status}`, message);
}

async function request<T>(
  role: Role,
  method: string,
  path: string,
  body?: object,
): Promise<T> {
  const headers: Record<string, string> = { "X-Demo-Role": role };
  const init: RequestInit = { method, headers };
  if (body instanceof FormData) {
    // Content-Type（含 boundary）由瀏覽器設定。
    init.body = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }

  let response: Response;
  let text: string;
  try {
    response = await fetch(path, init);
    text = await response.text();
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", UNREACHABLE);
  }

  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw unreadable(response.status);
  }
  if (response.ok) return data as T;
  if (!isErrorResponse(data)) throw unreadable(response.status);
  const message =
    data.error_code === "VALIDATION_ERROR"
      ? `輸入內容不符格式或長度限制：${data.message}`
      : data.message;
  throw new ApiError(response.status, data.error_code, message);
}

function statusQuery(status?: string): string {
  return status ? `?status=${encodeURIComponent(status)}` : "";
}

export const api = {
  listDocuments: (role: Role) =>
    request<DocumentSummary[]>(role, "GET", "/api/documents"),
  getDocument: (role: Role, id: number) =>
    request<DocumentDetail>(role, "GET", `/api/documents/${id}`),
  uploadDocument: (role: Role, form: FormData) =>
    request<DocumentSummary>(role, "POST", "/api/documents/upload", form),
  pasteDocument: (role: Role, body: DocumentPaste) =>
    request<DocumentSummary>(role, "POST", "/api/documents/paste", body),
  setDocumentStatus: (role: Role, id: number, status: DocumentStatus) =>
    request<DocumentSummary>(role, "PATCH", `/api/documents/${id}/status`, {
      status,
    }),

  listGlossary: (role: Role) =>
    request<GlossaryTerm[]>(role, "GET", "/api/glossary"),

  askQuestion: (role: Role, query: string) =>
    request<AnswerResult>(role, "POST", "/api/questions", { query }),
  sendFeedback: (role: Role, questionId: number, body: FeedbackRequest) =>
    request<FeedbackResult>(
      role,
      "POST",
      `/api/questions/${questionId}/feedback`,
      body,
    ),

  listUnanswered: (role: Role, status?: UnansweredStatus) =>
    request<UnansweredQuestion[]>(
      role,
      "GET",
      `/api/unanswered${statusQuery(status)}`,
    ),
  closeUnanswered: (role: Role, id: number, body: UnansweredClose) =>
    request<UnansweredQuestion>(role, "PATCH", `/api/unanswered/${id}`, body),

  createDraft: (role: Role, body: DraftCreate) =>
    request<DraftDetail>(role, "POST", "/api/drafts", body),
  listDrafts: (role: Role, status?: DraftStatus) =>
    request<DraftSummary[]>(role, "GET", `/api/drafts${statusQuery(status)}`),
  getDraft: (role: Role, id: number) =>
    request<DraftDetail>(role, "GET", `/api/drafts/${id}`),
  updateDraft: (role: Role, id: number, body: DraftUpdate) =>
    request<DraftDetail>(role, "PUT", `/api/drafts/${id}`, body),
  submitDraft: (role: Role, id: number) =>
    request<DraftDetail>(role, "POST", `/api/drafts/${id}/submit`),
  confirmDraft: (role: Role, id: number, body: ReleaseRequest) =>
    request<DraftDetail>(role, "POST", `/api/drafts/${id}/confirm`, body),
  approveDraft: (role: Role, id: number, body: ReviewRequest) =>
    request<DraftDetail>(role, "POST", `/api/drafts/${id}/approve`, body),
  rejectDraft: (role: Role, id: number, body: ReviewRequest) =>
    request<DraftDetail>(role, "POST", `/api/drafts/${id}/reject`, body),
  exportDraft: (role: Role, id: number, body: ExportRequest) =>
    request<ExportResult>(role, "POST", `/api/drafts/${id}/export`, body),

  getMetrics: (role: Role, includeSeed: boolean) =>
    request<MetricsResponse>(
      role,
      "GET",
      `/api/metrics?include_seed=${includeSeed}`,
    ),
};
