import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, tokenStore, type Org, type Role, type Session, type User } from "./api";

interface AuthState {
  user: User | null;
  org: Org | null;
  ready: boolean;
  signIn: (s: Session) => void;
  signOut: () => void;
  refresh: () => Promise<void>;
  setUser: (u: User) => void;
  setOrg: (o: Org) => void;
  can: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrg] = useState<Org | null>(null);
  const [ready, setReady] = useState(false);

  const signOut = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    setOrg(null);
  }, []);

  const refresh = useCallback(async () => {
    if (!tokenStore.get()) {
      setReady(true);
      return;
    }
    try {
      const me = await api.me();
      setUser(me.user);
      setOrg(me.org);
    } catch (e) {
      if ((e as { status?: number }).status === 401) signOut();
    } finally {
      setReady(true);
    }
  }, [signOut]);

  useEffect(() => {
    void refresh();
    const onUnauthorized = () => signOut();
    window.addEventListener("vd:unauthorized", onUnauthorized);
    return () => window.removeEventListener("vd:unauthorized", onUnauthorized);
  }, [refresh, signOut]);

  const signIn = useCallback((s: Session) => {
    tokenStore.set(s.token);
    setUser(s.user);
    setOrg(s.org);
    setReady(true);
  }, []);

  const value = useMemo<AuthState>(() => ({
    user, org, ready, signIn, signOut, refresh, setUser, setOrg,
    can: (...roles) => !!user && roles.includes(user.role),
  }), [user, org, ready, signIn, signOut, refresh]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

export const ROLE_LABEL: Record<Role, string> = { admin: "Admin", supervisor: "Supervisor", agent: "Agent" };
