import { ParentSize } from "@visx/responsive";
import { scaleLinear } from "@visx/scale";
import { Bar } from "@visx/shape";
import { useId } from "react";
import type { AnswerResult } from "../../api/types";
import { CONFIDENCE_LABELS } from "../../labels";
import { CHART_COLORS, ChartPatterns } from "./chartTokens";

export function RelevanceScaleChart({
  score,
  confidence,
}: {
  score: number;
  confidence: AnswerResult["confidence"];
}) {
  const uid = useId().replace(/:/g, "");
  const clamped = Math.max(0, Math.min(1, Number.isFinite(score) ? score : 0));

  const fill =
    confidence === "low"
      ? `url(#${uid}-hatch-ochre)`
      : confidence === "medium"
        ? CHART_COLORS.sage
        : CHART_COLORS.pine;
  const stroke =
    confidence === "low" ? CHART_COLORS.ochre : CHART_COLORS.pine;

  return (
    <div className="mt-3 rounded-[4px] border border-rule bg-paper px-3.5 py-2.5">
      <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-2 text-xs">
        <span className="font-semibold text-ink">
          最高檢索相關度分數（{CONFIDENCE_LABELS[confidence]}）
        </span>
        <span className="tabular-nums font-bold text-ink">
          {clamped.toFixed(2)}／1.00
        </span>
      </div>
      <div className="w-full" style={{ height: 14 }}>
        <ParentSize debounceTime={50} style={{ height: 14 }}>
          {({ width }) => {
            if (width < 40) return null;
            const xScale = scaleLinear<number>({
              domain: [0, 1],
              range: [0, width],
            });
            return (
              <svg
                width={width}
                height={14}
                role="img"
                aria-label={`最高檢索相關度分數 ${clamped.toFixed(2)}，等級${CONFIDENCE_LABELS[confidence]}`}
              >
                <ChartPatterns prefix={uid} />
                <Bar
                  x={0}
                  y={1}
                  width={width}
                  height={12}
                  fill={CHART_COLORS.ledger}
                  stroke={CHART_COLORS.rule}
                  strokeWidth={1}
                  rx={2}
                />
                <Bar
                  x={0}
                  y={1}
                  width={Math.max(4, xScale(clamped))}
                  height={12}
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
    </div>
  );
}
