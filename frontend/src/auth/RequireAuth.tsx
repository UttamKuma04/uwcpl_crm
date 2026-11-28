/**
 * Route guards.
 *
 * These hide what a role cannot use. They are *not* the security boundary —
 * every endpoint behind them returns 403 on its own, which is what the RBAC
 * matrix test asserts. Hiding a button is courtesy; the server is the gate.
 */
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from './AuthContext';
import type { MenuKey } from '@/api/types';

export function RequireAuth() {
  const { me, loading } = useAuth();
  const location = useLocation();

  if (loading) return <div className="spinner">Restoring session…</div>;
  if (!me) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  return <Outlet />;
}

export function RequireMenu({ menu }: { menu: MenuKey }) {
  const { hasMenu, me } = useAuth();
  if (!me) return <Navigate to="/login" replace />;
  if (!hasMenu(menu)) {
    return (
      <div className="banner error">
        Your role ({me.role}) does not have access to this screen. The endpoint behind it
        returns 403 as well — this is not a UI-only restriction.
      </div>
    );
  }
  return <Outlet />;
}

/** Where a role should land after login, given the menus it actually has. */
export function useHomePath(): string {
  const { me } = useAuth();
  if (!me) return '/login';
  const first = me.menus[0];
  return first === 'admin' ? '/dashboard' : `/${first ?? 'dashboard'}`;
}
