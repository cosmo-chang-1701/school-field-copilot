import {
  type ComponentType,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { Role } from "./api/types";
import { ROLE_LABELS } from "./labels";
import type { PageProps } from "./pageProps";
import { AskPage } from "./pages/AskPage";
import { DraftsPage } from "./pages/DraftsPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { OverviewPage } from "./pages/OverviewPage";
import { RolloutPlanPage } from "./pages/RolloutPlanPage";

type PageId = "overview" | "ask" | "drafts" | "rollout" | "kb";

const PAGES: { id: PageId; label: string; Component: ComponentType<PageProps> }[] =
  [
    { id: "overview", label: "總覽看板", Component: OverviewPage },
    { id: "ask", label: "問知識庫", Component: AskPage },
    { id: "drafts", label: "文件草稿", Component: DraftsPage },
    { id: "rollout", label: "校園導入計畫", Component: RolloutPlanPage },
    { id: "kb", label: "知識庫管理", Component: KnowledgeBasePage },
  ];

const LEAVE_MESSAGE = "此頁有尚未儲存的內容，確定要離開嗎？";

export function App() {
  const [role, setRole] = useState<Role>("teacher");
  // visit 每換一次頁面加一，用來忽略已離開頁面遲到的 dirty 回報。
  const [page, setPage] = useState<{ id: PageId; visit: number }>({
    id: "overview",
    visit: 0,
  });
  const [dirty, setDirty] = useState(false);
  const dirtyRef = useRef(false);
  const visitRef = useRef(0);
  const { Component } = PAGES.find((item) => item.id === page.id)!;

  const reportDirty = useCallback((value: boolean) => {
    dirtyRef.current = value;
    setDirty(value);
  }, []);

  const onDirtyChange = useMemo(
    () => (value: boolean) => {
      if (page.visit === visitRef.current) reportDirty(value);
    },
    [page.visit, reportDirty],
  );

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function goTo(id: PageId) {
    if (id === page.id) return;
    if (dirtyRef.current && !window.confirm(LEAVE_MESSAGE)) return;
    reportDirty(false);
    visitRef.current += 1;
    setPage({ id, visit: visitRef.current });
  }

  return (
    <>
      <header>
        <p className="notice">開源 demo｜虛構情境與合成資料</p>
        <h1>校園現場陪跑助理 Field Copilot</h1>
        <div className="role-switch">
          <label htmlFor="demo-role">示範角色</label>
          <select
            id="demo-role"
            aria-describedby="demo-role-hint"
            value={role}
            onChange={(event) => setRole(event.target.value as Role)}
          >
            {Object.entries(ROLE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <span id="demo-role-hint" className="hint">
            僅供示範，不是登入驗證
          </span>
        </div>
        <nav aria-label="主要頁面">
          {PAGES.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-current={item.id === page.id ? "page" : undefined}
              onClick={() => goTo(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>
      <main>
        <Component role={role} onDirtyChange={onDirtyChange} />
      </main>
    </>
  );
}
