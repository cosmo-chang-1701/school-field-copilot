import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, ApiError } from "../../api/client";
import type {
  DocumentSummary,
  Role,
  UnansweredClose,
  UnansweredQuestion,
  UnansweredStatus,
} from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
import {
  CharCount,
  ErrorNotice,
  Loading,
  PlainText,
  StatusBadge,
  StatusLine,
} from "../../components/ui";
import { useReveal } from "../../components/useReveal";
import { charCount, formatDateTime } from "../../format";
import { useAction, useLoad } from "../../hooks";
import { UNANSWERED_STATUS_LABELS } from "../../labels";

const NOTE_MAX = 1000;

type CloseDraft = { note: string; documentId: string };
const EMPTY_DRAFT: CloseDraft = { note: "", documentId: "" };

const TONES = { open: "warn", resolved: "good", dismissed: "neutral" } as const;

type Props = {
  role: Role;
  canEdit: boolean;
  documents: DocumentSummary[];
  onDirtyChange: (dirty: boolean) => void;
};

export function Unanswered({ role, canEdit, documents, onDirtyChange }: Props) {
  const [filter, setFilter] = useState<UnansweredStatus | "">("open");
  // 輸入中的處理內容放在清單之外，切換篩選或角色時不會遺失。
  const [drafts, setDrafts] = useState<Record<number, CloseDraft>>({});
  const { data, error, loading, reload, setData } = useLoad(
    () => api.listUnanswered(role, filter || undefined),
    `unanswered-${filter}`,
  );
  const [updated, setUpdated] = useState(false);
  // 已被他人結案的項目重新載入後可能從清單消失，錯誤要顯示在清單之外。
  const [conflict, setConflict] = useState<ApiError | null>(null);
  const [statusRef, revealStatus] = useReveal<HTMLParagraphElement>();
  useAnnouncement(updated ? "已更新問題狀態" : "");
  const dataRef = useRef(data);
  useLayoutEffect(() => {
    dataRef.current = data;
  });

  const dirty = Object.values(drafts).some(
    (draft) => draft.note !== "" || draft.documentId !== "",
  );
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);

  function discardDraft(id: number) {
    setDrafts((previous) => {
      const next = { ...previous };
      delete next[id];
      return next;
    });
  }

  function clearNotices() {
    setUpdated(false);
    setConflict(null);
  }

  function handleAlreadyClosed(item: UnansweredQuestion, cause: ApiError) {
    discardDraft(item.id);
    revealStatus();
    setConflict(
      new ApiError(cause.status, cause.code, `「${item.query}」：${cause.message}`),
    );
    reload();
  }

  function handleClosed(closed: UnansweredQuestion) {
    discardDraft(closed.id);
    revealStatus();
    setUpdated(true);
    const current = dataRef.current;
    if (current) {
      setData(
        current
          .map((item) => (item.id === closed.id ? closed : item))
          .filter((item) => !filter || item.status === filter),
      );
    }
    reload();
  }

  return (
    <>
      <h3>未解問題</h3>
      <div className="field">
        <label htmlFor="kb-unanswered-status">問題狀態</label>
        <select
          id="kb-unanswered-status"
          value={filter}
          onChange={(event) =>
            setFilter(event.target.value as UnansweredStatus | "")
          }
        >
          {Object.entries(UNANSWERED_STATUS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
          <option value="">全部</option>
        </select>
      </div>
      <StatusLine ref={statusRef}>
        {updated ? "已更新問題狀態" : conflict !== null && "處理失敗"}
      </StatusLine>
      <ErrorNotice error={conflict} />
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      {data && data.length === 0 && <p>沒有符合條件的問題。</p>}
      {data && data.length > 0 && (
        <ul className="list">
          {data.map((item) => (
            <QuestionRow
              key={item.id}
              role={role}
              canEdit={canEdit}
              item={item}
              documents={documents}
              draft={drafts[item.id] ?? EMPTY_DRAFT}
              onDraftChange={(draft) =>
                setDrafts((previous) => ({ ...previous, [item.id]: draft }))
              }
              onSubmit={clearNotices}
              onClosed={handleClosed}
              onAlreadyClosed={handleAlreadyClosed}
            />
          ))}
        </ul>
      )}
    </>
  );
}

function QuestionRow({
  role,
  canEdit,
  item,
  documents,
  draft,
  onDraftChange,
  onSubmit,
  onClosed,
  onAlreadyClosed,
}: {
  role: Role;
  canEdit: boolean;
  item: UnansweredQuestion;
  documents: DocumentSummary[];
  draft: CloseDraft;
  onDraftChange: (draft: CloseDraft) => void;
  onSubmit: () => void;
  onClosed: (closed: UnansweredQuestion) => void;
  onAlreadyClosed: (item: UnansweredQuestion, cause: ApiError) => void;
}) {
  const { busy, error, run } = useAction();
  const [rowStatusRef, revealRowStatus] = useReveal<HTMLParagraphElement>();
  const privacyId = `kb-note-privacy-${item.id}`;
  const noteId = `kb-note-${item.id}`;
  const documentId = `kb-linked-${item.id}`;

  function close(status: UnansweredClose["status"]) {
    revealRowStatus();
    void run(async () => {
      const note = draft.note.trim();
      if (charCount(note) > NOTE_MAX) {
        throw new ApiError(
          0,
          "CLIENT_VALIDATION",
          `處理說明最多 ${NOTE_MAX} 字。`,
        );
      }
      const body: UnansweredClose = { status };
      if (note) body.resolution_note = note;
      if (draft.documentId) body.linked_document_id = Number(draft.documentId);
      onSubmit();
      try {
        onClosed(await api.closeUnanswered(role, item.id, body));
      } catch (caught) {
        if (
          !(caught instanceof ApiError) ||
          caught.code !== "UNANSWERED_ALREADY_CLOSED"
        ) {
          throw caught;
        }
        onAlreadyClosed(item, caught);
      }
    });
  }

  return (
    <li>
      <PlainText text={item.query} />
      <p>
        <StatusBadge tone={TONES[item.status]}>
          {UNANSWERED_STATUS_LABELS[item.status]}
        </StatusBadge>{" "}
        <span className="hint">
          詢問 {item.ask_count} 次｜更新時間 {formatDateTime(item.updated_at)}
        </span>
      </p>
      {item.status !== "open" && (
        <>
          <PlainText text={`處理說明：${item.resolution_note || "（未填）"}`} />
          <p>關聯文件：{item.linked_document_title ?? "（無）"}</p>
        </>
      )}
      {canEdit && item.status === "open" && (
        <form
          className="form"
          aria-label={`處理：${item.query}`}
          onSubmit={(event) => event.preventDefault()}
        >
          <div className="field">
            <label htmlFor={noteId}>處理說明</label>
            <textarea
              id={noteId}
              aria-describedby={privacyId}
              value={draft.note}
              disabled={busy}
              onChange={(event) =>
                onDraftChange({ ...draft, note: event.target.value })
              }
            />
            <span id={privacyId} className="hint">
              請勿填寫真實姓名等個資；處理說明會被記錄
            </span>
            <CharCount value={draft.note} max={NOTE_MAX} />
          </div>
          <div className="field">
            <label htmlFor={documentId}>關聯文件（選填）</label>
            <select
              id={documentId}
              value={draft.documentId}
              disabled={busy}
              onChange={(event) =>
                onDraftChange({ ...draft, documentId: event.target.value })
              }
            >
              <option value="">不關聯</option>
              {documents.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.title}
                  {document.status === "archived" && "（已封存）"}
                </option>
              ))}
            </select>
          </div>
          <StatusLine ref={rowStatusRef}>
            {busy ? "處理中…" : error !== null && "處理失敗"}
          </StatusLine>
          <ErrorNotice error={error} />
          <div className="actions">
            <button
              type="button"
              className="btn-primary"
              disabled={busy}
              onClick={() => close("resolved")}
            >
              標記已解決
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => close("dismissed")}
            >
              不處理
            </button>
          </div>
        </form>
      )}
    </li>
  );
}
