import { type FormEvent, useState } from "react";
import { api } from "../api/client";
import type { AnswerResult } from "../api/types";
import { CharCount, ErrorNotice, Loading } from "../components/ui";
import { charCount } from "../format";
import { useAction } from "../hooks";
import type { PageProps } from "../pageProps";
import { Answer } from "./ask/Answer";
import "./ask.css";

const MAX_CHARS = 500;

const EXAMPLES = [
  { query: "家庭照顧假一年有幾天？會算在事假裡嗎？" },
  { query: "收據上只寫材料費，這樣可以核銷嗎？" },
  { query: "早上的導護輪值是怎麼排的？", note: "知識庫沒有答案的示範" },
];

export function AskPage({ role }: PageProps) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<AnswerResult | null>(null);
  // 每次提問遞增，讓引文展開與回饋狀態隨新回答重置。
  const [round, setRound] = useState(0);
  const { busy, error, run } = useAction();

  const canSubmit =
    !busy && query.trim() !== "" && charCount(query) <= MAX_CHARS;

  function ask(text: string) {
    void run(async () => {
      setResult(null);
      setRound((value) => value + 1);
      setResult(await api.askQuestion(role, text.trim()));
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (canSubmit) ask(query);
  }

  return (
    <section>
      <h2>問知識庫</h2>
      <form className="form" onSubmit={submit}>
        <div className="field">
          <label htmlFor="ask-query">輸入問題</label>
          <textarea
            id="ask-query"
            aria-describedby="ask-query-count"
            value={query}
            disabled={busy}
            onChange={(event) => setQuery(event.target.value)}
          />
          <CharCount id="ask-query-count" value={query} max={MAX_CHARS} />
        </div>
        <div className="actions">
          <button type="submit" className="btn-primary" disabled={!canSubmit}>
            提問
          </button>
        </div>
      </form>

      <h3>範例問題</h3>
      <ul className="ask-examples">
        {EXAMPLES.map((example) => (
          <li key={example.query}>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setQuery(example.query);
                ask(example.query);
              }}
            >
              {example.query}
            </button>
            {example.note && <span className="hint">{example.note}</span>}
          </li>
        ))}
      </ul>

      {busy && (
        <Loading>正在查詢知識庫…首次使用需下載模型，可能要等幾分鐘</Loading>
      )}
      <ErrorNotice error={error} />
      {/* 常駐於 DOM，內容變動時螢幕報讀器才會播報。 */}
      <p className="ask-sr-only" role="status">
        {result && "已取得回答"}
      </p>
      {result && <Answer key={round} result={result} role={role} />}
    </section>
  );
}
