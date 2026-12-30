import { AxisBottom, AxisLeft } from "@visx/axis";
import { GridColumns } from "@visx/grid";
import { Group } from "@visx/group";
import { ParentSize } from "@visx/responsive";
import { scaleBand, scaleLinear } from "@visx/scale";
import { Bar } from "@visx/shape";
import { defaultStyles, Tooltip, useTooltip } from "@visx/tooltip";
import { useId } from "react";
import type { DraftStatus, DraftSummary } from "../../api/types";
import { DRAFT_STATUS_LABELS } from "../../labels";
import {
  CHART_COLORS,
  ChartEmptyState,
  ChartPatterns,
  LegendSwatch,
} from "./chartTokens";

const STATUS_ORDER: DraftStatus[] = [
  "draft",
  "pending_review",
  "approved",
  "self_confirmed",
  "exported",
  "rejected",
];

type RowDatum = {
  status: DraftStatus;
  label: string;
  low: number;
  high: number;
  total: number;
};

export function DraftWorkflowChart({ drafts }: { drafts: DraftSummary[] }) {
  const uid = useId().replace(/:/g, "");
  const { tooltipData, tooltipLeft, tooltipTop, tooltipOpen, showTooltip, hideTooltip } =
    useTooltip<RowDatum>();

  const rows: RowDatum[] = STATUS_ORDER.map((status) => {
    const bucket = drafts.filter((d) => d.status === status);
    const high = bucket.filter((d) => d.risk_level === "high").length;
    const low = bucket.length - high;
    return {
      status,
      label: DRAFT_STATUS_LABELS[status],
      low,
      high,
      total: bucket.length,
    };
  });

  const totalDrafts = drafts.length;
  const maxCount = Math.max(1, ...rows.map((r) => r.total));

  if (totalDrafts === 0) {
    return (
      <figure className="m-0">
        <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <span className="text-base font-bold text-ink">
            草稿放行流程與風險分布
          </span>
          <span className="text-xs text-muted">依狀態與風險等級統計</span>
        </figcaption>
        <ChartEmptyState message="目前範圍尚無草稿紀錄。" />
      </figure>
    );
  }

  const margin = { top: 8, right: 32, bottom: 28, left: 86 };
  const rowHeight = 36;
  const height = margin.top + margin.bottom + rows.length * rowHeight;

  return (
    <figure className="m-0">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-base font-bold text-ink">
          草稿放行流程與風險分布
        </span>
        <span className="text-xs tabular-nums text-muted">
          共 {totalDrafts} 份草稿
        </span>
      </figcaption>

      <div className="relative w-full" style={{ height }}>
        <ParentSize debounceTime={50} style={{ height }}>
          {({ width }) => {
            const innerWidth = Math.max(60, width - margin.left - margin.right);
            const innerHeight = height - margin.top - margin.bottom;
            if (width < 160) return null;

            const yScale = scaleBand<string>({
              domain: rows.map((r) => r.label),
              range: [0, innerHeight],
              padding: 0.34,
            });
            const xScale = scaleLinear<number>({
              domain: [0, maxCount],
              range: [0, innerWidth],
              nice: true,
            });
            const tickValues = Array.from(
              { length: Math.min(6, Math.ceil(xScale.domain()[1]) + 1) },
              (_, i) => i,
            ).filter((v) => v <= Math.ceil(xScale.domain()[1]));
            const intTicks =
              maxCount <= 5
                ? Array.from({ length: maxCount + 1 }, (_, i) => i)
                : tickValues;

            return (
              <svg
                width={width}
                height={height}
                role="img"
                aria-label={`草稿放行流程共 ${totalDrafts} 份：${rows
                  .filter((r) => r.total > 0)
                  .map((r) => `${r.label} ${r.total} 份（高風險 ${r.high}、低風險 ${r.low}）`)
                  .join("，")}`}
                className="overflow-visible"
              >
                <ChartPatterns prefix={uid} />
                <Group left={margin.left} top={margin.top}>
                  <GridColumns
                    scale={xScale}
                    height={innerHeight}
                    tickValues={intTicks}
                    stroke={CHART_COLORS.grid}
                    strokeDasharray="3,3"
                  />
                  {rows.map((row) => {
                    const y = yScale(row.label) ?? 0;
                    const barH = yScale.bandwidth();
                    const lowW = Math.max(0, xScale(row.low));
                    const highW = Math.max(0, xScale(row.low + row.high) - lowW);
                    return (
                      <g
                        key={row.status}
                        tabIndex={0}
                        aria-label={`${row.label}：低風險 ${row.low} 份，高風險 ${row.high} 份`}
                        onMouseMove={() =>
                          showTooltip({
                            tooltipData: row,
                            tooltipLeft:
                              margin.left + Math.max(lowW + highW, 24) / 2,
                            tooltipTop: margin.top + y,
                          })
                        }
                        onFocus={() =>
                          showTooltip({
                            tooltipData: row,
                            tooltipLeft:
                              margin.left + Math.max(lowW + highW, 24) / 2,
                            tooltipTop: margin.top + y,
                          })
                        }
                        onMouseLeave={hideTooltip}
                        onBlur={hideTooltip}
                        className="cursor-pointer outline-none"
                      >
                        {/* 擴大滑鼠與焦點感應區 */}
                        <rect
                          x={0}
                          y={y - 4}
                          width={innerWidth}
                          height={barH + 8}
                          fill="transparent"
                        />
                        {row.low > 0 && (
                          <Bar
                            x={0}
                            y={y}
                            width={lowW}
                            height={barH}
                            fill={
                              row.status === "rejected"
                                ? CHART_COLORS.stampRed
                                : CHART_COLORS.sage
                            }
                            stroke={
                              row.status === "rejected"
                                ? CHART_COLORS.stampRed
                                : CHART_COLORS.pine
                            }
                            strokeWidth={1}
                            rx={2}
                          />
                        )}
                        {row.high > 0 && (
                          <Bar
                            x={lowW}
                            y={y}
                            width={highW}
                            height={barH}
                            fill={
                              row.status === "rejected"
                                ? `url(#${uid}-hatch-red)`
                                : `url(#${uid}-hatch-ochre)`
                            }
                            stroke={
                              row.status === "rejected"
                                ? CHART_COLORS.stampRed
                                : CHART_COLORS.ochre
                            }
                            strokeWidth={1.25}
                            rx={2}
                          />
                        )}
                        <text
                          x={lowW + highW + 8}
                          y={y + barH / 2 + 4.5}
                          fontSize={12}
                          fontWeight={row.total > 0 ? 700 : 400}
                          fill={
                            row.total > 0 ? CHART_COLORS.ink : CHART_COLORS.slate
                          }
                          className="tabular-nums"
                        >
                          {row.total}
                        </text>
                      </g>
                    );
                  })}

                  <AxisLeft
                    scale={yScale}
                    hideAxisLine
                    hideTicks
                    tickLabelProps={() => ({
                      fill: CHART_COLORS.ink,
                      fontSize: 13,
                      fontWeight: 500,
                      textAnchor: "end",
                      verticalAnchor: "middle",
                      dx: -6,
                    })}
                  />
                  <AxisBottom
                    top={innerHeight}
                    scale={xScale}
                    tickValues={intTicks}
                    tickFormat={(v) => String(Math.round(Number(v)))}
                    stroke={CHART_COLORS.rule}
                    tickStroke={CHART_COLORS.rule}
                    tickLabelProps={() => ({
                      fill: CHART_COLORS.muted,
                      fontSize: 11,
                      textAnchor: "middle",
                    })}
                  />
                </Group>
              </svg>
            );
          }}
        </ParentSize>

        {tooltipOpen && tooltipData && (
          <Tooltip
            top={tooltipTop}
            left={tooltipLeft}
            style={{
              ...defaultStyles,
              transform: "translate(-50%, -105%)",
              backgroundColor: CHART_COLORS.ink,
              color: CHART_COLORS.sheet,
              borderRadius: "4px",
              padding: "6px 10px",
              fontSize: "12px",
              lineHeight: 1.45,
              boxShadow: "none",
              pointerEvents: "none",
              whiteSpace: "nowrap",
            }}
          >
            <div className="font-bold">
              {tooltipData.label}（共 {tooltipData.total} 份）
            </div>
            <div className="text-ledger tabular-nums">
              高風險：{tooltipData.high} 份｜低風險：{tooltipData.low} 份
            </div>
          </Tooltip>
        )}
      </div>

      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-2 p-0 list-none text-xs">
        <li className="flex items-center gap-2 text-ink">
          <LegendSwatch variant="sage" />
          <span>低風險草稿</span>
        </li>
        <li className="flex items-center gap-2 text-ink">
          <LegendSwatch variant="ochre-hatch" />
          <span>高風險草稿（須主管核准）</span>
        </li>
        <li className="flex items-center gap-2 text-ink">
          <LegendSwatch variant="red-hatch" />
          <span>已退回之高風險草稿</span>
        </li>
      </ul>
    </figure>
  );
}
