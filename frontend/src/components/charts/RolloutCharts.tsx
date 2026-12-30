import { AxisBottom } from "@visx/axis";
import { GridColumns } from "@visx/grid";
import { Group } from "@visx/group";
import { ParentSize } from "@visx/responsive";
import { scaleBand, scaleLinear } from "@visx/scale";
import { Bar } from "@visx/shape";
import { useId } from "react";
import { CHART_COLORS, ChartPatterns, LegendSwatch } from "./chartTokens";

const PHASES = [
  {
    id: "baseline",
    label: "基線量測（停用系統）",
    start: 1,
    end: 2,
    note: "記錄 20 次查詢、5 份文書與重複提問",
    kind: "ochre-hatch" as const,
  },
  {
    id: "pilot",
    label: "實際試用與人工登記",
    start: 2,
    end: 6,
    note: "最多 10 份公開規範、3 種草稿；書面核准並行",
    kind: "pine" as const,
  },
  {
    id: "review",
    label: "指標檢討與決策",
    start: 6,
    end: 7,
    note: "問卷確認拒答信任度，依停損／擴大條件決議",
    kind: "sage" as const,
  },
];

export function RolloutTimelineChart() {
  const uid = useId().replace(/:/g, "");
  const margin = { top: 10, right: 16, bottom: 30, left: 16 };
  const rowH = 54;
  const height = margin.top + margin.bottom + PHASES.length * rowH;

  return (
    <figure className="m-0">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-bold text-ink">
          6 週試辦時程規劃（虛構示範時程）
        </span>
        <span className="text-xs text-muted">第 1 週至第 6 週</span>
      </figcaption>

      <div className="w-full overflow-x-auto" style={{ height }}>
        <ParentSize debounceTime={0} style={{ height, width: "100%", minWidth: 320 }}>
          {({ width }) => {
            const safeW = Math.max(320, width);
            const innerW = safeW - margin.left - margin.right;
            const innerH = height - margin.top - margin.bottom;
            const xScale = scaleLinear<number>({
              domain: [1, 7],
              range: [0, innerW],
            });
            const yScale = scaleBand<string>({
              domain: PHASES.map((p) => p.id),
              range: [0, innerH],
              padding: 0.25,
            });
            const weeks = [1, 2, 3, 4, 5, 6];

            return (
              <svg
                width={safeW}
                height={height}
                role="img"
                aria-label="6 週試辦時程：第 1 週基線量測、第 2 至 5 週實際試用與人工登記、第 6 週指標檢討與決策。"
              >
                <ChartPatterns prefix={uid} />
                <Group left={margin.left} top={margin.top}>
                  <GridColumns
                    scale={xScale}
                    height={innerH}
                    tickValues={[1, 2, 3, 4, 5, 6, 7]}
                    stroke={CHART_COLORS.grid}
                    strokeDasharray="3,3"
                  />
                  {PHASES.map((phase) => {
                    const y = yScale(phase.id) ?? 0;
                    const x = xScale(phase.start);
                    const barW = Math.max(12, xScale(phase.end) - x);
                    const fill =
                      phase.kind === "ochre-hatch"
                        ? `url(#${uid}-hatch-ochre)`
                        : phase.kind === "pine"
                          ? CHART_COLORS.pine
                          : CHART_COLORS.sage;
                    const stroke =
                      phase.kind === "ochre-hatch"
                        ? CHART_COLORS.ochre
                        : CHART_COLORS.pine;
                    return (
                      <g key={phase.id}>
                        <text
                          x={0}
                          y={y + 12}
                          fontSize={12}
                          fontWeight={700}
                          fill={CHART_COLORS.ink}
                        >
                          {phase.label}
                          <tspan fill={CHART_COLORS.muted} fontWeight={400}>
                            {`　${phase.note}`}
                          </tspan>
                        </text>
                        <Bar
                          x={x}
                          y={y + 19}
                          width={barW}
                          height={18}
                          fill={fill}
                          stroke={stroke}
                          strokeWidth={1.25}
                          rx={2}
                        />
                      </g>
                    );
                  })}
                  <AxisBottom
                    top={innerH}
                    scale={xScale}
                    tickValues={weeks.map((w) => w + 0.5)}
                    tickFormat={(val) => `第 ${Math.floor(Number(val))} 週`}
                    stroke={CHART_COLORS.rule}
                    hideTicks
                    tickLabelProps={() => ({
                      fill: CHART_COLORS.muted,
                      fontSize: 12,
                      fontWeight: 600,
                      textAnchor: "middle",
                    })}
                  />
                </Group>
              </svg>
            );
          }}
        </ParentSize>
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 p-0 list-none text-xs">
        <li className="flex items-center gap-1.5 text-ink">
          <LegendSwatch variant="ochre-hatch" />
          <span>基線期（不使用系統）</span>
        </li>
        <li className="flex items-center gap-1.5 text-ink">
          <LegendSwatch variant="pine" />
          <span>試用期（書面核准並行）</span>
        </li>
        <li className="flex items-center gap-1.5 text-ink">
          <LegendSwatch variant="sage" />
          <span>決策期（停損或擴大）</span>
        </li>
      </ul>
    </figure>
  );
}

