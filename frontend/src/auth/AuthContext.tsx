import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { errorMessage, setSessionExpiredHandler, tokenStore } from "../api/client";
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

  const [unreachable, setUnreachable] = useState("");

  const restore = useCallback(() => {
    authApi
      .me()
      .then((me) => {
        setUser(me);
        setRestoring(false);
      })
      .catch((error: unknown) => {
        // A refused token has been cleared: sign in again. Otherwise the session may be
        // fine and only the server is not answering, so do not ask for the password.
        if (tokenStore.get()) setUnreachable(errorMessage(error));
        else setRestoring(false);
      });
  }, []);

  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null));
    if (tokenStore.get()) restore();
  }, [restore]);

  const signIn = (session: Session) => {
    tokenStore.set(session.access_token);
    setUser(session.user);
  };
  const signOut = () => {
    tokenStore.clear();
    setUser(null);
  };

  if (unreachable) {
    return (
      <div role="alert" className="mx-auto max-w-md space-y-3 p-8 text-center">
        <p className="text-sm text-stone-700">{unreachable}</p>
        <button
          type="button"
          className="rounded-md bg-emerald-700 px-3 py-2 text-sm font-medium text-white"
          onClick={() => {
            setUnreachable("");
            restore();
          }}
        >
          Try again
        </button>
      </div>
    );
  }
  if (restoring) return <p className="p-8 text-center text-stone-500">Loading…</p>;
  return <AuthContext value={{ user, signIn, signOut }}>{children}</AuthContext>;
}

export function useAuth() {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth must be used inside AuthProvider");
  return state;
}
