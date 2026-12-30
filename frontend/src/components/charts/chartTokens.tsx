/** 共用圖表色票與 SVG 斜線紋理（確保狀態不只靠顏色區分）。 */
export const CHART_COLORS = {
  paper: "#f8f6f1",
  sheet: "#fffdf9",
  ledger: "#efece4",
  pine: "#1b4332",
  sage: "#2f6652",
  sageSoft: "#6b9381",
  ochre: "#8a5a00",
  ochreSoft: "#c9973e",
  stampRed: "#9a2a1d",
  muted: "#525854",
  slate: "#7d796f",
  rule: "#cfc8ba",
  grid: "#e2ddd2",
  ink: "#18201c",
} as const;

/**
 * 供各 visx 圖表共用的斜線紋理定義。
 * 在 SVG <defs> 中掛載後以 fill="url(#patternId)" 使用。
 */
export function ChartPatterns({ prefix }: { prefix: string }) {
  return (
    <defs>
      <pattern
        id={`${prefix}-hatch-ochre`}
        width={6}
        height={6}
        patternUnits="userSpaceOnUse"
        patternTransform="rotate(45)"
      >
        <rect width={6} height={6} fill="#f7efe0" />
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={6}
          stroke={CHART_COLORS.ochre}
          strokeWidth={2.5}
        />
      </pattern>
      <pattern
        id={`${prefix}-hatch-red`}
        width={6}
        height={6}
        patternUnits="userSpaceOnUse"
        patternTransform="rotate(-45)"
      >
        <rect width={6} height={6} fill="#f9eae7" />
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={6}
          stroke={CHART_COLORS.stampRed}
          strokeWidth={2.5}
        />
      </pattern>
      <pattern
        id={`${prefix}-dots-slate`}
        width={6}
        height={6}
        patternUnits="userSpaceOnUse"
      >
        <rect width={6} height={6} fill={CHART_COLORS.ledger} />
        <circle cx={3} cy={3} r={1.25} fill={CHART_COLORS.slate} />
      </pattern>
    </defs>
  );
}

/** 對應圖表填色／紋理的小圖例標記 */
export function LegendSwatch({
  variant,
}: {
  variant: "pine" | "sage" | "ochre-hatch" | "red-hatch" | "slate-dots" | "ochre";
}) {
  const styleMap: Record<typeof variant, string> = {
    pine: "bg-pine border-pine",
    sage: "bg-sage border-sage",
    ochre: "bg-ochre border-ochre",
    "ochre-hatch": "bg-ochre-tint border-ochre border-dashed",
    "red-hatch": "bg-red-tint border-stamp-red",
    "slate-dots": "bg-ledger border-muted border-dotted",
  };
  const glyphMap: Record<typeof variant, string> = {
    pine: "■",
    sage: "▪",
    ochre: "◆",
    "ochre-hatch": "▤",
    "red-hatch": "▧",
    "slate-dots": "◌",
  };
  return (
    <span
      aria-hidden="true"
      className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[2px] border text-[10px] leading-none ${styleMap[variant]}`}
    >
      <span
        className={
          variant === "pine" || variant === "sage" || variant === "ochre"
            ? "sr-only"
            : "font-bold text-ink"
        }
      >
        {glyphMap[variant]}
      </span>
    </span>
  );
}

export function ChartEmptyState({ message }: { message: string }) {
  return (
    <div className="flex min-h-[140px] items-center justify-center rounded-[4px] border border-dashed border-rule bg-paper/70 px-4 py-6 text-center text-sm text-muted">
      {message}
    </div>
  );
}
