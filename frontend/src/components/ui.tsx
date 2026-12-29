import type { ReactNode, Ref } from "react";
import { ApiError } from "../api/client";
import { charCount } from "../format";
import { useAnnouncement } from "./Announcer";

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
  ref,
  title,
}: {
  error: unknown;
  onRetry?: () => void;
  /** 傳入時由呼叫端移焦到此區塊，不再另以 alert 播報。 */
  ref?: Ref<HTMLDivElement>;
  title?: string;
}) {
  if (error === null || error === undefined) return null;

  function retry() {
    // 按鈕會隨重新載入消失，先把焦點移到主要內容。
    document.querySelector("main")?.focus({ preventScroll: true });
    onRetry?.();
  }

  return (
    <div
      className="error-notice"
      ref={ref}
      tabIndex={ref ? -1 : undefined}
      role={ref ? undefined : "alert"}
    >
      {title && <h3>{title}</h3>}
      <p>
        <strong>錯誤：</strong>
        {error instanceof ApiError
          ? error.message
          : "發生未預期的錯誤，請稍後再試。"}
      </p>
      {onRetry && (
        <button type="button" onClick={retry}>
          重新載入
        </button>
      )}
    </div>
  );
}

export function Loading({ children = "載入中…" }: { children?: string }) {
  useAnnouncement(children, true);
  return <p className="loading">{children}</p>;
}

/** 操作按鈕停用或消失時承接焦點的狀態訊息；常駐於畫面，只更新文字。 */
export function StatusLine({
  children,
  ref,
}: {
  children?: ReactNode;
  ref?: Ref<HTMLParagraphElement>;
}) {
  return (
    <p className="status-line" ref={ref} tabIndex={-1}>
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
