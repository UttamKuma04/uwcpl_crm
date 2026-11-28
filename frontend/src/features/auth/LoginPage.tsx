/**
 * Login.
 *
 * The demo credentials are listed on the screen deliberately: a reviewer
 * should be able to switch roles in two clicks to see that the menus and the
 * 403s actually differ. They are seeded test accounts on a local database.
 */
import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import type { ParsedApiError } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';
import { ErrorBanner, Field } from '@/components/ui';

const DEMO_USERS = [
  ['sales@uwcpl.test', 'Sales'],
  ['tl.rajesh@uwcpl.test', 'Team Leader (STP/ETP)'],
  ['tl.suresh@uwcpl.test', 'Team Leader (DM/RO/Softener/WTP)'],
  ['dm@uwcpl.test', 'Design Manager'],
  ['accounts@uwcpl.test', 'Accounts'],
  ['admin@uwcpl.test', 'Admin'],
  ['tech@uwcpl.test', 'Technician'],
];

const DEMO_PASSWORD = 'uwcpl@2026';

export function LoginPage() {
  const { me, login, loading } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('sales@uwcpl.test');
  const [password, setPassword] = useState(DEMO_PASSWORD);
  const [error, setError] = useState<ParsedApiError | null>(null);
  const [busy, setBusy] = useState(false);

  if (loading) return <div className="login-shell" />;
  if (me) return <Navigate to="/" replace />;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(email, password);
      navigate('/', { replace: true });
    } catch (caught) {
      setError(caught as ParsedApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-shell">
      <form className="login-card" onSubmit={submit}>
        <h1>UWCPL CRM</h1>
        <p className="sub">Universal Water Chemicals Pvt. Ltd. — Sales &amp; Operations</p>

        <ErrorBanner error={error} />

        <Field label="Email">
          <input
            type="email"
            value={email}
            autoComplete="username"
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </Field>
        <Field label="Password">
          <input
            type="password"
            value={password}
            autoComplete="current-password"
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </Field>

        <button className="primary" type="submit" disabled={busy} style={{ width: '100%' }}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>

        <div className="credentials">
          <strong>Demo accounts</strong> — password <code>{DEMO_PASSWORD}</code>
          <table>
            <tbody>
              {DEMO_USERS.map(([demoEmail, role]) => (
                <tr key={demoEmail}>
                  <td className="mono">{demoEmail}</td>
                  <td className="faint">{role}</td>
                  <td>
                    <button
                      type="button"
                      onClick={() => {
                        setEmail(demoEmail);
                        setPassword(DEMO_PASSWORD);
                      }}
                    >
                      use
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </form>
    </div>
  );
}
