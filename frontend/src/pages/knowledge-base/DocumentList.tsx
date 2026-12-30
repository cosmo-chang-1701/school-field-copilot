import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type {
  DocumentStatus,
  DocumentSummary,
  Role,
} from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
import {
  ErrorNotice,
  Loading,
  PlainText,
  StatusBadge,
  StatusLine,
} from "../../components/ui";
import { useReveal } from "../../components/useReveal";
import { useAction, useLoad } from "../../hooks";
import { DOCUMENT_STATUS_LABELS } from "../../labels";

const DOC_STATUS_TONES = {
  active: "good",
  needs_update: "warn",
  archived: "neutral",
} as const;

type Props = {
  role: Role;
  canEdit: boolean;
  documents: {
    data: DocumentSummary[] | null;
    error: unknown;
    loading: boolean;
    reload: () => void;
  };
  onChanged: (updated: DocumentSummary) => void;
};

export function DocumentList({ role, canEdit, documents, onChanged }: Props) {
  const [staleOnly, setStaleOnly] = useState(false);
  const { data, error, loading, reload } = documents;
  const visible = data?.filter((item) => !staleOnly || item.needs_update);
  const [notice, setNotice] = useState<{ id: number; text: string } | null>(
    null,
  );
  // 套用後該文件可能被篩選濾掉，訊息與焦點改放在清單上方。
  const hidden =
    notice !== null && !visible?.some((item) => item.id === notice.id);
  const [listStatusRef, revealListStatus] = useReveal<HTMLParagraphElement>();
  useAnnouncement(notice?.text ?? "");
  useEffect(() => {
    if (hidden) revealListStatus();
  }, [hidden, revealListStatus]);

  function changed(updated: DocumentSummary) {
    setNotice({
      id: updated.id,
      text: `已更新「${updated.title}」的狀態為${DOCUMENT_STATUS_LABELS[updated.status]}`,
    });
    onChanged(updated);
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h3 className="m-0 font-serif text-lg font-bold text-ink">文件清單</h3>
        <label className="flex cursor-pointer items-center gap-2 rounded-[6px] border border-rule bg-sheet px-3 py-1.5 text-sm font-medium text-ink hover:border-muted">
          <input
            type="checkbox"
            checked={staleOnly}
            onChange={(event) => {
              setNotice(null);
              setStaleOnly(event.target.checked);
            }}
          />
          只看待更新文件
        </label>
      </div>
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      <StatusLine ref={listStatusRef}>{hidden && notice.text}</StatusLine>
      {visible && visible.length === 0 && (
        <p className="rounded-[4px] border border-dashed border-rule bg-sheet p-5 text-sm text-muted">
          {staleOnly ? "目前沒有待更新文件。" : "目前沒有文件。"}
        </p>
      )}
      {visible && visible.length > 0 && (
        <ul className="m-0 flex flex-col gap-3 p-0 list-none">
          {visible.map((item) => (
            <DocumentRow
              key={item.id}
              role={role}
              canEdit={canEdit}
              document={item}
              notice={notice?.id === item.id ? notice.text : ""}
              onApply={() => setNotice(null)}
              onChanged={changed}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function DocumentRow({
  role,
  canEdit,
  document,
  notice,
  onApply,
  onChanged,
}: {
  role: Role;
  canEdit: boolean;
  document: DocumentSummary;
  notice: string;
  onApply: () => void;
  onChanged: (updated: DocumentSummary) => void;
}) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<DocumentStatus | null>(null);
  const { busy, error, run } = useAction();
  const [statusRef, revealStatus] = useReveal<HTMLParagraphElement>();
  const value = selected ?? document.status;
  const hintId = `kb-status-hint-${document.id}`;

  function apply() {
    onApply();
    revealStatus();
    void run(async () => {
      const updated = await api.setDocumentStatus(role, document.id, value);
      setSelected(null);
      onChanged(updated);
    });
  }

  return (
    <li className="panel p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h4 className="m-0 font-serif text-base font-bold text-ink">
          {document.title}
        </h4>
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge tone={DOC_STATUS_TONES[document.status]}>
            {DOCUMENT_STATUS_LABELS[document.status]}
          </StatusBadge>
          {document.needs_update && (
            <StatusBadge tone="warn">
              待更新（{document.status === "needs_update" ? "已標記" : "發布日過久"}）
            </StatusBadge>
          )}
        </div>
      </div>

      <dl className="mt-2.5 mb-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
        <div className="flex gap-1">
          <dt className="font-semibold">分類：</dt>
          <dd className="m-0 text-ink">{document.category}</dd>
        </div>
        <div className="flex gap-1">
          <dt className="font-semibold">版本：</dt>
          <dd className="m-0 tabular-nums text-ink">{document.doc_version}</dd>
        </div>
        <div className="flex gap-1">
          <dt className="font-semibold">發布日：</dt>
          <dd className="m-0 tabular-nums text-ink">{document.published_date}</dd>
        </div>
        <div className="flex gap-1">
          <dt className="font-semibold">負責角色：</dt>
          <dd className="m-0 text-ink">{document.owner_role}</dd>
        </div>
      </dl>

      <div className="flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          className={open ? "btn-secondary text-sm" : "btn-ghost text-sm"}
          aria-expanded={open}
          onClick={() => setOpen((current) => !current)}
        >
          檢視：{document.title}
        </button>

        {canEdit && (
          <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
            <label className="flex items-center gap-2 text-xs font-semibold text-muted">
              狀態
              <select
                aria-label={`狀態：${document.title}`}
                aria-describedby={hintId}
                value={value}
                disabled={busy}
                onChange={(event) =>
                  setSelected(event.target.value as DocumentStatus)
                }
                className="w-auto! py-1.5! text-sm font-medium"
              >
                {Object.entries(DOCUMENT_STATUS_LABELS).map(
                  ([option, label]) => (
                    <option key={option} value={option}>
                      {label}
                    </option>
                  ),
                )}
              </select>
            </label>
            <button
              type="button"
              className="btn-secondary text-sm py-1.5!"
              aria-label={`套用狀態：${document.title}`}
              disabled={busy || value === document.status}
              onClick={apply}
            >
              套用
            </button>
          </div>
        )}
      </div>

      {canEdit && (
        <div className="mt-2">
          <p id={hintId} className="m-0 text-xs text-muted">
            封存後不再用於問答
          </p>
          <StatusLine ref={statusRef}>
            {busy ? "套用中…" : error !== null ? "套用失敗" : notice}
          </StatusLine>
          <ErrorNotice error={error} />
        </div>
      )}

      {open && <DocumentContent role={role} id={document.id} />}
    </li>
  );
}

function DocumentContent({ role, id }: { role: Role; id: number }) {
  const { data, error, loading, reload } = useLoad(
    () => api.getDocument(role, id),
    `document-${id}`,
  );
  return (
    <div className="mt-4 rounded-[4px] border border-grid bg-paper p-4">
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      {data && (
        <PlainText
          text={data.content}
          className="font-serif text-[0.95rem] leading-relaxed text-ink"
        />
      )}
    </div>
  );
}
