import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { DocumentSummary } from "../api/types";
import { useLoad } from "../hooks";
import type { PageProps } from "../pageProps";
import "./knowledge-base.css";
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
    <section className="kb">
      <h2>知識庫管理</h2>
      {!canEdit && (
        <p className="notice">
          目前角色僅可檢視；上傳、標記狀態與結案需切換為行政人員或主管。
        </p>
      )}
      <DocumentList
        role={role}
        canEdit={canEdit}
        documents={documents}
        onChanged={replaceDocument}
      />
      <NewDocument
        role={role}
        canEdit={canEdit}
        onCreated={reload}
        onDirtyChange={setNewDocumentDirty}
      />
      <Unanswered
        role={role}
        canEdit={canEdit}
        documents={documents.data ?? []}
        onDirtyChange={setClosingDirty}
      />
      <Glossary role={role} />
    </section>
  );
}
