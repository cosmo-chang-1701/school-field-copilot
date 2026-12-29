import { useCallback, useEffect, useRef, useState } from "react";

/** 移焦並捲入畫面；元素位於隱藏的頁面時瀏覽器會忽略。 */
export function focusInto(
  node: HTMLElement | null,
  block: ScrollLogicalPosition = "nearest",
) {
  node?.focus({ preventScroll: true });
  node?.scrollIntoView({ block });
}

/** 呼叫 reveal() 後，在下一次畫面更新時把焦點移到 ref 指向的元素。 */
export function useReveal<T extends HTMLElement>(
  block: ScrollLogicalPosition = "nearest",
) {
  const ref = useRef<T>(null);
  const [request, setRequest] = useState(0);
  const reveal = useCallback(() => setRequest((value) => value + 1), []);

  useEffect(() => {
    if (request > 0) focusInto(ref.current, block);
  }, [request, block]);

  return [ref, reveal] as const;
}
