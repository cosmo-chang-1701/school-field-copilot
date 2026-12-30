import { type Ref, useState } from "react";
import type { AnswerResult, Citation, Role } from "../../api/types";
import { RelevanceScaleChart } from "../../components/charts/RelevanceScaleChart";
import { PlainText, StatusBadge } from "../../components/ui";
import { CONFIDENCE_LABELS } from "../../labels";
import { Feedback } from "./Feedback";

const CONFIDENCE_TONES = {
  high: "good",
  medium: "neutral",
  low: "warn",
} as const;

export function Answer({
  result,
  role,
  headingRef,
}: {
  result: AnswerResult;
  role: Role;
  headingRef: Ref<HTMLHeadingElement>;
}) {
  // 鍵為「句序:引文 id」，同一引文出現在不同句子時各自展開。
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());

  function toggle(key: string) {
    setOpen((previous) => {
      const next = new Set(previous);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  }

  return (
    <section
      className="panel border-t-4 border-t-pine p-5 sm:p-6"
      aria-label="回答"
    >
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3 border-b border-grid pb-4">
        <div>
          <h3
            ref={headingRef}
            tabIndex={-1}
            className="m-0 scroll-mt-14 font-serif text-xl font-bold text-ink outline-none"
          >
            回答
          </h3>
          <p className="mt-1.5 mb-0 text-sm text-ink">
            <strong className="font-semibold text-muted">問題：</strong>
            {result.query}
          </p>
        </div>
        {result.refused ? (
          <StatusBadge tone="warn">拒答</StatusBadge>
        ) : (
          <StatusBadge tone={CONFIDENCE_TONES[result.confidence]}>
            檢索相關度：{CONFIDENCE_LABELS[result.confidence]}
          </StatusBadge>
        )}
      </div>

      {result.refused ? (
        <div className="rounded-[4px] border border-dashed border-ochre bg-ochre-tint p-4 text-sm text-ink">
          <p className="m-0 font-medium leading-relaxed">{result.message}</p>
        </div>
      ) : (
        <>
          <p className="m-0 text-xs text-muted">
            依段落與問題的相關度計算，不代表答案正確
          </p>
          <RelevanceScaleChart
            score={result.top_score}
            confidence={result.confidence}
          />

          <ul className="m-0 mt-5 divide-y divide-grid p-0 list-none">
            {result.sentences.map((sentence, index) => {
              const cited = result.citations
                .map((citation, order) => ({
                  citation,
                  number: order + 1,
                  key: `${index}:${citation.id}`,
                }))
                .filter(({ citation }) =>
                  sentence.citation_ids.includes(citation.id),
                );
              return (
                <li key={index} className="py-4 first:pt-0 last:pb-0">
                  <PlainText
                    text={sentence.text}
                    className="text-base leading-relaxed text-ink"
                  />
                  {cited.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      {cited.map(({ number, key }) => {
                        const expanded = open.has(key);
                        return (
                          <button
                            key={key}
                            type="button"
                            aria-expanded={expanded}
                            aria-controls={
                              expanded ? `citation-${key}` : undefined
                            }
                            onClick={() => toggle(key)}
                            className={`rounded-[4px] border px-2.5 py-1 text-xs font-semibold transition-colors ${
                              expanded
                                ? "border-pine bg-pine text-sheet"
                                : "border-pine bg-pine-tint text-pine hover:bg-pine hover:text-sheet"
                            }`}
                          >
                            引文 {number}
                          </button>
                        );
                      })}
                    </div>
                  )}
                  {cited
                    .filter(({ key }) => open.has(key))
                    .map(({ citation, number, key }) => (
                      <CitationDetail
                        key={key}
                        id={`citation-${key}`}
                        number={number}
                        citation={citation}
                      />
                    ))}
                </li>
              );
            })}
          </ul>

          <p className="mt-4 mb-0 border-t border-grid pt-3 text-xs text-muted">
            引文只代表出處，請自行核對是否回答了您的問題。
          </p>
        </>
      )}

      {result.question_id !== null && (
        <Feedback
          questionId={result.question_id}
          refused={result.refused}
          role={role}
        />
      )}
    </section>
  );
}

function CitationDetail({
  id,
  number,
  citation,
}: {
  id: string;
  number: number;
  citation: Citation;
}) {
  return (
    <div
      id={id}
      className="mt-3 rounded-r-[4px] border-l-4 border-pine bg-paper px-4 py-3"
    >
      <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-2 text-xs">
        <strong className="font-bold text-pine">引文 {number}</strong>
        <span className="text-muted">文件：{citation.document_title}</span>
      </div>
      <blockquote className="m-0 border-0 p-0 font-serif text-[0.95rem] leading-relaxed text-ink">
        <PlainText text={citation.quote} />
      </blockquote>
      <p className="mt-2 mb-0 text-xs text-muted">
        章節：{citation.section_path}
      </p>
    </div>
  );
}
