import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../api/client";
import type { Role } from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
import { CharCount, ErrorNotice, StatusLine } from "../../components/ui";
import { useReveal } from "../../components/useReveal";
import { charCount } from "../../format";
import { useAction } from "../../hooks";

const MAX_BYTES = 1024 * 1024;
const TITLE_MAX = 200;
const FIELD_MAX = 100;

const EMPTY_SHARED = {
  category: "",
  owner_role: "",
  doc_version: "",
  published_date: "",
};
const EMPTY_PASTE = { title: "", content: "" };

const SHARED_TEXT_FIELDS = [
  ["category", "分類"],
  ["owner_role", "負責角色"],
  ["doc_version", "版本"],
] as const;

function invalid(message: string): ApiError {
  return new ApiError(0, "CLIENT_VALIDATION", message);
}

function checkTitle(title: string) {
  if (charCount(title.trim().replace(/\s+/g, " ")) > TITLE_MAX) {
    throw invalid(`文件標題最多 ${TITLE_MAX} 字。`);
  }
}

type Props = {
  role: Role;
  canEdit: boolean;
  onCreated: () => void;
  onDirtyChange: (dirty: boolean) => void;
};

export function NewDocument({ role, canEdit, onCreated, onDirtyChange }: Props) {
  const [shared, setShared] = useState(EMPTY_SHARED);
  const [file, setFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [paste, setPaste] = useState(EMPTY_PASTE);
  const [added, setAdded] = useState<{
    form: "upload" | "paste";
    title: string;
  } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const dateRef = useRef<HTMLInputElement>(null);
  const uploading = useAction();
  const pasting = useAction();
  const busy = uploading.busy || pasting.busy;
  const [uploadStatusRef, revealUpload] = useReveal<HTMLParagraphElement>();
  const [pasteStatusRef, revealPaste] = useReveal<HTMLParagraphElement>();
  useAnnouncement(added ? `已新增：${added.title}` : "");

  const dirty =
    file !== null ||
    [uploadTitle, ...Object.values(paste), ...Object.values(shared)].some(
      (value) => value !== "",
    );
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);

  /** 只回傳有填寫的共用欄位。 */
  function sharedValues(): Record<string, string> {
    for (const [name, label] of SHARED_TEXT_FIELDS) {
      if (charCount(shared[name].trim()) > FIELD_MAX) {
        throw invalid(`${label}最多 ${FIELD_MAX} 字。`);
      }
    }
    if (dateRef.current?.validity.badInput) {
      throw invalid("發布日期不完整或格式錯誤。");
    }
    return Object.fromEntries(
      Object.entries(shared)
        .map(([name, value]) => [name, value.trim()])
        .filter(([, value]) => value !== ""),
    );
  }

  function submitUpload(event: FormEvent) {
    event.preventDefault();
    revealUpload();
    void uploading.run(async () => {
      setAdded(null);
      if (!file) throw invalid("請先選擇檔案。");
      if (!/\.(md|txt)$/i.test(file.name)) {
        throw invalid("只接受 .md 或 .txt 檔案。");
      }
      if (file.size > MAX_BYTES) throw invalid("檔案超過 1 MB 上限。");
      checkTitle(uploadTitle);
      const form = new FormData();
      form.append("file", file);
      if (uploadTitle.trim()) form.append("title", uploadTitle);
      for (const [name, value] of Object.entries(sharedValues())) {
        form.append(name, value);
      }
      const created = await api.uploadDocument(role, form);
      setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      setUploadTitle("");
      setShared(EMPTY_SHARED);
      setAdded({ form: "upload", title: created.title });
      onCreated();
    });
  }

  function submitPaste(event: FormEvent) {
    event.preventDefault();
    revealPaste();
    void pasting.run(async () => {
      setAdded(null);
      if (!paste.title.trim()) throw invalid("請填寫文件標題。");
      checkTitle(paste.title);
      if (!paste.content.trim()) throw invalid("請填寫文件內容。");
      if (new TextEncoder().encode(paste.content).length > MAX_BYTES) {
        throw invalid("文件內容超過 1 MB 上限。");
      }
      const created = await api.pasteDocument(role, {
        ...paste,
        ...sharedValues(),
      });
      setPaste(EMPTY_PASTE);
      setShared(EMPTY_SHARED);
      setAdded({ form: "paste", title: created.title });
      onCreated();
    });
  }

  return (
    <div>
      <h3 className="m-0 mb-2 font-serif text-lg font-bold text-ink">
        新增文件
      </h3>
      {!canEdit && (
        <p className="m-0 text-sm text-muted">
          新增文件需切換為行政人員或主管。
        </p>
      )}
      {canEdit && (
        <div className="flex flex-col gap-5">
          <p className="m-0 text-xs text-muted">
            本站為示範用途，請勿上傳或貼上任何真實個人資料。
          </p>

          <fieldset
            className="panel m-0 p-4 sm:p-5"
            disabled={busy}
          >
            <legend className="px-1 text-xs font-bold text-muted">
              選填欄位（上傳與貼上共用）
            </legend>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {SHARED_TEXT_FIELDS.map(([name, label]) => (
                <div className="flex flex-col gap-1" key={name}>
                  <label
                    htmlFor={`kb-${name}`}
                    className="text-xs font-bold text-ink"
                  >
                    {label}
                  </label>
                  <input
                    id={`kb-${name}`}
                    value={shared[name]}
                    onChange={(event) =>
                      setShared({ ...shared, [name]: event.target.value })
                    }
                    className="text-sm"
                  />
                  <CharCount value={shared[name]} max={FIELD_MAX} />
                </div>
              ))}
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="kb-published-date"
                  className="text-xs font-bold text-ink"
                >
                  發布日期
                </label>
                <input
                  id="kb-published-date"
                  type="date"
                  ref={dateRef}
                  value={shared.published_date}
                  onChange={(event) =>
                    setShared({ ...shared, published_date: event.target.value })
                  }
                  className="text-sm tabular-nums"
                />
              </div>
            </div>
          </fieldset>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <form
              className="panel flex flex-col gap-4 p-5"
              aria-label="上傳檔案"
              onSubmit={submitUpload}
            >
              <h4 className="m-0 text-sm font-bold text-ink">上傳檔案</h4>
              <div className="flex flex-col gap-1">
                <label htmlFor="kb-file" className="text-xs font-bold text-ink">
                  選擇檔案（.md 或 .txt，1 MB 以內）
                </label>
                <input
                  id="kb-file"
                  type="file"
                  accept=".md,.txt"
                  ref={fileRef}
                  disabled={busy}
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                  className="text-sm"
                />
                {file && (
                  <span className="text-xs text-pine">
                    目前已選擇：{file.name}
                  </span>
                )}
              </div>
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="kb-upload-title"
                  className="text-xs font-bold text-ink"
                >
                  文件標題
                </label>
                <input
                  id="kb-upload-title"
                  aria-describedby="kb-upload-title-hint"
                  value={uploadTitle}
                  disabled={busy}
                  onChange={(event) => setUploadTitle(event.target.value)}
                  className="text-sm"
                />
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span
                    id="kb-upload-title-hint"
                    className="text-xs text-muted"
                  >
                    選填；未填時使用檔名。
                  </span>
                  <CharCount value={uploadTitle} max={TITLE_MAX} />
                </div>
              </div>
              <StatusLine ref={uploadStatusRef}>
                {uploading.busy
                  ? "上傳中…"
                  : uploading.error !== null
                    ? "新增失敗"
                    : added?.form === "upload" && `已新增：${added.title}`}
              </StatusLine>
              <ErrorNotice error={uploading.error} />
              <div className="mt-auto">
                <button type="submit" className="btn-primary text-sm" disabled={busy}>
                  上傳檔案
                </button>
              </div>
            </form>

            <form
              className="panel flex flex-col gap-4 p-5"
              aria-label="貼上文字"
              onSubmit={submitPaste}
            >
              <h4 className="m-0 text-sm font-bold text-ink">貼上文字</h4>
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="kb-paste-title"
                  className="text-xs font-bold text-ink"
                >
                  文件標題
                </label>
                <input
                  id="kb-paste-title"
                  required
                  value={paste.title}
                  disabled={busy}
                  onChange={(event) =>
                    setPaste({ ...paste, title: event.target.value })
                  }
                  className="text-sm"
                />
                <CharCount value={paste.title} max={TITLE_MAX} />
              </div>
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="kb-paste-content"
                  className="text-xs font-bold text-ink"
                >
                  文件內容
                </label>
                <textarea
                  id="kb-paste-content"
                  required
                  value={paste.content}
                  disabled={busy}
                  onChange={(event) =>
                    setPaste({ ...paste, content: event.target.value })
                  }
                  className="min-h-[8rem] text-sm"
                />
              </div>
              <StatusLine ref={pasteStatusRef}>
                {pasting.busy
                  ? "新增中…"
                  : pasting.error !== null
                    ? "新增失敗"
                    : added?.form === "paste" && `已新增：${added.title}`}
              </StatusLine>
              <ErrorNotice error={pasting.error} />
              <div className="mt-auto">
                <button type="submit" className="btn-primary text-sm" disabled={busy}>
                  新增文件
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
