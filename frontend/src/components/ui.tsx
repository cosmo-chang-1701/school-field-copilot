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
      className="my-4 rounded-[4px] border-2 border-stamp-red bg-red-tint px-4 py-3 text-stamp-red"
      ref={ref}
      tabIndex={ref ? -1 : undefined}
      role={ref ? undefined : "alert"}
    >
      {title && <h3 className="mb-1 text-base font-bold text-stamp-red">{title}</h3>}
      <p className="m-0 text-sm leading-relaxed">
        <strong className="font-bold">錯誤：</strong>
        {error instanceof ApiError
          ? error.message
          : "發生未預期的錯誤，請稍後再試。"}
      </p>
      {onRetry && (
        <button
          type="button"
          className="mt-3 rounded-[6px] border border-stamp-red bg-sheet px-3 py-1.5 text-sm font-semibold text-stamp-red hover:bg-paper"
          onClick={retry}
        >
          重新載入
        </button>
      )}
    </div>
  );
}

export function Loading({ children = "載入中…" }: { children?: string }) {
  useAnnouncement(children, true);
  return (
    <p className="my-3 flex items-center gap-2 text-sm font-medium text-muted">
      <span
        aria-hidden="true"
        className="inline-block h-2.5 w-2.5 rounded-full border-2 border-pine border-t-transparent animate-spin"
      />
      {children}
    </p>
  );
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
    <p
      className="status-line my-2 scroll-mt-14 text-sm font-semibold text-pine"
      ref={ref}
      tabIndex={-1}
    >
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
    <span
      id={id}
      className={`tabular-nums text-xs ${
        over ? "font-bold text-stamp-red" : "text-muted"
      }`}
    >
      {count}／{max} 字{over && "（超過上限）"}
    </span>
  );
}

export function PlainText({
  text,
  className = "",
}: {
  text: string;
  className?: string;
}) {
  return <div className={`plain-text ${className}`}>{text}</div>;
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-rule pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h2 className="m-0 font-serif text-2xl font-bold tracking-tight text-ink sm:text-[1.85rem]">
          {title}
        </h2>
        {description && (
          <p className="mt-1.5 mb-0 max-w-[65ch] text-sm text-muted">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex shrink-0 flex-wrap items-center gap-2.5">
          {actions}
        </div>
      )}
    </div>
  );
}
