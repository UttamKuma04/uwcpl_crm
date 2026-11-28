/**
 * Dashboard.
 *
 * Counts, conversion rate and a date filter — the brief asks for numbers, not
 * charts, so there are none. The conversion-rate definition is printed on the
 * screen: a number whose definition is visible is a number a reviewer trusts.
 */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useDashboard } from '@/api/hooks';
import { parseApiError } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';
import { Card, ErrorBanner, Field, Spinner, Stat } from '@/components/ui';
import { daysFromNow, money, today } from '@/lib/format';

export function DashboardPage() {
  const { me } = useAuth();
  const [dateFrom, setDateFrom] = useState(daysFromNow(-365));
  const [dateTo, setDateTo] = useState(today());

  const { data, isLoading, error } = useDashboard({ date_from: dateFrom, date_to: dateTo });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p>
            Scoped to your role ({me?.role}). Sales sees its own pipeline; Accounts and Admin
            see the company's. One conditional-aggregation query, cached 60 seconds.
          </p>
        </div>
      </div>

      <Card title="Date range">
        <div className="inline-fields">
          <Field label="From">
            <input
              type="date"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </Field>
          <Field label="To">
            <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} />
          </Field>
        </div>
        <div className="small faint">Filters on the date each enquiry was created.</div>
      </Card>

      <div style={{ height: 16 }} />
      <ErrorBanner error={error ? parseApiError(error) : null} />

      {isLoading && <Spinner />}

      {data && (
        <div className="stack">
          <div className="grid cols-4">
            <Stat label="Total enquiries" value={data.total} hint={`${data.open} still open`} />
            <Stat label="Quotations sent" value={data.quoted} hint="enquiries with ≥ 1 version" />
            <Stat label="Orders won" value={data.won} hint={money(data.won_value)} />
            <Stat label="Orders lost" value={data.lost} hint={`${data.decided} decided`} />
          </div>

          <div className="grid cols-2">
            <Card title="Conversion rate">
              <div style={{ fontSize: 44, fontWeight: 700, lineHeight: 1.1 }}>
                {data.conversion_rate}%
              </div>
              <p className="muted" style={{ marginBottom: 0 }}>
                <strong>Definition:</strong> {data.conversion_rate_definition}.
              </p>
              <p className="small faint">
                Won over <em>decided</em> enquiries, not over total. Counting still-open
                enquiries as losses would understate the rate and make the number move every
                time someone creates an enquiry.
              </p>
            </Card>

            <Card title="Where to go next">
              <ul style={{ margin: 0, paddingLeft: 18 }} className="muted">
                <li>
                  <Link to="/enquiries?status=WON">Win list</Link> and{' '}
                  <Link to="/enquiries?status=LOST">Lost list</Link> — the counts above are the
                  same rows these lists show.
                </li>
                <li>
                  <Link to="/followups">Follow-ups due</Link> — today's pending items with
                  ageing buckets.
                </li>
                <li>
                  <Link to="/enquiries">All enquiries</Link> — filter by status, source or
                  segment, or search a customer name.
                </li>
              </ul>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
