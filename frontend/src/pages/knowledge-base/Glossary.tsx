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
    <>
      <h3>術語表</h3>
      <p className="hint">
        術語表為唯讀；建立草稿時會自動將原用詞替換為統一用詞。
      </p>
      <ErrorNotice error={error} onRetry={reload} />
      {loading && <Loading />}
      {data && data.length === 0 && <p>目前沒有術語。</p>}
      {data && data.length > 0 && (
        <div
          className="table-wrap"
          tabIndex={0}
          role="region"
          aria-label="術語表內容"
        >
          <table>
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
                  <td>{term.source_term}</td>
                  <td>{term.target_term}</td>
                  <td>{term.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
