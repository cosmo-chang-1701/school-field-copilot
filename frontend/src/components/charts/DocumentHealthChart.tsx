import { Group } from "@visx/group";
import { ParentSize } from "@visx/responsive";
import { scaleLinear } from "@visx/scale";
import { Bar, Pie } from "@visx/shape";
import { useId } from "react";
import type { DocumentSummary } from "../../api/types";
import {
  CHART_COLORS,
  ChartEmptyState,
  ChartPatterns,
  LegendSwatch,
} from "./chartTokens";

type Slice = {
  key: "active" | "needs_update" | "archived";
  label: string;
  count: number;
  fill: string;
  stroke: string;
  swatch: "pine" | "ochre-hatch" | "slate-dots";
};

function buildSlices(documents: DocumentSummary[], uid: string): Slice[] {
  const active = documents.filter((d) => d.status === "active").length;
  const needsUpdate = documents.filter((d) => d.status === "needs_update").length;
  const archived = documents.filter((d) => d.status === "archived").length;
  return [
    {
      key: "active",
      label: "使用中",
      count: active,
      fill: CHART_COLORS.pine,
      stroke: CHART_COLORS.pine,
      swatch: "pine",
    },
    {
      key: "needs_update",
      label: "待更新",
      count: needsUpdate,
      fill: `url(#${uid}-hatch-ochre)`,
      stroke: CHART_COLORS.ochre,
      swatch: "ochre-hatch",
    },
    {
      key: "archived",
      label: "已封存",
      count: archived,
      fill: `url(#${uid}-dots-slate)`,
      stroke: CHART_COLORS.slate,
      swatch: "slate-dots",
    },
  ];
}

export function DocumentHealthChart({
  documents,
}: {
  documents: DocumentSummary[];
}) {
  const uid = useId().replace(/:/g, "");
  const slices = buildSlices(documents, uid);
  const nonZero = slices.filter((s) => s.count > 0);
  const total = documents.length;
  const staleFlagCount = documents.filter((d) => d.needs_update).length;

  if (total === 0) {
    return (
      <figure className="m-0">
        <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <span className="text-base font-bold text-ink">知識庫文件狀態</span>
        </figcaption>
        <ChartEmptyState message="目前範圍尚無文件。" />
      </figure>
    );
  }

  const size = 148;
  const radius = size / 2 - 4;
  const innerRadius = radius - 22;

  return (
    <figure className="m-0">
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-base font-bold text-ink">知識庫文件狀態</span>
        <span className="text-xs text-muted">
          {staleFlagCount > 0 ? `其中 ${staleFlagCount} 份建議檢視更新` : "無過期提醒"}
        </span>
      </figcaption>

      <div className="flex flex-col items-center gap-5 sm:flex-row">
        <svg
          width={size}
          height={size}
          role="img"
          aria-label={`知識庫文件共 ${total} 份：${slices
            .map((s) => `${s.label} ${s.count} 份`)
            .join("，")}`}
          className="shrink-0"
        >
          <ChartPatterns prefix={uid} />
          <Group top={size / 2} left={size / 2}>
            <Pie
              data={nonZero}
              pieValue={(d) => d.count}
              outerRadius={radius}
              innerRadius={innerRadius}
              padAngle={nonZero.length > 1 ? 0.03 : 0}
              cornerRadius={2}
            >
              {(pie) =>
                pie.arcs.map((arc) => {
                  const slice = arc.data;
                  return (
                    <path
                      key={slice.key}
                      d={pie.path(arc) ?? ""}
                      fill={slice.fill}
                      stroke={slice.stroke}
                      strokeWidth={1.25}
                    />
                  );
                })
              }
            </Pie>
            <text
              textAnchor="middle"
              y={-2}
              fontSize={26}
              fontWeight={700}
              fill={CHART_COLORS.ink}
              className="tabular-nums font-serif"
            >
              {total}
            </text>
            <text
              textAnchor="middle"
              y={18}
              fontSize={12}
              fill={CHART_COLORS.muted}
            >
              份文件
            </text>
          </Group>
        </svg>

        <ul className="m-0 flex w-full flex-1 flex-col gap-2.5 p-0 list-none text-sm">
          {slices.map((slice) => {
            const pct = total > 0 ? Math.round((slice.count / total) * 100) : 0;
            return (
              <li
                key={slice.key}
                className="flex items-center justify-between gap-3 border-b border-grid pb-1.5 last:border-b-0 last:pb-0"
              >
                <span className="flex items-center gap-2 font-medium text-ink">
                  <LegendSwatch variant={slice.swatch} />
                  {slice.label}
                </span>
                <span className="tabular-nums text-ink">
                  <strong>{slice.count}</strong>{" "}
                  <span className="text-xs text-muted">（{pct}%）</span>
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </figure>
  );
}

/** 知識庫管理頁頂部精簡狀態比例條 */
export function DocumentStatusStrip({
  documents,
}: {
  documents: DocumentSummary[];
}) {
  const uid = useId().replace(/:/g, "");
  const slices = buildSlices(documents, uid);
  const total = documents.length;
  const staleCount = documents.filter((d) => d.needs_update).length;

  if (total === 0) return null;

  return (
    <div className="panel mb-6 p-4">
      <div className="mb-2.5 flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-bold text-ink">
          文件狀態總覽（共 <span className="tabular-nums">{total}</span> 份）
        </span>
        {staleCount > 0 && (
          <span className="text-xs font-semibold text-ochre tabular-nums">
            ! {staleCount} 份待更新或發布日過久
          </span>
        )}
      </div>
      <div className="w-full" style={{ height: 18 }}>
        <ParentSize debounceTime={50} style={{ height: 18 }}>
          {({ width }) => {
            if (width < 40) return null;
            const xScale = scaleLinear<number>({
              domain: [0, total],
              range: [0, width],
            });
            let offset = 0;
            return (
              <svg
                width={width}
                height={18}
                role="img"
                aria-label={`文件共 ${total} 份：${slices
                  .map((s) => `${s.label} ${s.count} 份`)
                  .join("，")}`}
              >
                <ChartPatterns prefix={uid} />
                {slices.map((s) => {
                  if (s.count === 0) return null;
                  const x = xScale(offset);
                  const w = Math.max(2, xScale(offset + s.count) - x);
                  offset += s.count;
                  return (
                    <Bar
                      key={s.key}
                      x={x}
                      y={1}
                      width={w}
                      height={16}
                      fill={s.fill}
                      stroke={s.stroke}
                      strokeWidth={1}
                    />
                  );
                })}
              </svg>
            );
          }}
        </ParentSize>
      </div>
      <ul className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1.5 p-0 list-none text-xs">
        {slices.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-ink">
            <LegendSwatch variant={s.swatch} />
            <span>{s.label}</span>
            <strong className="tabular-nums">{s.count}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
