// 草稿頁的純函式規則（不匯入 React）。
import type { DraftStatus, DraftSummary, Role } from "../../api/types";

const EDITABLE: DraftStatus[] = ["draft", "rejected"];
const RELEASED: DraftStatus[] = ["approved", "self_confirmed", "exported"];

/** 各動作是否可用；按鈕的啟用條件一律由此決定。 */
export function draftActions(
  draft: Pick<DraftSummary, "status" | "risk_level">,
  role: Role,
  dirty: boolean,
) {
  const edit = EDITABLE.includes(draft.status);
  return {
    edit,
    submit: edit && !dirty,
    confirm: draft.status === "draft" && draft.risk_level === "low" && !dirty,
    review: draft.status === "pending_review" && role === "manager",
    export: RELEASED.includes(draft.status),
  };
}

/** 依行切開、去頭尾空白、略過空行。 */
export function parsePoints(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");
}
