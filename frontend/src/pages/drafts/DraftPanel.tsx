import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../api/client";
import type { DraftDetail, Role, SavedMinutes } from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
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
      <section aria-label="草稿內容" className="card">
        {createdNotice && <p>{createdNotice}</p>}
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
    <section aria-label="草稿內容" className="card">
      <h3 ref={titleRef} tabIndex={-1}>
        {draft.title}
      </h3>
      {createdNotice && <p>{createdNotice}</p>}
      <ErrorNotice error={error} onRetry={reload} />
      <p className="drafts-meta">
        <DraftStatusBadge status={draft.status} />
        <RiskBadge risk={draft.risk_level} />
        <span>類型：{DRAFT_TYPE_LABELS[draft.draft_type]}</span>
        <span>建立者：{roleLabel(draft.created_by_role)}</span>
        <span>更新時間：{formatDateTime(draft.updated_at)}</span>
      </p>
      {draft.status === "rejected" && (
        <div className="drafts-rejection">
          <strong>退回備註：</strong>
          <PlainText text={rejection?.note || "（無）"} />
        </div>
      )}

      {actions.edit ? (
        <div className="form">
          <div className="field">
            <label htmlFor="draft-title">草稿標題</label>
            <input
              id="draft-title"
              value={title}
              readOnly={busy}
              onChange={(event) => edit({ title: event.target.value })}
            />
            <CharCount value={title} max={TITLE_MAX} />
            <span className="hint">
              草稿標題用於清單與檔名，修改它不會改動內文。
            </span>
          </div>
          <div className="field">
            <label htmlFor="draft-content">草稿內文</label>
            <textarea
              id="draft-content"
              className="drafts-content"
              value={content}
              readOnly={busy}
              onChange={(event) => edit({ content: event.target.value })}
            />
            <CharCount value={content} max={CONTENT_MAX} />
            <span className="hint">術語替換只在建立時執行。</span>
          </div>
          {invalid.length > 0 && (
            <p id="draft-invalid" role="alert">
              無法儲存：{invalid.join("")}
            </p>
          )}
          <div className="actions">
            <button
              type="button"
              className="btn-primary"
              disabled={!actions.edit || busy || invalid.length > 0}
              aria-describedby={invalid.length ? "draft-invalid" : undefined}
              onClick={save}
            >
              儲存修改
            </button>
            <button type="button" disabled={!actions.submit || busy} onClick={submit}>
              送審
            </button>
            {draft.risk_level === "low" && (
              <button
                type="button"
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
          </div>
          {dirty && <p>請先儲存修改</p>}
          {isAgentDraft(draft) ? (
            <p id="draft-agent" className="hint">
              MCP 代理建立的草稿不可自評確認，須送審並由主管核准。
            </p>
          ) : (
            draft.risk_level === "low" &&
            draft.status === "rejected" && (
              <p className="hint">
                被退回的草稿須先儲存修改才能自評確認，或直接重新送審。
              </p>
            )
          )}
        </div>
      ) : (
        <>
          <h4>草稿標題</h4>
          <PlainText text={draft.title} />
          <h4>草稿內文</h4>
          <PlainText text={draft.content} />
        </>
      )}

      {draft.status === "pending_review" && (
        <div className="form">
          <div className="field">
            <label htmlFor="draft-note">審核備註</label>
            <textarea
              id="draft-note"
              value={note}
              disabled={!actions.review}
              readOnly={busy}
              onChange={(event) => {
                onEdit();
                setNote(event.target.value);
              }}
            />
            <CharCount value={note} max={NOTE_MAX} />
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn-primary"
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
          <p className="hint">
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

      <h3>匯出</h3>
      {omitsReferences(draft) && (
        <p className="hint">
          匯出時不含「## 參考依據」下系統附加的引文；若改動該標題、引文格式或出處，或在引文前插入其他標題，引文會一併匯出，請先確認匯出內容。
        </p>
      )}
      {draft.status !== "exported" && (
        <div className="field">
          <label htmlFor="draft-minutes">自評省時（分鐘）</label>
          <select
            id="draft-minutes"
            value={minutes}
            onChange={(event) =>
              setMinutes(Number(event.target.value) as SavedMinutes)
            }
          >
            {SAVED_MINUTES_OPTIONS.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <span className="hint">只有首次匯出計入。</span>
        </div>
      )}
      <div className="actions">
        <button
          type="button"
          disabled={!actions.export || busy}
          onClick={() => exportAs("md")}
        >
          下載 .md
        </button>
        <button
          type="button"
          disabled={!actions.export || busy}
          onClick={() => exportAs("line")}
        >
          複製 LINE 純文字
        </button>
      </div>
      {!actions.export && (
        <p className="hint">
          {isAgentDraft(draft)
            ? "尚未放行，不可匯出：MCP 代理建立的草稿須主管核准。"
            : "尚未放行，不可匯出：高風險草稿須主管核准；低風險草稿須自評確認或核准。"}
        </p>
      )}

      {lineText !== null && (
        <div className="field">
          <label htmlFor="draft-line">LINE 純文字</label>
          <textarea id="draft-line" value={lineText} readOnly />
        </div>
      )}

      <h3>術語替換</h3>
      {draft.glossary_replacements.length === 0 ? (
        <p>沒有套用術語替換</p>
      ) : (
        <ul>
          {draft.glossary_replacements.map((item) => (
            <li key={item.from}>
              {item.from} → {item.to}（{item.count} 次）
            </li>
          ))}
        </ul>
      )}

      <h3>引用文件</h3>
      {draft.source_documents.length === 0 ? (
        <p>沒有引用文件</p>
      ) : (
        <ul>
          {draft.source_documents.map((document) => (
            <li key={document.id}>{document.title}</li>
          ))}
        </ul>
      )}

      <h3>稽核紀錄</h3>
      <ul className="list">
        {draft.audit_log.map((entry, index) => (
          <li key={index}>
            <strong>{ACTION_LABELS[entry.action] ?? entry.action}</strong>｜
            {roleLabel(entry.actor_role)}｜{formatDateTime(entry.created_at)}
            {entry.note && <PlainText text={`備註：${entry.note}`} />}
          </li>
        ))}
      </ul>
    </section>
  );
}
