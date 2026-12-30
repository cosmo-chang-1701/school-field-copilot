import { ParentSize } from "@visx/responsive";
import { scaleLinear } from "@visx/scale";
import { Bar } from "@visx/shape";
import { useId } from "react";
import type { UnansweredQuestion } from "../../api/types";
import { UNANSWERED_STATUS_LABELS } from "../../labels";
import {
  CHART_COLORS,
  ChartEmptyState,
  ChartPatterns,
  LegendSwatch,
} from "./chartTokens";

export function UnansweredRankingChart({
  items,
}: {
  items: UnansweredQuestion[];
}) {
  const uid = useId().replace(/:/g, "");

  if (items.length === 0) {
    return (
      <figure className="m-0">
        <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <span className="text-base font-bold text-ink">高頻未解問題</span>
        </figcaption>
        <ChartEmptyState message="目前範圍沒有未解問題紀錄。" />
      </figure>
    );
  }

  const topItems = [...items]
    .sort((a, b) => {
      if (a.status === "open" && b.status !== "open") return -1;
      if (a.status !== "open" && b.status === "open") return 1;
      return b.ask_count - a.ask_count;
    })
    .slice(0, 5);

  const maxCount = Math.max(1, ...topItems.map((i) => i.ask_count));

  const counts = {
    open: items.filter((i) => i.status === "open").length,
    resolved: items.filter((i) => i.status === "resolved").length,
    dismissed: items.filter((i) => i.status === "dismissed").length,
  };

  return (
    <figure className="m-0">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-base font-bold text-ink">高頻未解問題</span>
        <span className="text-xs tabular-nums text-muted">
          待處理 {counts.open}｜已解決 {counts.resolved}｜不處理 {counts.dismissed}
        </span>
      </figcaption>

      <ul className="m-0 flex flex-col gap-3 p-0 list-none">
        {topItems.map((item) => {
          const fill =
            item.status === "open"
              ? `url(#${uid}-hatch-ochre)`
              : item.status === "resolved"
                ? CHART_COLORS.pine
                : `url(#${uid}-dots-slate)`;
          const stroke =
            item.status === "open"
              ? CHART_COLORS.ochre
              : item.status === "resolved"
                ? CHART_COLORS.pine
                : CHART_COLORS.slate;

          return (
            <li key={item.id} className="flex flex-col gap-1">
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="truncate font-medium text-ink" title={item.query}>
                  {item.query}
                </span>
                <span className="shrink-0 whitespace-nowrap text-xs tabular-nums text-muted">
                  <strong className="text-ink">{item.ask_count}</strong> 次（
                  {UNANSWERED_STATUS_LABELS[item.status]}）
                </span>
              </div>
              <div className="w-full" style={{ height: 12 }}>
                <ParentSize debounceTime={50} style={{ height: 12 }}>
                  {({ width }) => {
                    if (width < 40) return null;
                    const xScale = scaleLinear<number>({
                      domain: [0, maxCount],
                      range: [0, width],
                    });
                    const barW = Math.max(4, xScale(item.ask_count));
                    return (
                      <svg
                        width={width}
                        height={12}
                        role="img"
                        aria-label={`${item.query}，詢問 ${item.ask_count} 次，狀態${UNANSWERED_STATUS_LABELS[item.status]}`}
                      >
                        <ChartPatterns prefix={uid} />
                        <Bar
                          x={0}
                          y={1}
                          width={width}
                          height={10}
                          fill={CHART_COLORS.ledger}
                          rx={2}
                        />
                        <Bar
                          x={0}
                          y={1}
                          width={barW}
                          height={10}
                          fill={fill}
                          stroke={stroke}
                          strokeWidth={1}
                          rx={2}
                        />
                      </svg>
                    );
                  }}
                </ParentSize>
              </div>
            </li>
          );
        })}
      </ul>

      <ul className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 p-0 list-none text-xs">
        <li className="flex items-center gap-1.5 text-ink">
          <LegendSwatch variant="ochre-hatch" />
          <span>待處理</span>
        </li>
        <li className="flex items-center gap-1.5 text-ink">
          <LegendSwatch variant="pine" />
          <span>已解決</span>
        </li>
        <li className="flex items-center gap-1.5 text-ink">
          <LegendSwatch variant="slate-dots" />
          <span>不處理</span>
        </li>
      </ul>
    </figure>
  );
}
