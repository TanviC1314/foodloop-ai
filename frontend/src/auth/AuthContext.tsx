import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { setSessionExpiredHandler, tokenStore } from "../api/client";
import { authApi } from "../api/endpoints";
import type { Session, User } from "../types";

interface AuthState {
  user: User | null;
  signIn: (session: Session) => void;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [restoring, setRestoring] = useState(() => tokenStore.get() !== null);

  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null));
    if (!tokenStore.get()) return;
    authApi
      .me()
      .then(setUser)
      .catch(() => {})
      .finally(() => setRestoring(false));
  }, []);

  const signIn = (session: Session) => {
    tokenStore.set(session.access_token);
    setUser(session.user);
  };
  const signOut = () => {
    tokenStore.clear();
    setUser(null);
  };

  if (restoring) return <p className="p-8 text-center text-stone-500">Loading…</p>;
  return <AuthContext value={{ user, signIn, signOut }}>{children}</AuthContext>;
}

export function useAuth() {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth must be used inside AuthProvider");
  return state;
}
