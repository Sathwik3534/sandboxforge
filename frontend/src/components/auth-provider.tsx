"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, refreshSession } from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (login: string, password: string) => Promise<User>;
  signup: (email: string, username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthCtx = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    // The (non-httpOnly) CSRF cookie only exists while a session exists, so
    // anonymous visitors don't fire pointless 401s on every page load.
    if (!/(?:^|;\s*)sf_csrf=/.test(document.cookie)) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await api<User>("/auth/me"));
    } catch {
      // access token may have expired: try a silent refresh once
      try {
        setUser((await refreshSession()) ? await api<User>("/auth/me") : null);
      } catch {
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = async (login: string, password: string) => {
    const u = await api<User>("/auth/login", { method: "POST", body: { login, password } });
    setUser(u);
    return u;
  };
  const signup = async (email: string, username: string, password: string) => {
    const u = await api<User>("/auth/signup", { method: "POST", body: { email, username, password } });
    setUser(u);
    return u;
  };
  const logout = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    setUser(null);
  };

  return <AuthCtx.Provider value={{ user, loading, login, signup, logout, refresh }}>{children}</AuthCtx.Provider>;
}
