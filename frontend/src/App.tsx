import { useState } from "react";
import { AskPage } from "./pages/AskPage";
import { DraftsPage } from "./pages/DraftsPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { OverviewPage } from "./pages/OverviewPage";
import { RolloutPlanPage } from "./pages/RolloutPlanPage";

const PAGES = [
  { id: "overview", label: "總覽看板", Component: OverviewPage },
  { id: "ask", label: "問知識庫", Component: AskPage },
  { id: "drafts", label: "文件草稿", Component: DraftsPage },
  { id: "rollout", label: "校園導入計畫", Component: RolloutPlanPage },
  { id: "kb", label: "知識庫管理", Component: KnowledgeBasePage },
] as const;

type PageId = (typeof PAGES)[number]["id"];

export function App() {
  const [pageId, setPageId] = useState<PageId>("overview");
  const { Component } = PAGES.find((page) => page.id === pageId)!;

  return (
    <>
      <header>
        <p className="notice">開源 demo｜虛構情境與合成資料</p>
        <h1>校園現場陪跑助理 Field Copilot</h1>
        <nav aria-label="主要頁面">
          {PAGES.map((page) => (
            <button
              key={page.id}
              type="button"
              aria-current={page.id === pageId ? "page" : undefined}
              onClick={() => setPageId(page.id)}
            >
              {page.label}
            </button>
          ))}
        </nav>
      </header>
      <main>
        <Component />
      </main>
    </>
  );
}
