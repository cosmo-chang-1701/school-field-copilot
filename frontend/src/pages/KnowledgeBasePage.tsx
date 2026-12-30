import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { DocumentSummary } from "../api/types";
import { DocumentStatusStrip } from "../components/charts/DocumentHealthChart";
import { PageHeader } from "../components/ui";
import { useLoad } from "../hooks";
import type { PageProps } from "../pageProps";
import { DocumentList } from "./knowledge-base/DocumentList";
import { Glossary } from "./knowledge-base/Glossary";
import { NewDocument } from "./knowledge-base/NewDocument";
import { Unanswered } from "./knowledge-base/Unanswered";

export function KnowledgeBasePage({ role, onDirtyChange }: PageProps) {
  const canEdit = role !== "teacher";
  // 文件清單由頁面持有：清單與「關聯文件」選單共用。
  const documents = useLoad(() => api.listDocuments(role), "documents");
  const { setData, reload } = documents;
  const documentsRef = useRef(documents.data);
  useLayoutEffect(() => {
    documentsRef.current = documents.data;
  });

  const replaceDocument = useCallback(
    (updated: DocumentSummary) => {
      const current = documentsRef.current;
      if (current) {
        setData(
          current.map((item) => (item.id === updated.id ? updated : item)),
        );
      }
      // setData 會讓進行中的載入作廢，因此一律再抓一次。
      reload();
    },
    [setData, reload],
  );

  const [newDocumentDirty, setNewDocumentDirty] = useState(false);
  const [closingDirty, setClosingDirty] = useState(false);
  const dirty = newDocumentDirty || closingDirty;
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);

  return (
    <section className="flex flex-col gap-8">
      <div>
        <PageHeader
          title="知識庫管理"
          description="維護校內規定文件、追蹤未解問題，並檢視草稿建稿時自動套用的唯讀術語表。"
        />

        {!canEdit && (
          <p className="mb-5 rounded-[4px] border border-pine bg-pine-tint px-4 py-2.5 text-sm font-medium text-ink">
            目前角色僅可檢視；上傳、標記狀態與結案需切換為行政人員或主管。
          </p>
        )}

        {documents.data && documents.data.length > 0 && (
          <DocumentStatusStrip documents={documents.data} />
        )}

        <DocumentList
          role={role}
          canEdit={canEdit}
          documents={documents}
          onChanged={replaceDocument}
        />
      </div>

      <div className="border-t border-rule pt-7">
        <NewDocument
          role={role}
          canEdit={canEdit}
          onCreated={reload}
          onDirtyChange={setNewDocumentDirty}
        />
      </div>

      <div className="border-t border-rule pt-7">
        <Unanswered
          role={role}
          canEdit={canEdit}
          documents={documents.data ?? []}
          onDirtyChange={setClosingDirty}
        />
      </div>

      <div className="border-t border-rule pt-7">
        <Glossary role={role} />
      </div>
    </section>
  );
}
