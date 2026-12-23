import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { SESSION_EXPIRED_EVENT, setAccessToken } from "@/services/apiClient";
import { authApi, type LoginInput, type RegisterInput } from "@/services/authApi";
import type { SelfAssignableRole, UserMe } from "@/types/api";

export interface AuthContextValue {
  user: UserMe | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (input: LoginInput) => Promise<UserMe>;
  register: (input: RegisterInput) => Promise<UserMe>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  activateCapability: (role: SelfAssignableRole) => Promise<UserMe>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserMe | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    // Restore session silently via HttpOnly refresh cookie if CSRF cookie exists.
    if (!document.cookie.includes("ac_csrf_token=")) {
      setIsLoading(false);
      return;
    }

    authApi
      .refresh()
      .then((res) => {
        if (!active) return;
        setAccessToken(res.access_token);
        setUser(res.user);
      })
      .catch(() => {
        if (!active) return;
        setAccessToken(null);
        setUser(null);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const handleExpired = () => {
      setAccessToken(null);
      setUser(null);
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, handleExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, handleExpired);
  }, []);

  const login = useCallback(async (input: LoginInput) => {
    const res = await authApi.login(input);
    setAccessToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    return authApi.register(input);
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const me = await authApi.me();
    setUser(me);
  }, []);

  const activateCapability = useCallback(async (role: SelfAssignableRole) => {
    const updated = await authApi.activateCapability(role);
    setUser(updated);
    return updated;
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: Boolean(user),
      login,
      register,
      logout,
      refreshUser,
      activateCapability,
    }),
    [user, isLoading, login, register, logout, refreshUser, activateCapability],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
