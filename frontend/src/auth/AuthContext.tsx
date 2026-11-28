/**
 * Auth state, derived entirely from the server.
 *
 * `me.actions` and `me.menus` come from GET /me/, which reads the same
 * PERMISSIONS dict the backend enforces with. Nothing in this file maps a role
 * to a capability — if it did, the two would drift and the UI would start
 * offering buttons that 403.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { api, parseApiError, refreshAccessToken, registerAuthLostHandler, setAccessToken } from '@/api/client';
import type { Me, MenuKey } from '@/api/types';

interface AuthState {
  me: Me | null;
  /** True until the startup refresh attempt has settled. */
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  can: (action: string) => boolean;
  hasMenu: (menu: MenuKey) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    registerAuthLostHandler(() => {
      setAccessToken(null);
      setMe(null);
    });
  }, []);

  useEffect(() => {
    // The access token only ever lived in memory, so a reload has none. The
    // HttpOnly refresh cookie survives, so try once to restore the session.
    let cancelled = false;
    (async () => {
      const token = await refreshAccessToken();
      if (token) {
        try {
          const response = await api.get<Me>('/me/');
          if (!cancelled) setMe(response.data);
        } catch {
          setAccessToken(null);
        }
      }
      if (!cancelled) setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    try {
      const response = await api.post<{ access: string; user: Me }>('/auth/login/', {
        email,
        password,
      });
      setAccessToken(response.data.access);
      setMe(response.data.user);
    } catch (error) {
      throw parseApiError(error);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout/');
    } finally {
      // Clear local state even if the blacklist call failed: the user asked to
      // be logged out, and the refresh token expires on its own.
      setAccessToken(null);
      setMe(null);
    }
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      me,
      loading,
      login,
      logout,
      can: (action: string) => Boolean(me?.actions.includes(action)),
      hasMenu: (menu: MenuKey) => Boolean(me?.menus.includes(menu)),
    }),
    [me, loading, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>');
  return context;
}
