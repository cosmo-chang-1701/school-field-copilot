import { type Ref, useState } from "react";
import type { AnswerResult, Citation, Role } from "../../api/types";
import { PlainText, StatusBadge } from "../../components/ui";
import { CONFIDENCE_LABELS } from "../../labels";
import { Feedback } from "./Feedback";

const CONFIDENCE_TONES = {
  high: "neutral",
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
    <section className="card" aria-label="回答">
      <h3 ref={headingRef} tabIndex={-1}>
        回答
      </h3>
      <p>
        <strong>問題：</strong>
        {result.query}
      </p>
      {result.refused ? (
        <>
          <StatusBadge tone="warn">拒答</StatusBadge>
          <p>{result.message}</p>
        </>
      ) : (
        <>
          <p>
            <StatusBadge tone={CONFIDENCE_TONES[result.confidence]}>
              檢索相關度：{CONFIDENCE_LABELS[result.confidence]}
            </StatusBadge>{" "}
            <span className="hint">
              依段落與問題的相關度計算，不代表答案正確
            </span>
          </p>
          <ul className="list">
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
                <li key={index}>
                  <PlainText text={sentence.text} />
                  <div className="actions">
                    {cited.map(({ number, key }) => (
                      <button
                        key={key}
                        type="button"
                        aria-expanded={open.has(key)}
                        aria-controls={
                          open.has(key) ? `citation-${key}` : undefined
                        }
                        onClick={() => toggle(key)}
                      >
                        引文 {number}
                      </button>
                    ))}
                  </div>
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
          <p className="hint">引文只代表出處，請自行核對是否回答了您的問題。</p>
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
    <div id={id} className="ask-citation">
      <p>
        <strong>引文 {number}</strong>
      </p>
      <blockquote>
        <PlainText text={citation.quote} />
      </blockquote>
      <p className="hint">文件：{citation.document_title}</p>
      <p className="hint">章節：{citation.section_path}</p>
    </div>
  );
}
