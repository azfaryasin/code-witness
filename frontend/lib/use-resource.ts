"use client";
import { useEffect, useRef, useState } from "react";
export function useResource<T>(
  key: string,
  loader: () => Promise<T>,
  poll = 0,
  shouldPoll?: (value: T) => boolean,
) {
  const fn = useRef(loader);
  fn.current = loader;
  const continuePolling = useRef(shouldPoll);
  continuePolling.current = shouldPoll;
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    setData(undefined);
    setError(undefined);
    if (!key) {
      setLoading(false);
      return;
    }
    setLoading(true);
    async function load() {
      let repeat = true;
      try {
        const value = await fn.current();
        repeat = continuePolling.current?.(value) ?? true;
        if (active) {
          setData(value);
          setError(undefined);
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Request failed");
      } finally {
        if (active) {
          setLoading(false);
          if (poll && repeat) timer = setTimeout(load, poll);
        }
      }
    }
    void load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [key, version, poll]);
  return { data, error, loading, reload: () => setVersion((v) => v + 1) };
}
