import { useState } from "react";
import { api } from "../api/client";
import type { MetricsResponse } from "../api/types";
import { useAnnouncement } from "../components/Announcer";
import { ErrorNotice, Loading, StatusLine } from "../components/ui";
import { useReveal } from "../components/useReveal";
import { formatDateTime, formatPercent } from "../format";
import { useLoad } from "../hooks";
import type { PageProps } from "../pageProps";
import "./overview.css";

const METRICS: {
  label: string;
  definition: string;
  value: (data: MetricsResponse) => string | number;
}[] = [
  {
    label: "本週提問數",
    definition: "過去 7 日內的提問總數，包含被拒答的提問。",
    value: (data) => data.questions_last_7_days,
  },
  {
    label: "有引文回答率",
    definition: "累計提問中，回答附有至少一則有效引文的比例。",
    value: (data) => formatPercent(data.cited_answer_rate),
  },
  {
    label: "拒答率",
    definition: "累計提問中，因依據不足而拒答的比例。",
    value: (data) => formatPercent(data.refusal_rate),
  },
  {
    label: "草稿核准率",
    definition:
      "累計草稿中，已核准、已自評確認或已匯出者，占這些與已退回草稿合計的比例。",
    value: (data) => formatPercent(data.draft_approval_rate),
  },
  {
    label: "未解問題數",
    definition: "目前仍待處理、尚未結案的未解問題。",
    value: (data) => data.open_unanswered,
  },
  {
    label: "自評省時（分鐘）",
    definition: "使用者在回饋與首次匯出時自評的分鐘數累計，未更改時採預設值（回饋 5、匯出 15），是自評值，非實測。",
    value: (data) => data.saved_minutes,
  },
];

export function OverviewPage({ role }: PageProps) {
  const [onlyMine, setOnlyMine] = useState(false);
  // key 隨範圍改變，useLoad 會清掉舊範圍的數字並忽略遲到的回應。
  const { data, error, loading, reload } = useLoad(
    () => api.getMetrics(role, !onlyMine),
    onlyMine ? "own" : "all",
  );

  // 只有按下「重新整理」才移焦與播報結果。
  const [requested, setRequested] = useState(false);
  const [statusRef, revealStatus] = useReveal<HTMLParagraphElement>();
  const status = !requested
    ? ""
    : loading
      ? "更新中…"
      : error !== null
        ? "更新失敗"
        : "已更新指標";
  useAnnouncement(requested && !loading ? status : "");

  function refresh() {
    setRequested(true);
    revealStatus();
    reload();
  }

  return (
    <section>
      <h2>總覽看板</h2>
      <label className="check">
        <input
          type="checkbox"
          checked={onlyMine}
          onChange={(event) => {
            setRequested(false);
            setOnlyMine(event.target.checked);
          }}
        />
        僅看本次操作數據
      </label>
      <p>
        <strong>
          {onlyMine ? "僅本次操作數據，不含合成資料" : "含合成 demo 數據"}
        </strong>
      </p>
      <div className="actions overview-toolbar">
        <button type="button" onClick={refresh} disabled={loading}>
          重新整理
        </button>
        {data && (
          <span className="hint">
            計算時間：{formatDateTime(data.generated_at)}
          </span>
        )}
      </div>
      <StatusLine ref={statusRef}>{status}</StatusLine>
      {loading && !requested && <Loading />}
      <ErrorNotice error={error} onRetry={reload} />
      {data && error !== null && (
        <p className="hint">更新失敗，以下仍是上次成功載入的數字。</p>
      )}
      {data && (
        <ul className="card-list">
          {METRICS.map((metric) => (
            <li key={metric.label} className="card">
              <h3>{metric.label}</h3>
              <p className="metric-value">{metric.value(data)}</p>
              <p className="hint">{metric.definition}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
