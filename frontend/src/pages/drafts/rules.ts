// 草稿頁的純函式規則（不匯入 React）。
import type { DraftDetail, DraftStatus, DraftSummary, Role } from "../../api/types";

const EDITABLE: DraftStatus[] = ["draft", "rejected"];
const RELEASED: DraftStatus[] = ["approved", "self_confirmed", "exported"];

/** MCP server 寫入的建立者角色。 */
const AGENT_ROLE = "mcp_agent";

/** 是否為 MCP 代理建立的草稿；不論風險都須主管核准。 */
export function isAgentDraft(
  draft: Pick<DraftSummary, "created_by_role">,
): boolean {
  return draft.created_by_role === AGENT_ROLE;
}

/** 各動作是否可用；按鈕的啟用條件一律由此決定。 */
export function draftActions(
  draft: Pick<
    DraftDetail,
    "status" | "risk_level" | "created_by_role" | "audit_log"
  >,
  role: Role,
  dirty: boolean,
) {
  const edit = EDITABLE.includes(draft.status);
  return {
    edit,
    submit: edit && !dirty,
    confirm:
      draft.status === "draft" &&
      draft.risk_level === "low" &&
      !isAgentDraft(draft) &&
      !dirty,
    review: draft.status === "pending_review" && role === "manager",
    export:
      RELEASED.includes(draft.status) &&
      (!isAgentDraft(draft) ||
        draft.audit_log.some((entry) => entry.action === "approve")),
  };
}

/** 依行切開、去頭尾空白、略過空行。 */
export function parsePoints(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");
}
