import { useState } from "react";
import { api } from "../api/client";
import type { MetricsResponse } from "../api/types";
import { useAnnouncement } from "../components/Announcer";
import { DocumentHealthChart } from "../components/charts/DocumentHealthChart";
import { DraftWorkflowChart } from "../components/charts/DraftWorkflowChart";
import { QuestionOutcomeChart } from "../components/charts/QuestionOutcomeChart";
import { UnansweredRankingChart } from "../components/charts/UnansweredRankingChart";
import { RefreshIcon } from "../components/Icons";
import {
  ErrorNotice,
  Loading,
  PageHeader,
  StatusBadge,
  StatusLine,
} from "../components/ui";
import { useReveal } from "../components/useReveal";
import { formatDateTime, formatPercent } from "../format";
import { useLoad } from "../hooks";
import type { PageProps } from "../pageProps";

const METRICS: {
  label: string;
  definition: string;
  accent?: "pine" | "warn" | "default";
  value: (data: MetricsResponse) => string | number;
}[] = [
  {
    label: "本週提問數",
    definition: "過去 7 日內的提問總數，包含被拒答的提問。",
    accent: "default",
    value: (data) => data.questions_last_7_days,
  },
  {
    label: "有引文回答率",
    definition: "累計提問中，回答附有至少一則有效引文的比例。",
    accent: "pine",
    value: (data) => formatPercent(data.cited_answer_rate),
  },
  {
    label: "拒答率",
    definition: "累計提問中，因依據不足而拒答的比例。",
    accent: "default",
    value: (data) => formatPercent(data.refusal_rate),
  },
  {
    label: "草稿核准率",
    definition:
      "累計草稿中，已核准、已自評確認或已匯出者，占這些與已退回草稿合計的比例。",
    accent: "pine",
    value: (data) => formatPercent(data.draft_approval_rate),
  },
  {
    label: "未解問題數",
    definition: "目前仍待處理、尚未結案的未解問題。",
    accent: "warn",
    value: (data) => data.open_unanswered,
  },
  {
    label: "自評省時（分鐘）",
    definition:
      "使用者在回饋與首次匯出時自評的分鐘數累計，未更改時採預設值（回饋 5、匯出 15），是自評值，非實測。",
    accent: "default",
    value: (data) => data.saved_minutes,
  },
];

