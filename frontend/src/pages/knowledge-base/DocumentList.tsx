import { useState } from "react";
import { api } from "../../api/client";
import type {
  DocumentStatus,
  DocumentSummary,
  Role,
} from "../../api/types";
import {
  ErrorNotice,
  Loading,
  PlainText,
  StatusBadge,
} from "../../components/ui";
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

  return (
    <>
      <h3>文件清單</h3>
      <label className="check">
        <input
          type="checkbox"
          checked={staleOnly}
          onChange={(event) => setStaleOnly(event.target.checked)}
        />
        只看待更新文件
      </label>
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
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
              onChanged={onChanged}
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
  onChanged,
}: {
  role: Role;
  canEdit: boolean;
  document: DocumentSummary;
  onChanged: (updated: DocumentSummary) => void;
}) {
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState<DocumentStatus | null>(null);
  const { busy, error, run } = useAction();

  function changeStatus(status: DocumentStatus) {
    void run(async () => {
      setPending(status);
      try {
        onChanged(await api.setDocumentStatus(role, document.id, status));
      } finally {
        // 失敗時選單回到原狀態。
        setPending(null);
      }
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
          <label>
            狀態{" "}
            <select
              aria-label={`狀態：${document.title}`}
              value={pending ?? document.status}
              disabled={busy}
              onChange={(event) =>
                changeStatus(event.target.value as DocumentStatus)
              }
            >
              {Object.entries(DOCUMENT_STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {canEdit && <ErrorNotice error={error} />}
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
