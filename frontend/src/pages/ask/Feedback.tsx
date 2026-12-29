import { useState } from "react";
import { api, ApiError } from "../../api/client";
import type { Rating, Role, SavedMinutes } from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
import { ErrorNotice, StatusLine } from "../../components/ui";
import { useReveal } from "../../components/useReveal";
import { useAction } from "../../hooks";
import { RATING_LABELS, SAVED_MINUTES_OPTIONS } from "../../labels";

export function Feedback({
  questionId,
  refused,
  role,
}: {
  questionId: number;
  refused: boolean;
  role: Role;
}) {
  const [minutes, setMinutes] = useState<SavedMinutes>(5);
  const [done, setDone] = useState("");
  const { busy, error, run } = useAction();
  const [statusRef, revealStatus] = useReveal<HTMLParagraphElement>();
  useAnnouncement(done);

  const ratings: Rating[] = refused
    ? ["unhelpful", "needs_human"]
    : ["helpful", "unhelpful", "needs_human"];

  function send(rating: Rating) {
    revealStatus();
    void run(async () => {
      let message = "已記錄回饋";
      try {
        await api.sendFeedback(role, questionId, {
          rating,
          ...(rating === "helpful" && { saved_minutes: minutes }),
        });
      } catch (caught) {
        // 後端已有紀錄（例如前次回應遺失），不再提供按鈕。
        if (!(caught instanceof ApiError && caught.code === "FEEDBACK_EXISTS"))
          throw caught;
        message = "這筆提問先前已記錄回饋";
      }
      setDone(message);
    });
  }

  return (
    <div className="ask-feedback">
      {!done && !refused && (
        <div className="field">
          <label htmlFor="ask-minutes">自評省時（分鐘）</label>
          <select
            id="ask-minutes"
            aria-describedby="ask-minutes-hint"
            value={minutes}
            disabled={busy}
            onChange={(event) =>
              setMinutes(Number(event.target.value) as SavedMinutes)
            }
          >
            {SAVED_MINUTES_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
          <span id="ask-minutes-hint" className="hint">
            只在選「有幫助」時計入
          </span>
        </div>
      )}
      {!done && (
        <div className="actions">
          {ratings.map((rating) => (
            <button
              key={rating}
              type="button"
              disabled={busy}
              onClick={() => send(rating)}
            >
              {RATING_LABELS[rating]}
            </button>
          ))}
        </div>
      )}
      <StatusLine ref={statusRef}>
        {busy ? "送出中…" : done || (error !== null && "送出失敗")}
      </StatusLine>
      <ErrorNotice error={error} />
    </div>
  );
}
