import type { DraftStatus, DraftSummary } from "../../api/types";
import { ErrorNotice, Loading } from "../../components/ui";
import { DRAFT_STATUS_LABELS, DRAFT_TYPE_LABELS } from "../../labels";
import { DraftStatusBadge, RiskBadge } from "./badges";

export function DraftList({
  drafts,
  error,
  loading,
  onRetry,
  status,
  onStatusChange,
  selectedId,
  onSelect,
}: {
  drafts: DraftSummary[] | null;
  error: unknown;
  loading: boolean;
  onRetry: () => void;
  status: DraftStatus | "";
  onStatusChange: (status: DraftStatus | "") => void;
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  return (
    <section aria-label="草稿清單" className="card">
      <h3>草稿清單</h3>
      <div className="field">
        <label htmlFor="draft-filter">狀態篩選</label>
        <select
          id="draft-filter"
          value={status}
          onChange={(event) =>
            onStatusChange(event.target.value as DraftStatus | "")
          }
        >
          <option value="">全部</option>
          {Object.entries(DRAFT_STATUS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <ErrorNotice error={error} onRetry={onRetry} />
      {loading && <Loading />}
      {drafts?.length === 0 && <p>目前沒有草稿。</p>}
      {drafts && drafts.length > 0 && (
        <ul className="list">
          {drafts.map((draft) => (
            <li key={draft.id}>
              <button
                type="button"
                className="drafts-item"
                aria-current={draft.id === selectedId ? "true" : undefined}
                onClick={() => onSelect(draft.id)}
              >
                <span className="drafts-item-title">{draft.title}</span>
                <span>{DRAFT_TYPE_LABELS[draft.draft_type]}</span>
                <RiskBadge risk={draft.risk_level} />
                <DraftStatusBadge status={draft.status} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
