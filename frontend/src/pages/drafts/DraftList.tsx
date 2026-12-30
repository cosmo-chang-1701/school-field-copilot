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
    <section aria-label="草稿清單" className="panel overflow-hidden">
      <div className="border-b border-grid bg-ledger/55 p-4">
        <h3 className="m-0 mb-2.5 text-sm font-bold text-ink">草稿清單</h3>
        <div className="flex flex-col gap-1">
          <label htmlFor="draft-filter" className="text-xs font-semibold text-muted">
            狀態篩選
          </label>
          <select
            id="draft-filter"
            value={status}
            onChange={(event) =>
              onStatusChange(event.target.value as DraftStatus | "")
            }
            className="text-sm"
          >
            <option value="">全部</option>
            {Object.entries(DRAFT_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="p-3">
        <ErrorNotice error={error} onRetry={onRetry} />
        {loading && <Loading />}
        {drafts?.length === 0 && (
          <p className="my-4 text-center text-sm text-muted">目前沒有符合條件的草稿。</p>
        )}
        {drafts && drafts.length > 0 && (
          <ul className="m-0 flex flex-col gap-2 p-0 list-none">
            {drafts.map((draft) => {
              const selected = draft.id === selectedId;
              return (
                <li key={draft.id}>
                  <button
                    type="button"
                    aria-current={selected ? "true" : undefined}
                    onClick={() => onSelect(draft.id)}
                    className={`flex w-full flex-col gap-2 rounded-[4px] border p-3.5 text-left transition-colors ${
                      selected
                        ? "border-l-4 border-pine bg-pine-tint"
                        : "border-rule bg-paper/50 hover:border-pine hover:bg-sheet"
                    }`}
                  >
                    <span
                      className={`text-sm font-bold leading-snug text-ink ${
                        selected ? "underline underline-offset-2" : ""
                      }`}
                    >
                      {draft.title}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                      <span className="mr-1 font-medium">
                        {DRAFT_TYPE_LABELS[draft.draft_type]}
                      </span>
                      <RiskBadge risk={draft.risk_level} />
                      <DraftStatusBadge status={draft.status} />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
