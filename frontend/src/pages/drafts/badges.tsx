import type { DraftStatus, RiskLevel } from "../../api/types";
import { StatusBadge } from "../../components/ui";
import { DRAFT_STATUS_LABELS, RISK_LABELS } from "../../labels";

const STATUS_TONES = {
  draft: "neutral",
  pending_review: "warn",
  approved: "good",
  rejected: "danger",
  self_confirmed: "good",
  exported: "good",
} as const;

export function RiskBadge({ risk }: { risk: RiskLevel }) {
  return (
    <StatusBadge tone={risk === "high" ? "warn" : "neutral"}>
      {RISK_LABELS[risk]}
    </StatusBadge>
  );
}

export function DraftStatusBadge({ status }: { status: DraftStatus }) {
  return (
    <StatusBadge tone={STATUS_TONES[status]}>
      {DRAFT_STATUS_LABELS[status]}
    </StatusBadge>
  );
}