const BENCHMARKS = [
  {
    label: "可答題作答率（合成評估集自測）",
    actual: 0.67,
    target: 0.75,
    note: "約 67%，低於試辦目標 75%（15／20）",
    kind: "sage" as const,
  },
  {
    label: "口語化困難題（合成評估集自測）",
    actual: 0.3,
    target: 0.75,
    note: "約 30%，試辦前須優先改善檢索",
    kind: "ochre-hatch" as const,
  },
];

export function EvalBenchmarkChart() {
  const uid = useId().replace(/:/g, "");

  return (
    <figure className="m-0 rounded-[4px] border border-rule bg-paper p-4">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-bold text-ink">
          合成評估自測與試辦目標差距
        </span>
        <span className="text-xs font-semibold text-pine">
          虛線為試辦目標 75%（20 題中至少 15 題）
        </span>
      </figcaption>

      <div className="flex flex-col gap-4">
        {BENCHMARKS.map((row) => (
          <div key={row.label}>
            <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2 text-xs sm:text-sm">
              <span className="font-semibold text-ink">{row.label}</span>
              <span className="tabular-nums text-muted">{row.note}</span>
            </div>
            <div className="w-full" style={{ height: 28 }}>
              <ParentSize debounceTime={0} style={{ height: 28, width: "100%" }}>
                {({ width }) => {
                  if (width < 40) return null;
                  const xScale = scaleLinear<number>({
                    domain: [0, 1],
                    range: [0, width],
                  });
                  const targetX = xScale(row.target);
                  return (
                    <svg
                      width={width}
                      height={28}
                      role="img"
                      aria-label={`${row.label}：約 ${Math.round(row.actual * 100)}%，試辦目標 ${Math.round(row.target * 100)}%`}
                    >
                      <ChartPatterns prefix={uid} />
                      <Bar
                        x={0}
                        y={6}
                        width={width}
                        height={16}
                        fill={CHART_COLORS.ledger}
                        stroke={CHART_COLORS.rule}
                        strokeWidth={1}
                        rx={2}
                      />
                      <Bar
                        x={0}
                        y={6}
                        width={Math.max(4, xScale(row.actual))}
                        height={16}
                        fill={
                          row.kind === "ochre-hatch"
                            ? `url(#${uid}-hatch-ochre)`
                            : CHART_COLORS.sage
                        }
                        stroke={
                          row.kind === "ochre-hatch"
                            ? CHART_COLORS.ochre
                            : CHART_COLORS.pine
                        }
                        strokeWidth={1.25}
                        rx={2}
                      />
                      <line
                        x1={targetX}
                        x2={targetX}
                        y1={0}
                        y2={28}
                        stroke={CHART_COLORS.stampRed}
                        strokeWidth={2}
                        strokeDasharray="4,2"
                      />
                    </svg>
                  );
                }}
              </ParentSize>
            </div>
          </div>
        ))}
      </div>
    </figure>
  );
}
