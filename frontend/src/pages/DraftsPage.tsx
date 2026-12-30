import { useCallback, useRef, useState } from "react";
import { api } from "../api/client";
import type { DraftDetail, DraftStatus } from "../api/types";
import { PlusIcon } from "../components/Icons";
import { PageHeader } from "../components/ui";
import { useLoad } from "../hooks";
import type { PageProps } from "../pageProps";
import { CreateForm } from "./drafts/CreateForm";
import { DraftList } from "./drafts/DraftList";
import { DraftPanel } from "./drafts/DraftPanel";

const DISCARD_MESSAGE = "目前草稿有尚未儲存的修改，確定要放棄嗎？";

type LeftTab = "list" | "create";

export function DraftsPage({ role, onDirtyChange }: PageProps) {
  const [status, setStatus] = useState<DraftStatus | "">("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [leftTab, setLeftTab] = useState<LeftTab>("list");
  const list = useLoad(
    () => api.listDrafts(role, status || undefined),
    `drafts:${status}`,
  );
  // 選取或建立草稿時遞增，草稿內容據此移焦到標題。
  const [focusRequest, setFocusRequest] = useState(0);
  const [createdId, setCreatedId] = useState<number | null>(null);
  const dirtyRef = useRef(false);
  const formDirtyRef = useRef(false);
  // 每次編輯加一，用來辨認建立草稿的等待期間是否又改過內容。
  const revisionRef = useRef(0);
  const createRevisionRef = useRef(0);

  // 建立表單在切換草稿時不會清空，只在離開頁面時提醒。
  const reportDirty = useCallback(
    (dirty: boolean) => {
      dirtyRef.current = dirty;
      onDirtyChange(dirty || formDirtyRef.current);
    },
    [onDirtyChange],
  );
  const reportFormDirty = useCallback(
    (dirty: boolean) => {
      formDirtyRef.current = dirty;
      onDirtyChange(dirty || dirtyRef.current);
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
    if (id !== selectedId) {
      if (!canLeaveDraft()) return;
      setSelectedId(id);
      setCreatedId(null);
    }
    setFocusRequest((value) => value + 1);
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
      return false;
    }
    setSelectedId(draft.id);
    setCreatedId(draft.id);
    setLeftTab("list");
    setFocusRequest((value) => value + 1);
    return true;
  }

  return (
    <div>
      <PageHeader
        title="文件草稿"
        description="套用範本起草家長通知、活動紀錄與週報摘要；家長通知與 MCP 代理草稿須經主管核准才可匯出。"
        actions={
          <button
            type="button"
            className={leftTab === "create" ? "btn-secondary text-sm" : "btn-primary text-sm"}
            onClick={() => setLeftTab(leftTab === "create" ? "list" : "create")}
          >
            <PlusIcon className="h-4 w-4" />
            {leftTab === "create" ? "返回草稿清單" : "建立新草稿"}
          </button>
        }
      />

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* 左欄：清單與建立表單切換（保持掛載不遺失未儲存表單內容） */}
        <div className="min-w-0 lg:col-span-5 xl:col-span-4">
          <div
            role="tablist"
            aria-label="草稿工作區"
            className="mb-3 grid grid-cols-2 rounded-[4px] border border-rule bg-ledger p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={leftTab === "list"}
              onClick={() => setLeftTab("list")}
              className={`rounded-[3px] px-3 py-1.5 text-sm font-semibold transition-colors ${
                leftTab === "list"
                  ? "border border-rule bg-sheet text-pine"
                  : "border border-transparent text-muted hover:text-ink"
              }`}
            >
              草稿清單
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={leftTab === "create"}
              onClick={() => setLeftTab("create")}
              className={`rounded-[3px] px-3 py-1.5 text-sm font-semibold transition-colors ${
                leftTab === "create"
                  ? "border border-rule bg-sheet text-pine"
                  : "border border-transparent text-muted hover:text-ink"
              }`}
            >
              建立草稿
            </button>
          </div>

          <div hidden={leftTab !== "list"}>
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

          <div hidden={leftTab !== "create"}>
            <CreateForm
              role={role}
              beforeCreate={beforeCreate}
              onCreated={created}
              onDirtyChange={reportFormDirty}
            />
          </div>
        </div>

        {/* 右欄：選取草稿之檢視、編輯、放行審核與匯出面板 */}
        <div className="min-w-0 lg:col-span-7 xl:col-span-8">
          {selectedId === null ? (
            <section
              aria-label="草稿內容"
              className="panel flex min-h-[260px] flex-col items-center justify-center border-dashed p-8 text-center"
            >
              <p className="m-0 font-serif text-lg font-bold text-ink">
                尚未選取草稿
              </p>
              <p className="mt-2 mb-4 max-w-[38ch] text-sm text-muted">
                請從左側清單點選一份草稿檢視或審核，或建立一份新草稿。
              </p>
              <button
                type="button"
                className="btn-secondary text-sm"
                onClick={() => setLeftTab("create")}
              >
                <PlusIcon className="h-4 w-4" />
                建立草稿
              </button>
            </section>
          ) : (
            <DraftPanel
              key={selectedId}
              id={selectedId}
              role={role}
              focusRequest={focusRequest}
              justCreated={selectedId === createdId}
              onDirtyChange={reportDirty}
              onEdit={countEdit}
              onChanged={list.reload}
            />
          )}
        </div>
      </div>
    </div>
  );
}
