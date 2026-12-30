import { api } from "../../api/client";
import type { Role } from "../../api/types";
import { ErrorNotice, Loading } from "../../components/ui";
import { useLoad } from "../../hooks";

export function Glossary({ role }: { role: Role }) {
  const { data, error, loading, reload } = useLoad(
    () => api.listGlossary(role),
    "glossary",
  );
  return (
    <div>
      <h3 className="m-0 mb-1.5 font-serif text-lg font-bold text-ink">
        術語表
      </h3>
      <p className="mt-0 mb-4 text-xs text-muted">
        術語表為唯讀；建立草稿時會自動將原用詞替換為統一用詞。
      </p>
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      {data && data.length === 0 && (
        <p className="text-sm text-muted">目前沒有術語。</p>
      )}
      {data && data.length > 0 && (
        <div
          className="table-wrap"
          tabIndex={0}
          role="region"
          aria-label="術語表內容"
        >
          <table className="ledger-table">
            <thead>
              <tr>
                <th scope="col">原用詞</th>
                <th scope="col">統一用詞</th>
                <th scope="col">說明</th>
              </tr>
            </thead>
            <tbody>
              {data.map((term) => (
                <tr key={term.id}>
                  <td className="text-muted">{term.source_term}</td>
                  <td className="font-semibold text-pine">{term.target_term}</td>
                  <td className="text-ink">{term.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
