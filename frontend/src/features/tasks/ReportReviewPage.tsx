/**
 * Site report review — must-have 7.
 *
 * The team leader sees the measured values and the photos, then approves or
 * rejects with a comment. Rejection requires a comment: the technician has to
 * know what to correct, and the server refuses an empty one.
 */
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { parseApiError, type ParsedApiError } from '@/api/client';
import { useReportAction, useSiteReport } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import { Badge, Card, Empty, ErrorBanner, Field, Spinner, StatusBadge } from '@/components/ui';
import { dateTime } from '@/lib/format';

export function ReportReviewPage() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: report, isLoading, error } = useSiteReport(id);
  const approve = useReportAction(id ?? 0, 'approve');
  const reject = useReportAction(id ?? 0, 'reject');
  const [comment, setComment] = useState('');
  const [actionError, setActionError] = useState<ParsedApiError | null>(null);

  async function act(mode: 'approve' | 'reject') {
    setActionError(null);
    try {
      await (mode === 'approve' ? approve : reject).mutateAsync({ comment });
      setComment('');
    } catch (caught) {
      setActionError(parseApiError(caught));
    }
  }

  if (isLoading) return <Spinner />;
  if (error) return <ErrorBanner error={parseApiError(error)} />;
  if (!report) return <Empty>Report not found.</Empty>;

  const reviewable = can('report.review') && report.task_status === 'SUBMITTED';
  const busy = approve.isPending || reject.isPending;

  return (
    <>
      <div className="page-head">
        <div>
          <div className="row">
            <h1>Site report</h1>
            <StatusBadge status={report.task_status} />
            <Badge tone="neutral">attempt {report.attempt}</Badge>
          </div>
          <p>
            <Link className="mono" to={`/enquiries/${report.task}`}>
              {report.enquiry_code}
            </Link>{' '}
            · {report.customer_name} · filed by {report.technician_name}
          </p>
        </div>
        <Link className="btn" to="/tasks">
          Back to site visits
        </Link>
      </div>

      <ErrorBanner error={actionError} />

      <div className="grid cols-2">
        <div className="stack">
          <Card title="Measurements">
            <dl className="dl">
              <dt>Height</dt>
              <dd>
                {report.height} {report.unit}
              </dd>
              <dt>Width</dt>
              <dd>
                {report.width} {report.unit}
              </dd>
              <dt>Plant type</dt>
              <dd>{report.plant_type?.label ?? '—'}</dd>
              <dt>Erection location</dt>
              <dd>{report.erection_location || '—'}</dd>
              <dt>Water sample ID</dt>
              <dd className="mono">{report.water_sample_id || '—'}</dd>
              <dt>Layout notes</dt>
              <dd>{report.layout_notes || '—'}</dd>
              <dt>Captured on site</dt>
              <dd>{dateTime(report.captured_at)}</dd>
              <dt>GPS</dt>
              <dd className="mono">
                {report.gps_lat && report.gps_lng ? `${report.gps_lat}, ${report.gps_lng}` : '—'}
              </dd>
              <dt>Submitted</dt>
              <dd>{dateTime(report.submitted_at)}</dd>
            </dl>
            <p className="small faint" style={{ marginBottom: 0 }}>
              Captured time and GPS are the device's, not the upload's — which is what makes them
              worth recording at all.
            </p>
          </Card>

          {report.reviewed_at && (
            <Card title="Review outcome">
              <dl className="dl">
                <dt>Reviewed by</dt>
                <dd>{report.reviewed_by?.full_name ?? '—'}</dd>
                <dt>Reviewed at</dt>
                <dd>{dateTime(report.reviewed_at)}</dd>
                <dt>Comment</dt>
                <dd>{report.review_comment || '—'}</dd>
              </dl>
              <p className="small faint" style={{ marginBottom: 0 }}>
                The comment is returned by <code>GET /site-reports/{'{id}'}/</code> so the
                technician sees it on the mobile app, corrects the report and resubmits as a new
                attempt. The earlier attempt's values are kept, not overwritten.
              </p>
            </Card>
          )}
        </div>

        <div className="stack">
          <Card title={`Photos (${report.photos.length})`}>
            {report.photos.length === 0 ? (
              <Empty>No photos attached.</Empty>
            ) : (
              <div className="photos">
                {report.photos.map((photo) => (
                  <figure key={photo.id}>
                    <img src={photo.url} alt={`Site photo ${photo.sort_order + 1}`} />
                    <figcaption>
                      {dateTime(photo.taken_at)}
                      {photo.gps_lat ? ` · ${photo.gps_lat}, ${photo.gps_lng}` : ''}
                    </figcaption>
                  </figure>
                ))}
              </div>
            )}
          </Card>

          {reviewable ? (
            <Card title="Approve or reject">
              <Field
                label="Comment"
                help="Optional when approving. Required when rejecting — the server refuses an empty rejection."
              >
                <textarea
                  value={comment}
                  placeholder="Width looks wrong against the drawing, please re-measure…"
                  onChange={(event) => setComment(event.target.value)}
                />
              </Field>
              <div className="row">
                <button className="primary" disabled={busy} onClick={() => void act('approve')}>
                  {approve.isPending ? 'Approving…' : 'Approve'}
                </button>
                <button
                  className="danger"
                  disabled={busy || !comment.trim()}
                  onClick={() => void act('reject')}
                >
                  {reject.isPending ? 'Rejecting…' : 'Reject'}
                </button>
              </div>
            </Card>
          ) : (
            <Card title="Review">
              <p className="muted" style={{ margin: 0 }}>
                {report.task_status === 'SUBMITTED'
                  ? 'Only the team leader who raised this visit (or an Admin) can review it.'
                  : `This report is ${report.task_status.toLowerCase().replace('_', ' ')} and is no longer awaiting review.`}
              </p>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
