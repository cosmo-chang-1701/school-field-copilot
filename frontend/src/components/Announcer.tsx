import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

type Announcer = {
  announce: (message: string, lowPriority?: boolean) => void;
  /** 訊息已不成立（例如載入完成）時，撤下尚未送出或仍留著的文字。 */
  retract: (message: string) => void;
};

const AnnounceContext = createContext<Announcer>({
  announce: () => {},
  retract: () => {},
});

/** 全站唯一的常駐 live region；狀態訊息只更新其中的文字。 */
export function AnnouncerProvider({ children }: { children: ReactNode }) {
  const [text, setText] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const pending = useRef("");
  // 同一則次要訊息可能有多個來源（多個區塊同時載入），全部結束才撤下。
  const sources = useRef(new Map<string, number>());
  const holdUntil = useRef(0);

  const announce = useCallback<Announcer["announce"]>((message, lowPriority) => {
    if (lowPriority) {
      sources.current.set(message, (sources.current.get(message) ?? 0) + 1);
    }
    // 「載入中」這類次要訊息不可蓋掉剛發生的操作結果。
    if (lowPriority && Date.now() < holdUntil.current) return;
    if (!lowPriority) holdUntil.current = Date.now() + 1000;
    window.clearTimeout(timer.current);
    // 先清空再寫入，相同訊息才會再次播報。
    setText("");
    pending.current = message;
    timer.current = window.setTimeout(() => setText(message), 100);
  }, []);

  const retract = useCallback<Announcer["retract"]>((message) => {
    const remaining = (sources.current.get(message) ?? 1) - 1;
    sources.current.set(message, remaining);
    if (remaining > 0) return;
    if (pending.current === message) window.clearTimeout(timer.current);
    setText((shown) => (shown === message ? "" : shown));
  }, []);
  const value = useMemo(() => ({ announce, retract }), [announce, retract]);

  return (
    <AnnounceContext value={value}>
      {children}
      <p className="sr-only" role="status">
        {text}
      </p>
    </AnnounceContext>
  );
}

export function useAnnounce() {
  return useContext(AnnounceContext).announce;
}

/**
 * message 變成非空字串時播報一次。transient 用於「載入中」這類訊息：
 * 不蓋掉操作結果，並在元件卸下時撤下。
 */
export function useAnnouncement(message: string, transient = false) {
  const { announce, retract } = useContext(AnnounceContext);
  useEffect(() => {
    if (!message) return;
    announce(message, transient);
    if (transient) return () => retract(message);
  }, [message, transient, announce, retract]);
}
