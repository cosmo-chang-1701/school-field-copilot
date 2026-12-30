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
import {
  AskIcon,
  BrandMarkIcon,
  DraftsIcon,
  InfoIcon,
  KnowledgeIcon,
  OverviewIcon,
  RolloutIcon,
} from "./components/Icons";
import { useHashPage } from "./hooks/useHashPage";
import { ROLE_LABELS } from "./labels";
import type { PageProps } from "./pageProps";
import { AskPage } from "./pages/AskPage";
import { DraftsPage } from "./pages/DraftsPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { OverviewPage } from "./pages/OverviewPage";
import { RolloutPlanPage } from "./pages/RolloutPlanPage";

type PageId = "overview" | "ask" | "drafts" | "rollout" | "kb";

const PAGES: {
  id: PageId;
  label: string;
  Icon: ComponentType<{ className?: string }>;
  Component: ComponentType<PageProps>;
}[] = [
  { id: "overview", label: "總覽看板", Icon: OverviewIcon, Component: OverviewPage },
  { id: "ask", label: "問知識庫", Icon: AskIcon, Component: AskPage },
  { id: "drafts", label: "文件草稿", Icon: DraftsIcon, Component: DraftsPage },
  { id: "rollout", label: "校園導入計畫", Icon: RolloutIcon, Component: RolloutPlanPage },
  { id: "kb", label: "知識庫管理", Icon: KnowledgeIcon, Component: KnowledgeBasePage },
];

const ROLE_CAPABILITIES: Record<Role, string> = {
  teacher: "可查詢、起草與自評低風險草稿；知識庫為唯讀。",
  admin: "可查詢、起草、上傳文件與處理未解問題。",
  manager: "具備全部操作，另可核准高風險與代理草稿。",
};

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
      <div className="flex min-h-screen flex-col bg-paper text-ink">
        {/* 全站固定標示列（所有頁面與螢幕尺寸皆可見） */}
        <div className="sticky top-0 z-30 border-b border-pine bg-pine px-4 py-1.5 text-sheet lg:px-6">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs sm:text-[13px]">
            <p className="m-0 flex items-center gap-1.5 font-semibold tracking-wide">
              <InfoIcon className="h-3.5 w-3.5 shrink-0" />
              開源 demo｜虛構情境與合成資料
            </p>
            <span className="hidden text-pine-tint sm:inline">
              無身分驗證・本機離線示範・請勿輸入真實個資
            </span>
          </div>
        </div>

        <div className="flex flex-1 flex-col lg:flex-row">
          {/* 桌面版左側索引導覽欄／行動版頂部 Header */}
          <header className="border-b border-rule bg-ledger lg:sticky lg:top-[34px] lg:flex lg:h-[calc(100vh-34px)] lg:w-64 lg:shrink-0 lg:flex-col lg:justify-between lg:overflow-y-auto lg:border-r lg:border-b-0">
            <div>
              {/* 品牌標題與行動版角色切換 */}
              <div className="flex flex-nowrap items-center justify-between gap-2.5 px-4 py-3 lg:block lg:border-b lg:border-rule lg:px-5 lg:py-5">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[4px] border border-pine bg-sheet text-pine lg:h-9 lg:w-9">
                    <BrandMarkIcon className="h-4 w-4 lg:h-5 lg:w-5" />
                  </span>
                  <div className="min-w-0">
                    <h1 className="m-0 truncate font-serif text-[0.98rem] font-bold leading-tight text-ink lg:text-[1.08rem]">
                      校園現場陪跑助理
                    </h1>
                    <p className="m-0 truncate text-[11px] font-medium text-muted lg:text-xs">
                      Field Copilot
                    </p>
                  </div>
                </div>

                {/* 行動版精簡角色切換 */}
                <div className="shrink-0 lg:hidden">
                  <label
                    htmlFor="demo-role-mobile"
                    className="sr-only"
                  >
                    示範角色（行動版）
                  </label>
                  <select
                    id="demo-role-mobile"
                    aria-label="示範角色"
                    value={role}
                    onChange={(event) => setRole(event.target.value as Role)}
                    className="w-auto! py-1.5! pl-2.5! pr-7! text-xs font-semibold sm:text-sm"
                  >
                    {Object.entries(ROLE_LABELS).map(([value, roleName]) => (
                      <option key={value} value={value}>
                        {roleName}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* 主要頁面導覽 */}
              <nav
                aria-label="主要頁面"
                className="no-scrollbar flex overflow-x-auto border-t border-rule px-2 lg:flex-col lg:overflow-visible lg:border-t-0 lg:px-3 lg:py-4 lg:gap-1"
              >
                {PAGES.map((item) => {
                  const active = item.id === page.id;
                  const NavIcon = item.Icon;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      aria-current={active ? "page" : undefined}
                      onClick={() => goTo(item.id)}
                      className={`relative flex shrink-0 items-center gap-2.5 whitespace-nowrap px-3 py-2.5 text-left text-sm transition-colors lg:w-full lg:rounded-[4px] lg:px-3.5 lg:py-2.5 ${
                        active
                          ? "bg-sheet font-bold text-pine lg:border lg:border-rule"
                          : "font-medium text-ink hover:bg-paper/70 hover:text-pine lg:border lg:border-transparent"
                      }`}
                    >
                      {active && (
                        <span
                          aria-hidden="true"
                          className="absolute inset-x-0 bottom-0 h-[3px] bg-pine lg:inset-x-auto lg:inset-y-1.5 lg:left-0 lg:h-auto lg:w-[3px] lg:rounded-r"
                        />
                      )}
                      <NavIcon
                        className={`h-4 w-4 shrink-0 ${
                          active ? "text-pine" : "text-muted"
                        }`}
                      />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </nav>
            </div>

            {/* 桌面版底部示範角色切換區 */}
            <div className="hidden border-t border-rule bg-paper/60 p-4 lg:block">
              <label
                htmlFor="demo-role"
                className="mb-1.5 block text-xs font-bold text-ink"
              >
                示範角色
              </label>
              <select
                id="demo-role"
                aria-describedby="demo-role-hint"
                value={role}
                onChange={(event) => setRole(event.target.value as Role)}
                className="bg-sheet text-sm font-semibold"
              >
                {Object.entries(ROLE_LABELS).map(([value, roleName]) => (
                  <option key={value} value={value}>
                    {roleName}
                  </option>
                ))}
              </select>
              <p
                id="demo-role-hint"
                className="mt-2 mb-0 text-xs leading-relaxed text-muted"
              >
                僅供示範，不是登入驗證。{ROLE_CAPABILITIES[role]}
              </p>
            </div>
          </header>

          {/* 主要工作區 */}
          <main
            ref={mainRef}
            tabIndex={-1}
            className="min-w-0 flex-1 px-4 py-6 outline-none sm:px-6 lg:px-10 lg:py-8"
          >
            <div className="mx-auto max-w-[1160px]">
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
            </div>
          </main>
        </div>
      </div>
    </AnnouncerProvider>
  );
}
