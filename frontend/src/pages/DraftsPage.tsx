import { useCallback, useRef, useState } from "react";
import { api } from "../api/client";
import type { DraftDetail, DraftStatus } from "../api/types";
import { useLoad } from "../hooks";
import type { PageProps } from "../pageProps";
import { CreateForm } from "./drafts/CreateForm";
import { DraftList } from "./drafts/DraftList";
import { DraftPanel } from "./drafts/DraftPanel";
import "./drafts.css";

const DISCARD_MESSAGE = "目前草稿有尚未儲存的修改，確定要放棄嗎？";

export function DraftsPage({ role, onDirtyChange }: PageProps) {
  const [status, setStatus] = useState<DraftStatus | "">("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const list = useLoad(
    () => api.listDrafts(role, status || undefined),
    `drafts:${status}`,
  );
  const dirtyRef = useRef(false);
  // 每次編輯加一，用來辨認建立草稿的等待期間是否又改過內容。
  const revisionRef = useRef(0);
  const createRevisionRef = useRef(0);

  const reportDirty = useCallback(
    (dirty: boolean) => {
      dirtyRef.current = dirty;
      onDirtyChange(dirty);
    },
    [onDirtyChange],
  );
  const countEdit = useCallback(() => {
    revisionRef.current++;
  }, []);

  function canLeaveDraft() {
    return !dirtyRef.current || window.confirm(DISCARD_MESSAGE);
  }

  function select(id: number) {
    if (id !== selectedId && canLeaveDraft()) setSelectedId(id);
  }

  function beforeCreate() {
    if (!canLeaveDraft()) return false;
    createRevisionRef.current = revisionRef.current;
    return true;
  }

  function created(draft: DraftDetail) {
    setStatus("");
    list.reload();
    // 等待期間又有新修改時再問一次；拒絕則留在原草稿。
    if (revisionRef.current !== createRevisionRef.current && !canLeaveDraft()) {
      return;
    }
    setSelectedId(draft.id);
  }

  return (
    <div>
      <h2>文件草稿</h2>
      <div className="drafts-layout">
        <CreateForm role={role} beforeCreate={beforeCreate} onCreated={created} />
        <DraftList
          drafts={list.data}
          error={list.error}
          loading={list.loading}
          onRetry={list.reload}
          status={status}
          onStatusChange={setStatus}
          selectedId={selectedId}
          onSelect={select}
        />
      </div>
      {selectedId === null ? (
        <section aria-label="草稿內容" className="card">
          <p>請從清單選取草稿，或先建立一份草稿。</p>
        </section>
      ) : (
        <DraftPanel
          key={selectedId}
          id={selectedId}
          role={role}
          onDirtyChange={reportDirty}
          onEdit={countEdit}
          onChanged={list.reload}
        />
      )}
    </div>
  );
}
