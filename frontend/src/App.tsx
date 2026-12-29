import {
  type ComponentType,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { Role } from "./api/types";
import { AnnouncerProvider } from "./components/Announcer";
import { useHashPage } from "./hooks/useHashPage";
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

const PAGE_IDS = PAGES.map((item) => item.id);
const SITE_TITLE = "校園現場陪跑助理 Field Copilot";
const ROLE_STORAGE = "field-copilot-role";

/** sessionStorage 可能被停用或已滿，讀寫失敗只影響重新整理後的角色。 */
function storedRole(): Role {
  try {
    const value = window.sessionStorage.getItem(ROLE_STORAGE);
    if (value !== null && Object.keys(ROLE_LABELS).includes(value)) {
      return value as Role;
    }
  } catch {
    // 沿用預設角色。
  }
  return "teacher";
}

const LEAVE_MESSAGE = "此頁有尚未儲存的內容，確定要離開嗎？";

function ignoreDirty() {}

export function App() {
  const [role, setRole] = useState<Role>(storedRole);
  const [dirty, setDirty] = useState(false);
  const dirtyRef = useRef(false);
  const visitRef = useRef(0);
  const mainRef = useRef<HTMLElement>(null);

  const reportDirty = useCallback((value: boolean) => {
    dirtyRef.current = value;
    setDirty(value);
  }, []);
  const canLeave = useCallback(
    () => !dirtyRef.current || window.confirm(LEAVE_MESSAGE),
    [],
  );
  const leave = useCallback(() => {
    reportDirty(false);
    visitRef.current += 1;
  }, [reportDirty]);

  const { page, goTo } = useHashPage(PAGE_IDS, "overview", canLeave, leave);
  const { label, Component } = PAGES.find((item) => item.id === page.id)!;

  // 忽略已離開頁面遲到的 dirty 回報。
  const onDirtyChange = useMemo(
    () => (value: boolean) => {
      if (page.visit === visitRef.current) reportDirty(value);
    },
    [page.visit, reportDirty],
  );

  useEffect(() => {
    document.title = `${label}｜${SITE_TITLE}`;
  }, [label]);

  // 上一頁／下一頁移除了原本的焦點元素時，把焦點放回主要內容。
  useEffect(() => {
    const focused = document.activeElement;
    // 焦點留在已隱藏的提問頁內，等同遺失。
    if (
      page.visit > 0 &&
      (focused === document.body || focused?.closest("[hidden]"))
    ) {
      mainRef.current?.focus({ preventScroll: true });
    }
  }, [page.visit]);

  useEffect(() => {
    try {
      window.sessionStorage.setItem(ROLE_STORAGE, role);
    } catch {
      // 無法儲存時仍可正常使用。
    }
  }, [role]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  return (
    <AnnouncerProvider>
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
      <main ref={mainRef} tabIndex={-1}>
        {/* 提問頁保持掛載，切頁後問題、回答與等待中的回應都還在。 */}
        <div hidden={page.id !== "ask"}>
          <AskPage
            role={role}
            onDirtyChange={ignoreDirty}
            active={page.id === "ask"}
          />
        </div>
        {page.id !== "ask" && (
          <Component role={role} onDirtyChange={onDirtyChange} />
        )}
      </main>
    </AnnouncerProvider>
  );
}
