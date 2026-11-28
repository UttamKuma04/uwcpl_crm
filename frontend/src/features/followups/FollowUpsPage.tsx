/**
 * Follow-ups due — must-have 9.
 *
 * Today's pending items, with the three ageing buckets. Both the ageing and
 * the bucket come from the server, computed in SQL, so the numbers stay right
 * under pagination and the definition is stated once.
 */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { parseApiError, type ParsedApiError } from '@/api/client';
import { useDueFollowUps, useLogFollowUp } from '@/api/hooks';
import type { DueFollowUpRow } from '@/api/types';
import { Badge, Card, Empty, ErrorBanner, Field, Modal, Spinner, StatusBadge } from '@/components/ui';
import { date, daysFromNow } from '@/lib/format';

const BUCKETS = ['0-30', '31-90', '90+'] as const;

function bucketTone(bucket: string): string {
  if (bucket === '0-30') return 'ok';
  if (bucket === '31-90') return 'warn';
  return 'danger';
}

export function FollowUpsPage() {
  const [bucket, setBucket] = useState('');
  const { data, isLoading, error } = useDueFollowUps(bucket ? { bucket } : {});
  const [target, setTarget] = useState<DueFollowUpRow | null>(null);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Follow-ups due</h1>
          <p>
            Everything due today or earlier that is not already Won or Lost. Supported by a
            partial index covering exactly those rows.
          </p>
        </div>
      </div>

      <ErrorBanner error={error ? parseApiError(error) : null} />

      <div className="grid cols-4">
        <Card>
          <div className="stat" style={{ border: 'none', boxShadow: 'none', padding: 0 }}>
            <div className="label">Total pending</div>
            <div className="value">{data?.total ?? '—'}</div>
          </div>
        </Card>
        {BUCKETS.map((name) => (
          <Card key={name}>
            <div className="stat" style={{ border: 'none', boxShadow: 'none', padding: 0 }}>
              <div className="label">{name} days old</div>
              <div className="value">{data?.buckets?.[name] ?? 0}</div>
              <div className="hint">
                <button
                  className="ghost small"
                  onClick={() => setBucket(bucket === name ? '' : name)}
                >
                  {bucket === name ? 'clear filter' : 'filter'}
                </button>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <div style={{ height: 16 }} />

      <Card
        title={bucket ? `Pending · ${bucket} days` : 'Pending'}
        actions={<span className="small faint">{data?.ageing_definition}</span>}
        tight
      >
        {isLoading ? (
          <Spinner />
        ) : !data || data.results.length === 0 ? (
          <Empty>Nothing due. Either everything is chased, or no dates are set yet.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Enquiry</th>
                  <th>Customer</th>
                  <th>Phone</th>
                  <th>Status</th>
                  <th>Due</th>
                  <th className="num">Age (days)</th>
                  <th>Bucket</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <Link className="mono" to={`/enquiries/${row.id}`}>
                        {row.code}
                      </Link>
                    </td>
                    <td>
                      {row.customer_name}
                      <div className="small faint">{row.customer_city || '—'}</div>
                    </td>
                    <td className="small mono">{row.phone || '—'}</td>
                    <td>
                      <StatusBadge status={row.status} label={row.status_label} />
                    </td>
                    <td className="small">{date(row.next_follow_up_date)}</td>
                    <td className="num">{row.age_days}</td>
                    <td>
                      <Badge tone={bucketTone(row.ageing_bucket)}>{row.ageing_bucket}</Badge>
                    </td>
                    <td>
                      <button className="small primary" onClick={() => setTarget(row)}>
                        Log remark
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {target && <RemarkDialog row={target} onClose={() => setTarget(null)} />}
    </>
  );
}

/** Saving a remark also sets the next date — one requirement, one transaction. */
function RemarkDialog({ row, onClose }: { row: DueFollowUpRow; onClose: () => void }) {
  const log = useLogFollowUp(row.id);
  const [remark, setRemark] = useState('');
  const [nextDate, setNextDate] = useState(daysFromNow(7));
  const [error, setError] = useState<ParsedApiError | null>(null);

  async function submit() {
    setError(null);
    try {
      await log.mutateAsync({ remark, next_follow_up_date: nextDate });
      onClose();
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Modal
      title={`Follow up — ${row.code}`}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose}>Cancel</button>
          <button
            className="primary"
            onClick={() => void submit()}
            disabled={!remark.trim() || log.isPending}
          >
            {log.isPending ? 'Saving…' : 'Save'}
          </button>
        </>
      }
    >
      <ErrorBanner error={error} />
      <p className="muted" style={{ marginTop: 0 }}>
        {row.customer_name} — {row.requirement}
      </p>
      <Field label="Remark *">
        <textarea
          value={remark}
          placeholder="Spoke to the customer, revised drawing promised this week…"
          onChange={(event) => setRemark(event.target.value)}
        />
      </Field>
      <Field
        label="Next follow-up date *"
        help="Must be in the future. Saved in the same transaction as the remark, so an enquiry can never lose its next date."
      >
        <input
          type="date"
          value={nextDate}
          min={daysFromNow(1)}
          onChange={(event) => setNextDate(event.target.value)}
        />
      </Field>
    </Modal>
  );
}
