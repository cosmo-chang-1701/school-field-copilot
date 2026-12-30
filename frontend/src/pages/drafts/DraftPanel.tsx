import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../api/client";
import type { DraftDetail, Role, SavedMinutes } from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
import { CopyIcon, DownloadIcon } from "../../components/Icons";
import {
  CharCount,
  ErrorNotice,
  Loading,
  PlainText,
  StatusLine,
} from "../../components/ui";
import { focusInto, useReveal } from "../../components/useReveal";
import { charCount, formatDateTime } from "../../format";
import { useAction, useLoad } from "../../hooks";
import {
  ACTOR_LABELS,
  DRAFT_TYPE_LABELS,
  SAVED_MINUTES_OPTIONS,
} from "../../labels";
import { DraftStatusBadge, RiskBadge } from "./badges";
import { draftActions, isAgentDraft } from "./rules";

const TITLE_MAX = 120;
const CONTENT_MAX = 20000;
const NOTE_MAX = 1000;

const ACTION_LABELS: Record<string, string> = {
  create: "建立",
  edit: "編輯",
  submit: "送審",
  self_confirm: "自評確認",
  approve: "核准",
  reject: "退回",
  export: "匯出",
};

const CHANGED = "草稿內容已變更，請重新閱讀後再操作";
const STATUS_CHANGED = "草稿狀態已變更，已載入最新版本";
const SUBMITTED_DIFFERENT = "已送審，但內容已被他人修改，請重新閱讀";

type Edits = { title: string; content: string };

type Props = {
  id: number;
  role: Role;
  focusRequest: number;
  justCreated: boolean;
  onDirtyChange: (dirty: boolean) => void;
  onEdit: () => void;
  onChanged: () => void;
};

function roleLabel(role: string): string {
  return ACTOR_LABELS[role] ?? role;
}

/** 與後端匯出規則一致：家長通知，或對象含「家長」時移除參考依據。 */
function omitsReferences(draft: DraftDetail): boolean {
  if (draft.draft_type === "parent_notice") return true;
  return String(draft.input_payload.audience ?? "")
    .normalize("NFKC")
    .replace(/[^\p{L}\p{N}]/gu, "")
    .includes("家長");
}

