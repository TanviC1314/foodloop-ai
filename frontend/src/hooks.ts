import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "./api/client";

/** Load data when mounted and again on demand. `fetcher` must be a stable reference. */
export function useResource<T>(fetcher: () => Promise<T>) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setData(await fetcher());
      setError("");
    } catch (cause) {
      setError(errorMessage(cause));
    }
  }, [fetcher]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { data, error, reload };
}

/** Run a user action once at a time and capture its error. Returns true on success. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await action();
      return true;
    } catch (cause) {
      setError(errorMessage(cause));
      return false;
    } finally {
      setBusy(false);
    }
  };

  return { run, busy, error };
}
