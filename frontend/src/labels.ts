import type {
  AnswerResult,
  DocumentStatus,
  DraftStatus,
  DraftType,
  Rating,
  RiskLevel,
  Role,
  UnansweredStatus,
} from "./api/types";

export const ROLE_LABELS: Record<Role, string> = {
  teacher: "教師",
  admin: "行政人員",
  manager: "處室主任（主管）",
};

/** 稽核與建立者的顯示名稱；含不可切換的 MCP 代理角色。 */
export const ACTOR_LABELS: Record<string, string> = {
  ...ROLE_LABELS,
  mcp_agent: "MCP 代理",
};

export const DOCUMENT_STATUS_LABELS: Record<DocumentStatus, string> = {
  active: "使用中",
  needs_update: "待更新",
  archived: "已封存",
};

export const UNANSWERED_STATUS_LABELS: Record<UnansweredStatus, string> = {
  open: "待處理",
  resolved: "已解決",
  dismissed: "不處理",
};

export const RATING_LABELS: Record<Rating, string> = {
  helpful: "有幫助",
  unhelpful: "沒有幫助",
  needs_human: "需要人工協助",
};

export const DRAFT_TYPE_LABELS: Record<DraftType, string> = {
  parent_notice: "家長通知",
  activity_record: "活動紀錄",
  weekly_summary: "週報摘要",
};

export const RISK_LABELS: Record<RiskLevel, string> = {
  high: "高風險",
  low: "低風險",
};

export const DRAFT_STATUS_LABELS: Record<DraftStatus, string> = {
  draft: "草稿",
  pending_review: "待審核",
  approved: "已核准",
  rejected: "已退回",
  self_confirmed: "已自評確認",
  exported: "已匯出",
};

export const CONFIDENCE_LABELS: Record<AnswerResult["confidence"], string> = {
  high: "高",
  medium: "中",
  low: "低",
};

export const SAVED_MINUTES_OPTIONS = [5, 10, 15, 30] as const;