function download(filename: string, content: string) {
  const url = URL.createObjectURL(
    new Blob([content], { type: "text/markdown;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** 單一草稿的內容與動作；父層須以草稿 id 作為 key。 */
export function DraftPanel({
  id,
  role,
  focusRequest,
  justCreated,
  onDirtyChange,
  onEdit,
  onChanged,
}: Props) {
  const { data, error, loading, reload, setData } = useLoad(
    () => api.getDraft(role, id),
    String(id),
  );
  const [edits, setEdits] = useState<Edits | null>(null);
  const [note, setNote] = useState("");
  const [minutes, setMinutes] = useState<SavedMinutes>(15);
  const [notice, setNotice] = useState("");
  const [lineText, setLineText] = useState<string | null>(null);
  const action = useAction();
  const mounted = useRef(true);
  const [createdNotice, setCreatedNotice] = useState(
    justCreated ? "已建立草稿" : "",
  );
  const [statusRef, revealStatus] = useReveal<HTMLParagraphElement>();
  const titleRef = useRef<HTMLHeadingElement>(null);
  const loadErrorRef = useRef<HTMLDivElement>(null);
  const focusedRef = useRef(0);
  const loaded = data !== null;
  useAnnouncement(createdNotice);
  useAnnouncement(action.busy ? "" : notice);

  // 每次選取只移焦一次，之後的儲存或重新載入不搶焦點。
  useEffect(() => {
    if (focusedRef.current === focusRequest) return;
    const target = loaded ? titleRef.current : loadErrorRef.current;
    if (!target) return;
    focusedRef.current = focusRequest;
    focusInto(target, "start");
  }, [focusRequest, loaded, error]);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const dirty =
    data !== null &&
    edits !== null &&
    (edits.title !== data.title || edits.content !== data.content);

  const noteDirty = data?.status === "pending_review" && note.trim() !== "";
  const unsaved = dirty || noteDirty;

  useEffect(() => {
    onDirtyChange(unsaved);
    return () => onDirtyChange(false);
  }, [unsaved, onDirtyChange]);

  if (data === null) {
    return (
      <section aria-label="草稿內容" className="panel p-6">
        {createdNotice && (
          <p className="mb-2 text-sm font-semibold text-pine">{createdNotice}</p>
        )}
        <ErrorNotice
          error={error}
          ref={loadErrorRef}
          onRetry={() => {
            focusedRef.current = 0;
            reload();
          }}
        />
        {loading && <Loading />}
      </section>
    );
  }

  const draft = data;
  const actions = draftActions(draft, role, dirty);
  const title = edits?.title ?? draft.title;
  const content = edits?.content ?? draft.content;
  const busy = action.busy;
  // EXPORT_EMPTY 重新載入也不會改變結果，不提供重試。
  const conflict =
    action.error instanceof ApiError &&
    action.error.status === 409 &&
    action.error.code !== "EXPORT_EMPTY";

  const invalid: string[] = [];
  if (title.trim() === "") invalid.push("標題不可空白。");
  if (charCount(title) > TITLE_MAX) {
    invalid.push(`標題超過 ${TITLE_MAX} 字上限。`);
  }
  if (content.trim() === "") invalid.push("內文不可空白。");
  if (charCount(content) > CONTENT_MAX) {
    invalid.push(`內文超過 ${CONTENT_MAX} 字上限。`);
  }

  const noteTooLong = charCount(note) > NOTE_MAX;
  const rejection = [...draft.audit_log]
    .reverse()
    .find((entry) => entry.action === "reject");

  function edit(change: Partial<Edits>) {
    onEdit();
    setNotice("");
    setEdits({ title, content, ...change });
  }

  /** 以伺服器版本更新畫面，並讓清單重新載入。 */
  function apply(fresh: DraftDetail) {
    setData(fresh);
    setEdits(null);
    onChanged();
  }

  function start(work: () => Promise<void>) {
    setNotice("");
    setCreatedNotice("");
    revealStatus();
    void action.run(work);
  }

  function save() {
    start(async () => {
      apply(await api.updateDraft(role, id, { title, content }));
      setNotice("已儲存修改");
    });
  }

  function submit() {
    start(async () => {
      const submitted = await api.submitDraft(role, id);
      apply(submitted);
      setNotice(
        submitted.content_version === draft.content_version
          ? "已送審"
          : SUBMITTED_DIFFERENT,
      );
    });
  }

  /** 送出審核或確認；草稿已過時則載入最新版本，由使用者重新操作。 */
  function review(send: () => Promise<DraftDetail>, done: string) {
    start(async () => {
      let reviewed: DraftDetail;
      try {
        reviewed = await send();
      } catch (failure) {
        const code = failure instanceof ApiError ? failure.code : "";
        if (code !== "DRAFT_CHANGED" && code !== "INVALID_TRANSITION") {
          throw failure;
        }
        const latest = await api.getDraft(role, id);
        apply(latest);
        setNotice(
          code === "DRAFT_CHANGED" ||
            latest.content_version !== draft.content_version
            ? CHANGED
            : STATUS_CHANGED,
        );
        return;
      }
      apply(reviewed);
      setNote("");
      setNotice(done);
    });
  }

  function exportAs(format: "md" | "line") {
    start(async () => {
      const result = await api.exportDraft(role, id, {
        format,
        saved_minutes: minutes,
      });
      // 匯出已成功，先更新狀態；稽核紀錄稍後重新取得。
      apply({ ...draft, status: result.status });
      // 途中已切換草稿：不下載、不寫剪貼簿。
      if (!mounted.current) return;
      let message: string;
      if (format === "md") {
        download(result.filename ?? `draft-${id}.md`, result.content);
        message = "已下載 .md";
      } else {
        setLineText(result.content);
        try {
          await navigator.clipboard.writeText(result.content);
          message = "已複製 LINE 純文字";
        } catch {
          message = "無法自動複製，請手動選取下方文字";
        }
      }
      setNotice(message);
      try {
        apply(await api.getDraft(role, id));
      } catch {
        setNotice(`${message}。已匯出，但畫面更新失敗`);
      }
    });
  }

  function discardAndReload() {
    if (dirty && !window.confirm("重新載入會放棄尚未儲存的修改，確定嗎？")) {
      return;
    }
    start(async () => {
      apply(await api.getDraft(role, id));
      setNotice("已載入最新版本");
    });
  }

  return (
    <section
      aria-label="草稿內容"
      className="panel border-t-4 border-t-pine p-5 sm:p-6"
    >
      {/* 標題與狀態列 */}
      <div className="border-b border-rule pb-4">
        <h3
          ref={titleRef}
          tabIndex={-1}
          className="m-0 scroll-mt-14 font-serif text-xl font-bold text-ink outline-none sm:text-2xl"
        >
          {draft.title}
        </h3>
        {createdNotice && (
          <p className="mt-2 mb-0 text-sm font-semibold text-pine">
            {createdNotice}
          </p>
        )}
        <ErrorNotice error={error} onRetry={reload} />
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted">
          <DraftStatusBadge status={draft.status} />
          <RiskBadge risk={draft.risk_level} />
          <span className="rounded-[3px] border border-grid bg-paper px-2 py-0.5 text-ink">
            類型：{DRAFT_TYPE_LABELS[draft.draft_type]}
          </span>
          <span className="rounded-[3px] border border-grid bg-paper px-2 py-0.5 text-ink">
            建立者：{roleLabel(draft.created_by_role)}
          </span>
          <span className="tabular-nums">
            更新時間：{formatDateTime(draft.updated_at)}
          </span>
        </div>
      </div>

      {/* 退回備註提示框 */}
      {draft.status === "rejected" && (
        <div className="mt-4 rounded-[4px] border-2 border-stamp-red bg-red-tint p-4 text-sm text-stamp-red">
          <strong className="mb-1 block font-bold">退回備註：</strong>
          <PlainText
            text={rejection?.note || "（無）"}
            className="text-ink"
          />
        </div>
      )}

      {/* 編輯或唯讀內文區 */}
      <div className="mt-5">
        {actions.edit ? (
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="draft-title" className="text-xs font-bold text-ink">
                草稿標題
              </label>
              <input
                id="draft-title"
                value={title}
                readOnly={busy}
                onChange={(event) => edit({ title: event.target.value })}
                className="text-sm font-semibold"
              />
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="text-xs text-muted">
                  草稿標題用於清單與檔名，修改它不會改動內文。
                </span>
                <CharCount value={title} max={TITLE_MAX} />
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="draft-content"
                className="text-xs font-bold text-ink"
              >
                草稿內文
              </label>
              <textarea
                id="draft-content"
                value={content}
                readOnly={busy}
                onChange={(event) => edit({ content: event.target.value })}
                className="min-h-[14rem] font-serif text-[0.98rem] leading-relaxed"
              />
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="text-xs text-muted">
                  術語替換只在建立時執行。
                </span>
                <CharCount value={content} max={CONTENT_MAX} />
              </div>
            </div>

            {invalid.length > 0 && (
              <p
                id="draft-invalid"
                role="alert"
                className="m-0 rounded-[4px] border border-stamp-red bg-red-tint px-3 py-2 text-xs font-semibold text-stamp-red"
              >
                無法儲存：{invalid.join("")}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <button
                type="button"
                className="btn-primary text-sm"
                disabled={!actions.edit || busy || invalid.length > 0}
                aria-describedby={invalid.length ? "draft-invalid" : undefined}
                onClick={save}
              >
                儲存修改
              </button>
              <button
                type="button"
                className="btn-secondary text-sm"
                disabled={!actions.submit || busy}
                onClick={submit}
              >
                送審
              </button>
              {draft.risk_level === "low" && (
                <button
                  type="button"
                  className="btn-ghost text-sm"
                  disabled={!actions.confirm || busy}
                  aria-describedby={
                    isAgentDraft(draft) ? "draft-agent" : undefined
                  }
                  onClick={() =>
                    review(
                      () =>
                        api.confirmDraft(role, id, {
                          content_version: draft.content_version,
                        }),
                      "已自評確認",
                    )
                  }
                >
                  自評確認
                </button>
              )}
              {dirty && (
                <span className="text-xs font-semibold text-ochre">
                  請先儲存修改
                </span>
              )}
            </div>

            {isAgentDraft(draft) ? (
              <p id="draft-agent" className="m-0 text-xs text-ochre">
                MCP 代理建立的草稿不可自評確認，須送審並由主管核准。
              </p>
            ) : (
              draft.risk_level === "low" &&
              draft.status === "rejected" && (
                <p className="m-0 text-xs text-muted">
                  被退回的草稿須先儲存修改才能自評確認，或直接重新送審。
                </p>
              )
            )}
          </div>
        ) : (
          <div className="rounded-[4px] border border-grid bg-paper p-5">
            <h4 className="m-0 mb-1 text-xs font-bold text-muted">草稿標題</h4>
            <PlainText
              text={draft.title}
              className="mb-4 font-serif text-base font-bold text-ink"
            />
            <h4 className="m-0 mb-1.5 text-xs font-bold text-muted">
              草稿內文
            </h4>
            <PlainText
              text={draft.content}
              className="font-serif text-[0.98rem] leading-relaxed text-ink"
            />
          </div>
        )}
      </div>

      {/* 主管審核區 */}
      {draft.status === "pending_review" && (
        <div className="mt-6 rounded-[4px] border border-ochre bg-ochre-tint/60 p-4 sm:p-5">
          <h4 className="m-0 mb-3 text-sm font-bold text-ink">主管放行審核</h4>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="draft-note" className="text-xs font-bold text-ink">
              審核備註
            </label>
            <textarea
              id="draft-note"
              value={note}
              disabled={!actions.review}
              readOnly={busy}
              onChange={(event) => {
                onEdit();
                setNote(event.target.value);
              }}
              className="min-h-[5.5rem] text-sm"
            />
            <CharCount value={note} max={NOTE_MAX} />
          </div>
          <div className="mt-3 flex flex-wrap gap-2.5">
            <button
              type="button"
              className="btn-primary text-sm"
              disabled={!actions.review || busy || noteTooLong}
              onClick={() =>
                review(
                  () =>
                    api.approveDraft(role, id, {
                      content_version: draft.content_version,
                      note,
                    }),
                  "已核准",
                )
              }
            >
              核准
            </button>
            <button
              type="button"
              className="rounded-[6px] border border-stamp-red bg-sheet px-4 py-2 text-sm font-semibold text-stamp-red hover:bg-red-tint disabled:border-dashed disabled:border-rule disabled:bg-disabled disabled:text-muted"
              disabled={
                !actions.review || busy || noteTooLong || note.trim() === ""
              }
              onClick={() =>
                review(
                  () =>
                    api.rejectDraft(role, id, {
                      content_version: draft.content_version,
                      note,
                    }),
                  "已退回",
                )
              }
            >
              退回
            </button>
          </div>
          <p className="mt-2.5 mb-0 text-xs text-muted">
            {actions.review
              ? "退回必須填寫審核備註。"
              : "核准與退回需將示範角色切換為主管。"}
          </p>
        </div>
      )}

      <StatusLine ref={statusRef}>
        {busy ? "處理中…" : action.error !== null ? "操作失敗" : notice}
      </StatusLine>
      <ErrorNotice
        error={action.error}
        onRetry={conflict ? discardAndReload : undefined}
      />

      {/* 匯出區 */}
      <div className="mt-6 border-t border-rule pt-5">
        <h3 className="m-0 mb-2 text-base font-bold text-ink">匯出</h3>
        {omitsReferences(draft) && (
          <p className="mt-0 mb-3 rounded-[4px] border border-grid bg-paper px-3 py-2 text-xs leading-relaxed text-muted">
            匯出時不含「## 參考依據」下系統附加的引文；若改動該標題、引文格式或出處，或在引文前插入其他標題，引文會一併匯出，請先確認匯出內容。
          </p>
        )}

        <div className="flex flex-wrap items-end gap-4">
          {draft.status !== "exported" && (
            <div className="flex flex-col gap-1">
              <label
                htmlFor="draft-minutes"
                className="text-xs font-bold text-ink"
              >
                自評省時（分鐘）
              </label>
              <div className="flex items-center gap-2">
                <select
                  id="draft-minutes"
                  value={minutes}
                  onChange={(event) =>
                    setMinutes(Number(event.target.value) as SavedMinutes)
                  }
                  className="w-auto! py-1.5! text-sm tabular-nums"
                >
                  {SAVED_MINUTES_OPTIONS.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
                <span className="text-xs text-muted">只有首次匯出計入。</span>
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn-secondary text-sm"
              disabled={!actions.export || busy}
              onClick={() => exportAs("md")}
            >
              <DownloadIcon className="h-4 w-4" />
              下載 .md
            </button>
            <button
              type="button"
              className="btn-ghost text-sm"
              disabled={!actions.export || busy}
              onClick={() => exportAs("line")}
            >
              <CopyIcon className="h-4 w-4" />
              複製 LINE 純文字
            </button>
          </div>
        </div>

        {!actions.export && (
          <p className="mt-2.5 mb-0 text-xs text-muted">
            {isAgentDraft(draft)
              ? "尚未放行，不可匯出：MCP 代理建立的草稿須主管核准。"
              : "尚未放行，不可匯出：高風險草稿須主管核准；低風險草稿須自評確認或核准。"}
          </p>
        )}

        {lineText !== null && (
          <div className="mt-4 flex flex-col gap-1">
            <label htmlFor="draft-line" className="text-xs font-bold text-ink">
              LINE 純文字
            </label>
            <textarea
              id="draft-line"
              value={lineText}
              readOnly
              className="min-h-[8rem] bg-paper text-sm"
            />
          </div>
        )}
      </div>

      {/* 術語替換與引用文件 */}
      <div className="mt-6 grid grid-cols-1 gap-4 border-t border-rule pt-5 sm:grid-cols-2">
        <div className="rounded-[4px] border border-grid bg-paper p-4">
          <h3 className="m-0 mb-2 text-sm font-bold text-ink">術語替換</h3>
          {draft.glossary_replacements.length === 0 ? (
            <p className="m-0 text-xs text-muted">沒有套用術語替換</p>
          ) : (
            <ul className="m-0 flex flex-col gap-1.5 p-0 list-none text-xs text-ink">
              {draft.glossary_replacements.map((item) => (
                <li key={item.from} className="tabular-nums">
                  <span className="text-muted">{item.from}</span>
                  {" → "}
                  <strong className="text-pine">{item.to}</strong>（{item.count} 次）
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-[4px] border border-grid bg-paper p-4">
          <h3 className="m-0 mb-2 text-sm font-bold text-ink">引用文件</h3>
          {draft.source_documents.length === 0 ? (
            <p className="m-0 text-xs text-muted">沒有引用文件</p>
          ) : (
            <ul className="m-0 flex flex-col gap-1.5 pl-4 text-xs text-ink">
              {draft.source_documents.map((document) => (
                <li key={document.id}>{document.title}</li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* 稽核時間軸 */}
      <div className="mt-6 border-t border-rule pt-5">
        <h3 className="m-0 mb-3 text-sm font-bold text-ink">稽核紀錄</h3>
        <ul className="m-0 flex flex-col gap-3 border-l-2 border-rule pl-4 list-none">
          {draft.audit_log.map((entry, index) => (
            <li key={index} className="relative text-sm">
              <span
                aria-hidden="true"
                className={`absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 ${
                  entry.action === "reject"
                    ? "border-stamp-red bg-red-tint"
                    : entry.action === "approve" || entry.action === "export"
                      ? "border-pine bg-pine"
                      : "border-muted bg-sheet"
                }`}
              />
              <div className="flex flex-wrap items-baseline gap-x-2 text-xs">
                <strong className="font-bold text-ink">
                  {ACTION_LABELS[entry.action] ?? entry.action}
                </strong>
                <span className="text-muted">｜{roleLabel(entry.actor_role)}</span>
                <span className="tabular-nums text-muted">
                  ｜{formatDateTime(entry.created_at)}
                </span>
              </div>
              {entry.note && (
                <PlainText
                  text={`備註：${entry.note}`}
                  className="mt-1 rounded-[3px] border border-grid bg-paper px-2.5 py-1.5 text-xs text-ink"
                />
              )}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
