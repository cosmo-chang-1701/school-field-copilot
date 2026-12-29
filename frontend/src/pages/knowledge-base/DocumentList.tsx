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
    <>
      <h3>文件清單</h3>
      <label className="check">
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
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      <StatusLine ref={listStatusRef}>{hidden && notice.text}</StatusLine>
      {visible && visible.length === 0 && (
        <p>{staleOnly ? "目前沒有待更新文件。" : "目前沒有文件。"}</p>
      )}
      {visible && visible.length > 0 && (
        <ul className="list">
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
    </>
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
    <li>
      <h4>{document.title}</h4>
      <dl className="kb-meta">
        <div>
          <dt>分類</dt>
          <dd>{document.category}</dd>
        </div>
        <div>
          <dt>版本</dt>
          <dd>{document.doc_version}</dd>
        </div>
        <div>
          <dt>發布日</dt>
          <dd>{document.published_date}</dd>
        </div>
        <div>
          <dt>負責角色</dt>
          <dd>{document.owner_role}</dd>
        </div>
        <div>
          <dt>狀態</dt>
          <dd>{DOCUMENT_STATUS_LABELS[document.status]}</dd>
        </div>
      </dl>
      {document.needs_update && (
        <p>
          <StatusBadge tone="warn">待更新</StatusBadge>{" "}
          <span className="hint">
            原因：
            {document.status === "needs_update" ? "已標記" : "發布日過久"}
          </span>
        </p>
      )}
      <div className="actions">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          檢視：{document.title}
        </button>
        {canEdit && (
          <>
            <label>
              狀態{" "}
              <select
                aria-label={`狀態：${document.title}`}
                aria-describedby={hintId}
                value={value}
                disabled={busy}
                onChange={(event) =>
                  setSelected(event.target.value as DocumentStatus)
                }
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
              aria-label={`套用狀態：${document.title}`}
              disabled={busy || value === document.status}
              onClick={apply}
            >
              套用
            </button>
          </>
        )}
      </div>
      {canEdit && (
        <>
          <p id={hintId} className="hint">
            封存後不再用於問答
          </p>
          <StatusLine ref={statusRef}>
            {busy ? "套用中…" : error !== null ? "套用失敗" : notice}
          </StatusLine>
          <ErrorNotice error={error} />
        </>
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
    <div className="card">
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      {data && <PlainText text={data.content} />}
    </div>
  );
}
