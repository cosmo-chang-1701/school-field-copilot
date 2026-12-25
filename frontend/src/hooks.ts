import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

type LoadState<T> = {
  key: string;
  data: T | null;
  error: unknown;
  loading: boolean;
};

export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [state, setState] = useState<LoadState<T>>({
    key,
    data: null,
    error: null,
    loading: true,
  });
  // 序號遞增即代表先前發出的請求過期。
  const seqRef = useRef(0);
  const loadRef = useRef(load);
  const keyRef = useRef(key);

  useLayoutEffect(() => {
    loadRef.current = load;
    keyRef.current = key;
  });

  // key 改變時在同一次渲染就清掉舊資料。
  let current = state;
  if (state.key !== key) {
    current = { key, data: null, error: null, loading: true };
    setState(current);
  }

  const reload = useCallback(() => {
    const seq = ++seqRef.current;
    const requestKey = keyRef.current;
    setState((previous) => ({
      key: requestKey,
      data: previous.key === requestKey ? previous.data : null,
      error: null,
      loading: true,
    }));
    new Promise<T>((resolve) => resolve(loadRef.current())).then(
      (data) => {
        if (seq !== seqRef.current) return;
        setState({ key: requestKey, data, error: null, loading: false });
      },
      (error: unknown) => {
        if (seq !== seqRef.current) return;
        setState((previous) => ({ ...previous, error, loading: false }));
      },
    );
  }, []);

  useEffect(() => {
    reload();
    return () => {
      seqRef.current++;
    };
  }, [key, reload]);

  // 綁定 key：舊 key 留下的 setData（例如較晚完成的操作）不會寫進新條件。
  const setData = useCallback(
    (data: T) => {
      if (keyRef.current !== key) return;
      seqRef.current++;
      setState({ key, data, error: null, loading: false });
    },
    [key],
  );

  return {
    data: current.data,
    error: current.error,
    loading: current.loading,
    reload,
    setData,
  };
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const busyRef = useRef(false);

  const run = useCallback(async (action: () => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(caught);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }, []);

  const clearError = useCallback(() => setError(null), []);

  return { busy, error, run, clearError };
}
