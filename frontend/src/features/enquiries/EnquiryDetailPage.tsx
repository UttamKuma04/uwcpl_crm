/**
 * Enquiry detail — the screen the whole workflow passes through.
 *
 * What is offered depends on the enquiry's status and on `can(action)` from
 * /me/. The audit trail at the bottom is the brief's "timestamp and user for
 * every status change", read straight from enquiry_event.
 */
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { parseApiError } from '@/api/client';
import { useEnquiry } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import { Badge, Card, Empty, ErrorBanner, Spinner, StatusBadge } from '@/components/ui';
import { date, dateTime, money } from '@/lib/format';
import {
  AssignTLPanel,
  AssignVisitPanel,
  ClassifyPanel,
  CloseDialog,
  FollowUpPanel,
  QuotationDialog,
} from './EnquiryActions';

const QUOTABLE = new Set(['CLASSIFIED', 'APPROVED', 'QUOTED']);

export function EnquiryDetailPage() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: enquiry, isLoading, error } = useEnquiry(id);
  const [dialog, setDialog] = useState<'quote' | 'win' | 'lose' | null>(null);

  if (isLoading) return <Spinner />;
  if (error) return <ErrorBanner error={parseApiError(error)} />;
  if (!enquiry) return <Empty>Enquiry not found.</Empty>;

  const versions = enquiry.quotations.length;
  const nextVersion = versions + 1;
  const canQuote = can('quotation.create') && QUOTABLE.has(enquiry.status) && versions < 3;
  const canClose = can('enquiry.close') && enquiry.status === 'QUOTED';

  return (
    <>
      <div className="page-head">
        <div>
          <div className="row">
            <h1 className="mono">{enquiry.code}</h1>
            <StatusBadge status={enquiry.status} label={enquiry.status_label} />
            {enquiry.is_critical && <Badge tone="danger">critical</Badge>}
            {enquiry.escalated_at && <Badge tone="warn">escalated</Badge>}
          </div>
          <p>
            {enquiry.customer.name}
            {enquiry.customer.city ? ` · ${enquiry.customer.city}` : ''} · created{' '}
            {date(enquiry.created_at)}
          </p>
        </div>
        <div className="row">
          {canQuote && (
            <button className="primary" onClick={() => setDialog('quote')}>
              {versions === 0 ? 'Create quotation V1' : `Revise to V${nextVersion}`}
            </button>
          )}
          {canClose && (
            <>
              <button className="primary" onClick={() => setDialog('win')}>
                Mark won
              </button>
              <button className="danger" onClick={() => setDialog('lose')}>
                Mark lost
              </button>
            </>
          )}
          <Link className="btn" to="/enquiries">
            Back to list
          </Link>
        </div>
      </div>

      <div className="grid cols-2">
        <div className="stack">
          <Card title="Details">
            <dl className="dl">
              <dt>Requirement</dt>
              <dd>{enquiry.requirement}</dd>
              <dt>Source</dt>
              <dd>{enquiry.source.label}</dd>
              <dt>Type</dt>
              <dd>{enquiry.enquiry_type ? enquiry.enquiry_type.replace('_', ' ') : 'Not classified'}</dd>
              <dt>Segment</dt>
              <dd>
                {enquiry.segment || '—'}
                {enquiry.plant_type ? ` · ${enquiry.plant_type.code}` : ''}
              </dd>
              <dt>Owner</dt>
              <dd>{enquiry.owner?.full_name ?? '—'}</dd>
              <dt>Team leader</dt>
              <dd>{enquiry.assigned_tl?.full_name ?? '—'}</dd>
              <dt>Next follow-up</dt>
              <dd>{date(enquiry.next_follow_up_date)}</dd>
              {enquiry.status === 'WON' && (
                <>
                  <dt>PO amount</dt>
                  <dd>
                    <strong>{money(enquiry.po_amount)}</strong>
                  </dd>
                  <dt>Order date</dt>
                  <dd>{date(enquiry.order_date)}</dd>
                </>
              )}
              {enquiry.status === 'LOST' && (
                <>
                  <dt>Lost reason</dt>
                  <dd>{enquiry.lost_reason?.label ?? '—'}</dd>
                </>
              )}
            </dl>
          </Card>

          <Card title="Contact">
            <dl className="dl">
              <dt>Customer</dt>
              <dd>{enquiry.customer.name}</dd>
              <dt>Contact person</dt>
              <dd>{enquiry.customer.contact_person || '—'}</dd>
              <dt>Phone</dt>
              <dd>{enquiry.customer.phone || '—'}</dd>
              <dt>Email</dt>
              <dd>{enquiry.customer.email || '—'}</dd>
              <dt>Location</dt>
              <dd>
                {[enquiry.customer.city, enquiry.customer.state].filter(Boolean).join(', ') || '—'}
              </dd>
            </dl>
          </Card>

          {/* Status-driven action panels. */}
          {enquiry.status === 'NEW' && can('enquiry.classify') && (
            <ClassifyPanel enquiry={enquiry} />
          )}
          {enquiry.status === 'ROUTED' && can('enquiry.assign_tl') && (
            <AssignTLPanel enquiry={enquiry} />
          )}
          {enquiry.status === 'TL_ASSIGNED' && can('task.assign') && (
            <AssignVisitPanel enquiry={enquiry} />
          )}
          {can('followup.log') && enquiry.status !== 'WON' && enquiry.status !== 'LOST' && (
            <FollowUpPanel enquiry={enquiry} />
          )}
        </div>

        <div className="stack">
          <Card title={`Quotations (${versions}/3)`} tight>
            {versions === 0 ? (
              <Empty>No quotation yet.</Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Version</th>
                      <th>Status</th>
                      <th className="num">Subtotal</th>
                      <th className="num">GST</th>
                      <th className="num">Total</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {enquiry.quotations.map((quotation) => (
                      <tr key={quotation.id}>
                        <td>
                          <strong>V{quotation.version}</strong>
                        </td>
                        <td>
                          <Badge
                            tone={
                              quotation.status === 'SENT'
                                ? 'ok'
                                : quotation.status === 'SUPERSEDED'
                                  ? 'neutral'
                                  : 'info'
                            }
                          >
                            {quotation.status_label}
                          </Badge>
                        </td>
                        <td className="num">{money(quotation.subtotal)}</td>
                        <td className="num">{money(quotation.tax_total)}</td>
                        <td className="num">
                          <strong>{money(quotation.grand_total)}</strong>
                        </td>
                        <td>
                          <Link to={`/quotations/${quotation.id}`}>open</Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card title="Site visits" tight>
            {enquiry.tasks.length === 0 ? (
              <Empty>No site visit assigned.</Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Technician</th>
                      <th>Status</th>
                      <th>Due</th>
                      <th>Assigned by</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {enquiry.tasks.map((task) => (
                      <tr key={task.id}>
                        <td>{task.assigned_to_name}</td>
                        <td>
                          <StatusBadge status={task.status} label={task.status_label} />
                        </td>
                        <td className="small">{date(task.due_date)}</td>
                        <td className="small faint">{task.assigned_by_name}</td>
                        <td>
                          {can('task.view') && <Link to="/tasks">tasks →</Link>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card title="Follow-up history" tight>
            {enquiry.followups.length === 0 ? (
              <Empty>No remarks logged.</Empty>
            ) : (
              <ul className="timeline" style={{ padding: 16 }}>
                {enquiry.followups.map((followup) => (
                  <li key={followup.id}>
                    <div>{followup.remark}</div>
                    <div className="when">
                      {followup.created_by?.full_name ?? 'system'} · {dateTime(followup.created_at)}{' '}
                      · next: {date(followup.next_follow_up_date)}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title="Audit trail">
            <p className="small faint" style={{ marginTop: 0 }}>
              Written by <code>transition()</code> in the same transaction as the status change.
              Append-only: the API exposes no way to edit or delete these rows.
            </p>
            <ul className="timeline">
              {enquiry.events.map((event) => (
                <li key={event.id}>
                  <div>
                    <strong>{event.from_status || 'created'}</strong> → {event.to_status}
                  </div>
                  {event.comment && <div className="small">{event.comment}</div>}
                  <div className="when">
                    {event.actor?.full_name ?? 'system'} · {dateTime(event.created_at)}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      {dialog === 'quote' && (
        <QuotationDialog
          enquiry={enquiry}
          nextVersion={nextVersion}
          onClose={() => setDialog(null)}
        />
      )}
      {(dialog === 'win' || dialog === 'lose') && (
        <CloseDialog enquiry={enquiry} mode={dialog} onClose={() => setDialog(null)} />
      )}
    </>
  );
}
