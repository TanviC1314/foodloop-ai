import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router";
import { notificationApi } from "./api/endpoints";

const POLL_MS = 30_000;

/** The unread count, checked while the page is visible and on every change of screen. */
export function useUnreadCount() {
  const [count, setCount] = useState(0);
  const { pathname } = useLocation();

  const refresh = useCallback(async () => {
    try {
      setCount((await notificationApi.unreadCount()).unread_count);
    } catch {
      // The badge is only a hint; each screen reports its own errors.
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh, pathname]);

  useEffect(() => {
    const check = () => {
      if (!document.hidden) void refresh();
    };
    const timer = window.setInterval(check, POLL_MS);
    document.addEventListener("visibilitychange", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [refresh]);

  return { count, refresh };
}
