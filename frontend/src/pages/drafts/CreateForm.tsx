import { type FormEvent, useEffect, useState } from "react";
import { api } from "../../api/client";
import type { DraftDetail, DraftType, Role } from "../../api/types";
import { useAnnouncement } from "../../components/Announcer";
import { CharCount, ErrorNotice, StatusLine } from "../../components/ui";
import { useReveal } from "../../components/useReveal";
import { charCount } from "../../format";
import { useAction } from "../../hooks";
import { DRAFT_TYPE_LABELS, RISK_LABELS } from "../../labels";
import { parsePoints } from "./rules";

const TYPE_OPTIONS: [DraftType, "high" | "low"][] = [
  ["parent_notice", "high"],
  ["activity_record", "low"],
  ["weekly_summary", "low"],
];

const TITLE_MAX = 120;
const FIELD_MAX = 200;
const POINT_MAX = 500;
const POINTS_MAX = 20;

const OPTIONAL_FIELDS = [
  ["date", "日期或期間"],
  ["location", "地點"],
  ["audience", "對象"],
  ["contact", "聯絡窗口"],
] as const;

const EMPTY = {
  title: "",
  date: "",
  location: "",
  audience: "",
  contact: "",
  points: "",
};

export function CreateForm({
  role,
  beforeCreate,
  onCreated,
  onDirtyChange,
}: {
  role: Role;
  beforeCreate: () => boolean;
  /** 回傳是否已切換到新草稿。 */
  onCreated: (draft: DraftDetail) => boolean;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [draftType, setDraftType] = useState<DraftType>("parent_notice");
  const [values, setValues] = useState(EMPTY);
  const [checked, setChecked] = useState(false);
  const { busy, error, run } = useAction();
  const [notice, setNotice] = useState("");
  const [statusRef, revealStatus] = useReveal<HTMLParagraphElement>();
  useAnnouncement(notice);

  const dirty = Object.values(values).some((value) => value !== "");
  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);

  const points = parsePoints(values.points);
  const problems: string[] = [];
  const titleLength = charCount(values.title.trim());
  if (titleLength < 1 || titleLength > TITLE_MAX) {
    problems.push(`標題須為 1–${TITLE_MAX} 字。`);
  }
  for (const [name, label] of OPTIONAL_FIELDS) {
    if (charCount(values[name].trim()) > FIELD_MAX) {
      problems.push(`${label}最多 ${FIELD_MAX} 字。`);
    }
  }
  if (points.length < 1 || points.length > POINTS_MAX) {
    problems.push(`事項要點須為 1–${POINTS_MAX} 項。`);
  }
  points.forEach((point, index) => {
    if (charCount(point) > POINT_MAX) {
      problems.push(`第 ${index + 1} 項要點超過 ${POINT_MAX} 字。`);
    }
  });

  function set(name: keyof typeof EMPTY, value: string) {
    setNotice("");
    setValues((previous) => ({ ...previous, [name]: value }));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setChecked(true);
    if (busy || problems.length > 0 || !beforeCreate()) return;
    setNotice("");
    revealStatus();
    void run(async () => {
      const draft = await api.createDraft(role, {
        draft_type: draftType,
        title: values.title.trim(),
        date: values.date.trim(),
        location: values.location.trim(),
        audience: values.audience.trim(),
        contact: values.contact.trim(),
        points,
      });
      setValues(EMPTY);
      setChecked(false);
      // 切換時由草稿內容區顯示訊息；留在原草稿時顯示在這裡。
      if (!onCreated(draft)) setNotice("已建立草稿");
    });
  }

  return (
    <form
      aria-label="建立草稿"
      className="panel flex flex-col gap-4 p-4 sm:p-5"
      onSubmit={submit}
      noValidate
    >
      <div>
        <h3 className="m-0 text-sm font-bold text-ink">建立草稿</h3>
        <p className="mt-1 mb-0 text-xs text-muted">
          請使用虛構或合成資料，不要輸入真實姓名、電話等個資。
        </p>
      </div>

      <fieldset
        className="m-0 flex flex-col gap-3.5 border-0 p-0"
        disabled={busy}
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="draft-type" className="text-xs font-bold text-ink">
            草稿類型
          </label>
          <select
            id="draft-type"
            value={draftType}
            onChange={(event) => setDraftType(event.target.value as DraftType)}
            className="text-sm"
          >
            {TYPE_OPTIONS.map(([value, risk]) => (
              <option key={value} value={value}>
                {`${DRAFT_TYPE_LABELS[value]}（${RISK_LABELS[risk]}）`}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="draft-new-title" className="text-xs font-bold text-ink">
            標題
          </label>
          <input
            id="draft-new-title"
            value={values.title}
            onChange={(event) => set("title", event.target.value)}
            className="text-sm"
          />
          <CharCount value={values.title.trim()} max={TITLE_MAX} />
        </div>

        {OPTIONAL_FIELDS.map(([name, label]) => (
          <div className="flex flex-col gap-1" key={name}>
            <label
              htmlFor={`draft-new-${name}`}
              className="text-xs font-bold text-ink"
            >
              {label}
            </label>
            <input
              id={`draft-new-${name}`}
              value={values[name]}
              onChange={(event) => set(name, event.target.value)}
              className="text-sm"
            />
            <CharCount value={values[name].trim()} max={FIELD_MAX} />
          </div>
        ))}

        <div className="flex flex-col gap-1">
          <label
            htmlFor="draft-new-points"
            className="text-xs font-bold text-ink"
          >
            事項要點（每行一項）
          </label>
          <textarea
            id="draft-new-points"
            value={values.points}
            onChange={(event) => set("points", event.target.value)}
            className="min-h-[6.5rem] text-sm"
          />
          <span
            className={`tabular-nums text-xs ${
              points.length > POINTS_MAX
                ? "font-bold text-stamp-red"
                : "text-muted"
            }`}
          >
            {points.length}／{POINTS_MAX} 項，每項最多 {POINT_MAX} 字
          </span>
        </div>
      </fieldset>

      {checked && problems.length > 0 && (
        <div
          className="rounded-[4px] border-2 border-stamp-red bg-red-tint p-3 text-xs font-medium text-stamp-red"
          role="alert"
        >
          {problems.map((problem) => (
            <p key={problem} className="m-0 mb-1 last:mb-0">
              {problem}
            </p>
          ))}
        </div>
      )}
      <ErrorNotice error={error} />
      <div>
        <button type="submit" className="btn-primary w-full text-sm" disabled={busy}>
          建立草稿
        </button>
      </div>
      <StatusLine ref={statusRef}>
        {busy
          ? "建立中…首次使用需下載模型，可能需要數分鐘，請稍候。"
          : error !== null
            ? "建立失敗"
            : notice}
      </StatusLine>
    </form>
  );
}
