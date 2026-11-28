/**
 * Enquiry list.
 *
 * Filters go to the server (django-filter), not to a client-side array: the
 * list is cursor-paginated, so filtering in the browser would only ever filter
 * the current page.
 */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { parseApiError } from '@/api/client';
import { useEnquiries, useLookups } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import { Badge, Card, Empty, ErrorBanner, Spinner, StatusBadge } from '@/components/ui';
import { date, money } from '@/lib/format';

const STATUSES = [
  'NEW',
  'CLASSIFIED',
  'ROUTED',
  'TL_ASSIGNED',
  'VISIT_ASSIGNED',
  'IN_PROGRESS',
  'SUBMITTED',
  'APPROVED',
  'REJECTED',
  'QUOTED',
  'WON',
  'LOST',
];

export function EnquiryListPage() {
  const { can } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const { data: lookups } = useLookups();

  const [search, setSearch] = useState(searchParams.get('q') ?? '');
  const [debounced, setDebounced] = useState(search);
  const [cursor, setCursor] = useState<string | null>(null);

  // 300 ms debounce: without it, typing "sharma" fires six requests.
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const status = searchParams.get('status') ?? '';
  const segment = searchParams.get('segment') ?? '';
  const source = searchParams.get('source') ?? '';

  const params = useMemo(() => {
    const next: Record<string, unknown> = {};
    if (status) next.status = status;
    if (segment) next.segment = segment;
    if (source) next.source = source;
    if (debounced) next.q = debounced;
    if (cursor) next.cursor = cursor;
    return next;
  }, [status, segment, source, debounced, cursor]);

  const { data, isLoading, isFetching, error } = useEnquiries(params);

  function setFilter(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next);
    setCursor(null); // a new filter invalidates the current cursor
  }

  function cursorFrom(url: string | null): string | null {
    if (!url) return null;
    return new URL(url, window.location.origin).searchParams.get('cursor');
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Enquiries</h1>
          <p>
            Scoped by role: Sales sees its own, a Team Leader sees what is assigned to them, the
            Design Manager sees the Plants pipeline, Accounts and Admin see everything.
          </p>
        </div>
        {can('enquiry.create') && (
          <Link className="btn primary" to="/enquiries/new">
            New enquiry
          </Link>
        )}
      </div>

      <Card title="Filters">
        <div className="inline-fields">
          <div className="field">
            <label>Search</label>
            <input
              placeholder="Customer name or ENQ-2026-0001"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <div className="help">Matched against the trigram index on customer name.</div>
          </div>
          <div className="field">
            <label>Status</label>
            <select value={status} onChange={(event) => setFilter('status', event.target.value)}>
              <option value="">All</option>
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Segment</label>
            <select value={segment} onChange={(event) => setFilter('segment', event.target.value)}>
              <option value="">All</option>
              {lookups?.segments.map((option) => (
                <option key={option.code} value={option.code}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Source</label>
            <select value={source} onChange={(event) => setFilter('source', event.target.value)}>
              <option value="">All</option>
              {lookups?.source_channels.map((option) => (
                <option key={option.id} value={String(option.id)}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Card>

      <div style={{ height: 16 }} />
      <ErrorBanner error={error ? parseApiError(error) : null} />

      <Card
        title={`Results${isFetching ? ' · refreshing…' : ''}`}
        actions={
          <div className="row">
            <button
              className="small"
              disabled={!data?.previous}
              onClick={() => setCursor(cursorFrom(data?.previous ?? null))}
            >
              ← Previous
            </button>
            <button
              className="small"
              disabled={!data?.next}
              onClick={() => setCursor(cursorFrom(data?.next ?? null))}
            >
              Next →
            </button>
          </div>
        }
        tight
      >
        {isLoading ? (
          <Spinner />
        ) : !data || data.results.length === 0 ? (
          <Empty>No enquiries match these filters.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Enquiry ID</th>
                  <th>Customer</th>
                  <th>Source</th>
                  <th>Type / Segment</th>
                  <th>Status</th>
                  <th>Owner</th>
                  <th>Team leader</th>
                  <th>Next follow-up</th>
                  <th className="num">PO value</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <Link className="mono" to={`/enquiries/${row.id}`}>
                        {row.code}
                      </Link>
                      {row.is_critical && (
                        <>
                          {' '}
                          <Badge tone="danger">critical</Badge>
                        </>
                      )}
                      {row.escalated_at && (
                        <>
                          {' '}
                          <Badge tone="warn">escalated</Badge>
                        </>
                      )}
                    </td>
                    <td>
                      {row.customer_name}
                      <div className="small faint">{row.customer_city || '—'}</div>
                    </td>
                    <td className="small">{row.source_label}</td>
                    <td className="small">
                      {row.enquiry_type ? row.enquiry_type.replace('_', ' ') : '—'}
                      <div className="faint">
                        {row.segment || '—'}
                        {row.plant_type_code ? ` · ${row.plant_type_code}` : ''}
                      </div>
                    </td>
                    <td>
                      <StatusBadge status={row.status} label={row.status_label} />
                    </td>
                    <td className="small">{row.owner_name ?? '—'}</td>
                    <td className="small">{row.assigned_tl_name ?? '—'}</td>
                    <td className="small">{date(row.next_follow_up_date)}</td>
                    <td className="num small">{row.po_amount ? money(row.po_amount) : '—'}</td>
                    <td className="small faint">{date(row.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="small faint" style={{ marginTop: 10 }}>
        Cursor pagination, 25 per page. There is deliberately no total count — counting would
        reintroduce the full scan the cursor exists to avoid. Totals live on the dashboard.
      </p>
    </>
  );
}
