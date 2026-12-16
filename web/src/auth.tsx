import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, setToken, type Role, type User } from "./api";

interface AuthCtx { user: User | null; loading: boolean; login: (e: string, p: string) => Promise<void>; logout: () => void; can: (r: Role) => boolean }
const Ctx = createContext<AuthCtx>(null!);
const RANK: Record<Role, number> = { technician: 1, supervisor: 2, admin: 3 };

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!localStorage.getItem("fm_token")) { setLoading(false); return; }
    api.me().then(setUser).catch(() => setToken(null)).finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const r = await api.login(email, password);
    setToken(r.access_token);
    setUser(r.user);
  };
  const logout = () => { setToken(null); setUser(null); };
  const can = (r: Role) => !!user && RANK[user.role] >= RANK[r];
  return <Ctx.Provider value={{ user, loading, login, logout, can }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);
