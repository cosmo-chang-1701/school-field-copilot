import { useCallback, useEffect, useRef, useState } from "react";

/**
 * 以 location.hash 表示目前頁面。history.state.index 記錄在瀏覽紀錄中的位置，
 * 使用者取消離開時才能跳回原本那一筆，讓網址與畫面一致。
 */
export function useHashPage<T extends string>(
  ids: readonly T[],
  fallback: T,
  canLeave: () => boolean,
  onLeave: () => void,
) {
  const read = () =>
    ids.find((id) => `#${id}` === window.location.hash) ?? fallback;
  // visit 每換一次頁面加一。
  const [page, setPage] = useState(() => ({ id: read(), visit: 0 }));
  const currentRef = useRef(page);
  const indexRef = useRef<number>(window.history.state?.index ?? 0);
  const restoringRef = useRef(false);

  const commit = useCallback(
    (id: T) => {
      onLeave();
      currentRef.current = { id, visit: currentRef.current.visit + 1 };
      setPage(currentRef.current);
    },
    [onLeave],
  );

  function write(method: "pushState" | "replaceState", id: T, index: number) {
    window.history[method]({ index }, "", `#${id}`);
  }

  function goTo(id: T) {
    if (id === currentRef.current.id || !canLeave()) return;
    indexRef.current += 1;
    write("pushState", id, indexRef.current);
    commit(id);
  }

  useEffect(() => {
    write("replaceState", currentRef.current.id, indexRef.current);
    function onPopState() {
      // 取消離開後的跳回，不需再處理。
      if (restoringRef.current) {
        restoringRef.current = false;
        return;
      }
      const current = currentRef.current.id;
      const next = read();
      // 沒有 state 表示來自網址列：hash 與原本相同是取代目前紀錄，否則是新增一筆。
      const added = window.location.hash === `#${current}` ? 0 : 1;
      // 連按上一頁時 event.state 可能落後，history.go 是相對於實際所在的紀錄。
      const index: number =
        window.history.state?.index ?? indexRef.current + added;
      write("replaceState", next, index);
      if (next !== current) {
        if (!canLeave()) {
          if (index === indexRef.current) {
            write("replaceState", current, index);
          } else {
            restoringRef.current = true;
            window.history.go(indexRef.current - index);
          }
          return;
        }
        commit(next);
      }
      indexRef.current = index;
    }
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [canLeave, commit]);

  return { page, goTo };
}
