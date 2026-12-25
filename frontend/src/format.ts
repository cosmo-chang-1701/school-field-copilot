export function formatPercent(value: number | null): string {
  return value === null ? "—" : `${(value * 100).toFixed(1)}%`;
}

const dateTimeFormat = new Intl.DateTimeFormat("zh-TW", {
  dateStyle: "medium",
  timeStyle: "short",
});

/** 僅用於時間戳；純日期（published_date）請直接顯示原字串。 */
export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : dateTimeFormat.format(date);
}

/** Unicode code point 數，與 Python 的 len 一致。 */
export function charCount(text: string): number {
  return [...text].length;
}
