import type { ReactNode } from "react";
import { ApiError } from "../api/client";
import { charCount } from "../format";

const TONE_SYMBOLS = {
  neutral: "○",
  good: "✓",
  warn: "!",
  danger: "✕",
} as const;

export function StatusBadge({
  tone,
  children,
}: {
  tone: keyof typeof TONE_SYMBOLS;
  children: ReactNode;
}) {
  return (
    <span className={`badge badge-${tone}`}>
      <span aria-hidden="true">{TONE_SYMBOLS[tone]}</span>
      {children}
    </span>
  );
}

export function ErrorNotice({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  if (error === null || error === undefined) return null;
  return (
    <div className="error-notice" role="alert">
      <p>
        <strong>錯誤：</strong>
        {error instanceof ApiError
          ? error.message
          : "發生未預期的錯誤，請稍後再試。"}
      </p>
      {onRetry && (
        <button type="button" onClick={onRetry}>
          重新載入
        </button>
      )}
    </div>
  );
}

export function Loading({ children = "載入中…" }: { children?: ReactNode }) {
  return (
    <p className="loading" role="status">
      {children}
    </p>
  );
}

export function CharCount({
  value,
  max,
  id,
}: {
  value: string;
  max: number;
  id?: string;
}) {
  const count = charCount(value);
  const over = count > max;
  return (
    <span id={id} className={over ? "char-count over" : "char-count"}>
      {count}／{max} 字{over && "（超過上限）"}
    </span>
  );
}

export function PlainText({ text }: { text: string }) {
  return <div className="plain-text">{text}</div>;
}