export function OverviewPage({ role }: PageProps) {
  const [onlyMine, setOnlyMine] = useState(false);
  const scopeKey = onlyMine ? "own" : "all";

  // key 隨範圍改變，useLoad 會清掉舊範圍的數字並忽略遲到的回應。
  const metricsLoad = useLoad(
    () => api.getMetrics(role, !onlyMine),
    `metrics:${scopeKey}`,
  );
  const draftsLoad = useLoad(() => api.listDrafts(role), `overview-drafts:${scopeKey}`);
  const docsLoad = useLoad(() => api.listDocuments(role), `overview-docs:${scopeKey}`);
  const unansweredLoad = useLoad(
    () => api.listUnanswered(role),
    `overview-unanswered:${scopeKey}`,
  );

  const { data, error, loading } = metricsLoad;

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
    metricsLoad.reload();
    draftsLoad.reload();
    docsLoad.reload();
    unansweredLoad.reload();
  }

  const visibleDrafts = draftsLoad.data?.filter((item) => !onlyMine || !item.is_seed) ?? [];
  const visibleDocs = docsLoad.data?.filter((item) => !onlyMine || !item.is_seed) ?? [];
  const visibleUnanswered =
    unansweredLoad.data?.filter((item) => !onlyMine || !item.is_seed) ?? [];

  return (
    <section>
      <PageHeader
        title="總覽看板"
        description={
          data
            ? `資料計算時間：${formatDateTime(data.generated_at)}`
            : "即時彙整校園知識查詢、草稿放行流程與知識庫狀態。"
        }
        actions={
          <>
            <label className="flex cursor-pointer items-center gap-2 rounded-[6px] border border-rule bg-sheet px-3 py-2 text-sm font-medium text-ink hover:border-muted">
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
            <button
              type="button"
              className="btn-secondary text-sm"
              onClick={refresh}
              disabled={loading}
            >
              <RefreshIcon className="h-4 w-4" />
              重新整理
            </button>
          </>
        }
      />

      {/* 資料範圍聲明 */}
      <div className="mb-5 flex flex-wrap items-center gap-2.5 text-sm">
        <StatusBadge tone={onlyMine ? "good" : "neutral"}>
          {onlyMine ? "僅本次操作數據，不含合成資料" : "含合成 demo 數據"}
        </StatusBadge>
        <StatusLine ref={statusRef}>{status}</StatusLine>
      </div>

      {loading && !requested && <Loading />}
      <ErrorNotice error={error} onRetry={refresh} />
      {data && error !== null && (
        <p className="mb-4 text-sm text-muted">
          更新失敗，以下仍是上次成功載入的數字。
        </p>
      )}

      {data && (
        <>
          {/* 帳簿式六項指標帶（暖石細線分隔，避免重複圓角陰影卡片） */}
          <div className="mb-8 border-t-2 border-b border-t-pine border-b-rule bg-sheet">
            <ul className="m-0 grid list-none grid-cols-2 p-0 sm:grid-cols-3 lg:grid-cols-6">
              {METRICS.map((metric, idx) => {
                const valueColor =
                  metric.accent === "pine"
                    ? "text-pine"
                    : metric.accent === "warn" && data.open_unanswered > 0
                      ? "text-ochre"
                      : "text-ink";
                const borderClass = [
                  idx % 2 === 1 ? "border-l border-grid" : "",
                  idx >= 2 ? "border-t border-grid" : "",
                  "sm:border-t-0",
                  idx % 3 !== 0 ? "sm:border-l sm:border-grid" : "sm:border-l-0",
                  idx >= 3 ? "sm:border-t sm:border-grid" : "",
                  "lg:border-t-0",
                  idx !== 0 ? "lg:border-l lg:border-grid" : "lg:border-l-0",
                ]
                  .filter(Boolean)
                  .join(" ");

                return (
                  <li
                    key={metric.label}
                    className={`flex flex-col justify-between p-4 lg:p-4 ${borderClass}`}
                  >
                    <div>
                      <h3 className="m-0 text-xs font-bold text-muted">
                        {metric.label}
                      </h3>
                      <p
                        className={`mt-2 mb-1 font-serif text-[2rem] font-bold leading-none tabular-nums sm:text-[2.15rem] ${valueColor}`}
                      >
                        {metric.value(data)}
                      </p>
                    </div>
                    <p
                      className="mt-2 mb-0 text-[11px] leading-snug text-muted"
                      title={metric.definition}
                    >
                      {metric.definition}
                    </p>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* 非對稱 7 / 5 視覺化分析區 */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <div className="flex flex-col gap-5 lg:col-span-7">
              <div className="panel p-5 sm:p-6">
                <QuestionOutcomeChart
                  citedRate={data.cited_answer_rate}
                  refusalRate={data.refusal_rate}
                />
              </div>

              <div className="panel p-5 sm:p-6">
                {draftsLoad.error !== null ? (
                  <ErrorNotice
                    error={draftsLoad.error}
                    onRetry={draftsLoad.reload}
                    title="草稿分布載入失敗"
                  />
                ) : draftsLoad.loading && !draftsLoad.data ? (
                  <Loading>正在載入草稿統計…</Loading>
                ) : (
                  <DraftWorkflowChart drafts={visibleDrafts} />
                )}
              </div>
            </div>

            <div className="flex flex-col gap-5 lg:col-span-5">
              <div className="panel p-5 sm:p-6">
                {docsLoad.error !== null ? (
                  <ErrorNotice
                    error={docsLoad.error}
                    onRetry={docsLoad.reload}
                    title="文件狀態載入失敗"
                  />
                ) : docsLoad.loading && !docsLoad.data ? (
                  <Loading>正在載入文件狀態…</Loading>
                ) : (
                  <DocumentHealthChart documents={visibleDocs} />
                )}
              </div>

              <div className="panel p-5 sm:p-6">
                {unansweredLoad.error !== null ? (
                  <ErrorNotice
                    error={unansweredLoad.error}
                    onRetry={unansweredLoad.reload}
                    title="未解問題載入失敗"
                  />
                ) : unansweredLoad.loading && !unansweredLoad.data ? (
                  <Loading>正在載入未解問題…</Loading>
                ) : (
                  <UnansweredRankingChart items={visibleUnanswered} />
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
