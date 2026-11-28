/**
 * App shell.
 *
 * The navigation is built by filtering a route registry against `me.menus`,
 * which the server computed. The registry here only says "menu key X lives at
 * path Y and is called Z" — it holds no authorisation logic, so a Sales user
 * and a Technician get different menus without this file knowing why.
 */
import { NavLink, Outlet } from 'react-router-dom';
import { apiOrigin } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';
import type { MenuKey } from '@/api/types';
import { Badge } from './ui';

const MENU_ITEMS: { key: MenuKey; path: string; label: string }[] = [
  { key: 'dashboard', path: '/dashboard', label: 'Dashboard' },
  { key: 'enquiries', path: '/enquiries', label: 'Enquiries' },
  { key: 'tasks', path: '/tasks', label: 'Site visits' },
  { key: 'quotations', path: '/quotations', label: 'Quotations' },
  { key: 'followups', path: '/followups', label: 'Follow-ups' },
  { key: 'price-master', path: '/price-master', label: 'Price Master' },
];

export function Layout() {
  const { me, logout, hasMenu } = useAuth();
  if (!me) return null;

  const items = MENU_ITEMS.filter((item) => hasMenu(item.key));

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <strong>UWCPL CRM</strong>
          <span>Sales &amp; Operations</span>
        </div>

        <nav className="nav">
          {items.map((item) => (
            <NavLink
              key={item.key}
              to={item.path}
              className={({ isActive }) => (isActive ? 'active' : undefined)}
            >
              {item.label}
            </NavLink>
          ))}
          {hasMenu('admin') && (
            <a href={`${apiOrigin}/admin/`} target="_blank" rel="noreferrer">
              Django admin ↗
            </a>
          )}
        </nav>

        <div className="sidebar-foot">
          Menus come from <code>GET /me/</code>.<br />
          Every endpoint enforces the same rules server-side.
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="row">
            <a
              className="small muted"
              href={`${apiOrigin}/api/docs/`}
              target="_blank"
              rel="noreferrer"
            >
              API docs ↗
            </a>
          </div>
          <div className="who">
            <div style={{ textAlign: 'right' }}>
              <div style={{ fontWeight: 600 }}>{me.full_name}</div>
              <div className="small faint">{me.email}</div>
            </div>
            <Badge tone="brand">{me.role.replace('_', ' ')}</Badge>
            <button className="small" onClick={() => void logout()}>
              Sign out
            </button>
          </div>
        </header>

        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
