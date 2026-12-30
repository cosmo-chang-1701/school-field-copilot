import { ParentSize } from "@visx/responsive";
import { scaleLinear } from "@visx/scale";
import { Bar } from "@visx/shape";
import { defaultStyles, Tooltip, useTooltip } from "@visx/tooltip";
import { useId } from "react";
import { formatPercent } from "../../format";
import {
  CHART_COLORS,
  ChartEmptyState,
  ChartPatterns,
  LegendSwatch,
} from "./chartTokens";

type Segment = {
  key: "cited" | "refused" | "other";
  label: string;
  ratio: number;
  fill: string;
  stroke: string;
  swatch: "pine" | "ochre-hatch" | "slate-dots";
  detail: string;
};

type Props = {
  citedRate: number | null;
  refusalRate: number | null;
};

export function QuestionOutcomeChart({ citedRate, refusalRate }: Props) {
  const uid = useId().replace(/:/g, "");
  const { tooltipData, tooltipLeft, tooltipTop, tooltipOpen, showTooltip, hideTooltip } =
    useTooltip<Segment>();

  if (citedRate === null && refusalRate === null) {
    return (
      <figure className="m-0">
        <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <span className="text-base font-bold text-ink">提問回覆組成</span>
          <span className="text-xs text-muted">累計比例</span>
        </figcaption>
        <ChartEmptyState message="目前範圍尚無提問紀錄，提問後將自動繪製比例。" />
      </figure>
    );
  }

  const cited = Math.max(0, Math.min(1, citedRate ?? 0));
  const refused = Math.max(0, Math.min(1 - cited, refusalRate ?? 0));
  const other = Math.max(0, 1 - cited - refused);

  const segments: Segment[] = [
    {
      key: "cited",
      label: "有引文回答",
      ratio: cited,
      fill: CHART_COLORS.pine,
      stroke: CHART_COLORS.pine,
      swatch: "pine",
      detail: "附有至少一則經校驗之原文引文",
    },
    {
      key: "refused",
      label: "明確拒答",
      ratio: refused,
      fill: `url(#${uid}-hatch-ochre)`,
      stroke: CHART_COLORS.ochre,
      swatch: "ochre-hatch",
      detail: "依據不足或檢索未達門檻而拒答",
    },
  ];
  if (other > 0.005) {
    segments.push({
      key: "other",
      label: "其他回覆",
      ratio: other,
      fill: `url(#${uid}-dots-slate)`,
      stroke: CHART_COLORS.slate,
      swatch: "slate-dots",
      detail: "未附引文且未標記拒答之紀錄",
    });
  }

  const barHeight = 36;
  const chartHeight = 76;

  return (
    <figure className="m-0">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-base font-bold text-ink">提問回覆組成</span>
        <span className="text-xs text-muted">
          有引文與拒答皆為累計提問比例
        </span>
      </figcaption>

      <div className="relative w-full" style={{ height: chartHeight }}>
        <ParentSize debounceTime={50} style={{ height: chartHeight }}>
          {({ width }) => {
            if (width < 40) return null;
            const xScale = scaleLinear<number>({
              domain: [0, 1],
              range: [0, width],
            });
            let cursor = 0;

            return (
              <svg
                width={width}
                height={chartHeight}
                role="img"
                aria-label={`提問回覆組成：有引文回答 ${formatPercent(cited)}，明確拒答 ${formatPercent(refused)}${other > 0.005 ? `，其他 ${formatPercent(other)}` : ""}`}
                className="overflow-visible"
              >
                <ChartPatterns prefix={uid} />
                {segments.map((seg) => {
                  const x = xScale(cursor);
                  const w = Math.max(0, xScale(cursor + seg.ratio) - x);
                  cursor += seg.ratio;
                  if (w <= 0) return null;
                  return (
                    <g key={seg.key}>
                      <Bar
                        x={x}
                        y={8}
                        width={w}
                        height={barHeight}
                        fill={seg.fill}
                        stroke={seg.stroke}
                        strokeWidth={1.5}
                        tabIndex={0}
                        aria-label={`${seg.label} ${formatPercent(seg.ratio)}`}
                        onMouseMove={() =>
                          showTooltip({
                            tooltipData: seg,
                            tooltipLeft: x + w / 2,
                            tooltipTop: 2,
                          })
                        }
                        onFocus={() =>
                          showTooltip({
                            tooltipData: seg,
                            tooltipLeft: x + w / 2,
                            tooltipTop: 2,
                          })
                        }
                        onMouseLeave={hideTooltip}
                        onBlur={hideTooltip}
                        className="cursor-pointer outline-none focus:stroke-[3px]"
                      />
                      {w >= 64 && (
                        <>
                          {seg.key !== "cited" && (
                            <rect
                              x={x + w / 2 - 26}
                              y={8 + barHeight / 2 - 9}
                              width={52}
                              height={18}
                              rx={2}
                              fill={
                                seg.key === "refused" ? "#f7efe0" : CHART_COLORS.ledger
                              }
                            />
                          )}
                          <text
                            x={x + w / 2}
                            y={8 + barHeight / 2 + 5}
                            textAnchor="middle"
                            fontSize={13}
                            fontWeight={700}
                            fill={
                              seg.key === "cited"
                                ? CHART_COLORS.sheet
                                : CHART_COLORS.ink
                            }
                            className="pointer-events-none tabular-nums"
                          >
                            {formatPercent(seg.ratio)}
                          </text>
                        </>
                      )}
                    </g>
                  );
                })}
                {/* 刻度參考線 */}
                {[0, 0.25, 0.5, 0.75, 1].map((tick) => {
                  const tx = xScale(tick);
                  return (
                    <g key={tick}>
                      <line
                        x1={tx}
                        x2={tx}
                        y1={barHeight + 10}
                        y2={barHeight + 16}
                        stroke={CHART_COLORS.rule}
                        strokeWidth={1}
                      />
                      <text
                        x={tx}
                        y={barHeight + 28}
                        textAnchor={
                          tick === 0 ? "start" : tick === 1 ? "end" : "middle"
                        }
                        fontSize={11}
                        fill={CHART_COLORS.muted}
                        className="tabular-nums"
                      >
                        {`${Math.round(tick * 100)}%`}
                      </text>
                    </g>
                  );
                })}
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
              transform: "translate(-50%, -100%)",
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
              {tooltipData.label}：{formatPercent(tooltipData.ratio)}
            </div>
            <div className="text-ledger">{tooltipData.detail}</div>
          </Tooltip>
        )}
      </div>

      {/* 文字＋紋理圖例 */}
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2 p-0 list-none text-xs">
        {segments.map((seg) => (
          <li key={seg.key} className="flex items-center gap-2 text-ink">
            <LegendSwatch variant={seg.swatch} />
            <span className="font-medium">{seg.label}</span>
            <span className="font-bold tabular-nums text-muted">
              {formatPercent(seg.ratio)}
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
