/**
 * Site visits.
 *
 * One screen serving two roles, because the data is the same and the queryset
 * is already scoped server-side: a team leader sees the visits they raised and
 * reviews their reports, a technician sees only their own tasks and files the
 * report. Guessing another technician's task id returns 404, not 403.
 */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { parseApiError, type ParsedApiError } from '@/api/client';
import { useCreateSiteReport, useStartTask, useTasks } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import type { SiteTask } from '@/api/types';
import { Badge, Card, Empty, ErrorBanner, Field, Modal, Spinner, StatusBadge } from '@/components/ui';
import { date, dateTime } from '@/lib/format';

const TASK_STATUSES = ['ASSIGNED', 'IN_PROGRESS', 'SUBMITTED', 'APPROVED', 'REJECTED'];

export function TaskListPage() {
  const { can, me } = useAuth();
  const [status, setStatus] = useState('');
  const { data, isLoading, error } = useTasks(status ? { status } : {});
  const startTask = useStartTask();
  const [reportFor, setReportFor] = useState<SiteTask | null>(null);
  const [actionError, setActionError] = useState<ParsedApiError | null>(null);

  async function start(task: SiteTask) {
    setActionError(null);
    try {
      await startTask.mutateAsync(task.id);
    } catch (caught) {
      setActionError(parseApiError(caught));
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Site visits</h1>
          <p>
            {me?.role === 'TECHNICIAN'
              ? 'Your assigned visits. Start one when you arrive on site, then file the report.'
              : 'Visits you raised. Open a submitted report to approve or reject it.'}{' '}
            Every status change records who made it and when.
          </p>
        </div>
      </div>

      <Card title="Filter">
        <div className="inline-fields">
          <Field label="Status">
            <select value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="">All five statuses</option>
              {TASK_STATUSES.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </Card>

      <div style={{ height: 16 }} />
      <ErrorBanner error={error ? parseApiError(error) : actionError} />

      <Card title="Tasks" tight>
        {isLoading ? (
          <Spinner />
        ) : !data || data.results.length === 0 ? (
          <Empty>No site visits assigned.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Enquiry</th>
                  <th>Customer</th>
                  <th>Plant</th>
                  <th>Technician</th>
                  <th>Status</th>
                  <th>Due</th>
                  <th>Timeline</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((task) => (
                  <tr key={task.id}>
                    <td>
                      <Link className="mono" to={`/enquiries/${task.enquiry}`}>
                        {task.enquiry_code}
                      </Link>
                    </td>
                    <td>
                      {task.customer_name}
                      <div className="small faint">{task.customer_city || '—'}</div>
                    </td>
                    <td>
                      {task.plant_type_code ? <Badge tone="brand">{task.plant_type_code}</Badge> : '—'}
                    </td>
                    <td className="small">{task.assigned_to.full_name}</td>
                    <td>
                      <StatusBadge status={task.status} label={task.status_label} />
                    </td>
                    <td className="small">{date(task.due_date)}</td>
                    <td className="small faint">
                      {task.started_at ? `started ${dateTime(task.started_at)}` : 'not started'}
                      {task.submitted_at ? <div>submitted {dateTime(task.submitted_at)}</div> : null}
                    </td>
                    <td>
                      <div className="row">
                        {can('task.progress') && task.status === 'ASSIGNED' && (
                          <button className="small primary" onClick={() => void start(task)}>
                            Start
                          </button>
                        )}
                        {can('report.create') &&
                          (task.status === 'IN_PROGRESS' || task.status === 'REJECTED') && (
                            <button className="small primary" onClick={() => setReportFor(task)}>
                              File report
                            </button>
                          )}
                        {task.latest_report_id && (
                          <Link className="btn small" to={`/site-reports/${task.latest_report_id}`}>
                            {can('report.review') && task.status === 'SUBMITTED'
                              ? 'Review'
                              : 'View report'}
                          </Link>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {reportFor && (
        <SiteReportDialog task={reportFor} onClose={() => setReportFor(null)} />
      )}
    </>
  );
}

/**
 * Filing a site report.
 *
 * This posts the exact payload Part 2's mobile app will post, including
 * `client_uuid`, so the contract is exercised by this submission rather than
 * only declared. Re-sending the same uuid returns the same row.
 */
function SiteReportDialog({ task, onClose }: { task: SiteTask; onClose: () => void }) {
  const create = useCreateSiteReport();
  const [height, setHeight] = useState('3.00');
  const [width, setWidth] = useState('10.00');
  const [unit, setUnit] = useState('M');
  const [location, setLocation] = useState('');
  const [notes, setNotes] = useState('');
  const [sample, setSample] = useState('');
  const [error, setError] = useState<ParsedApiError | null>(null);

  async function submit() {
    setError(null);
    try {
      const report = await create.mutateAsync({
        task_id: task.id,
        client_uuid: crypto.randomUUID(),
        height,
        width,
        unit,
        erection_location: location,
        layout_notes: notes,
        water_sample_id: sample,
        captured_at: new Date().toISOString(),
      });
      // Created as a draft, then submitted — the same two steps Part 2 uses so
      // a report can be filed offline and submitted when a signal returns.
      const { api } = await import('@/api/client');
      await api.post(`/site-reports/${report.id}/submit/`);
      onClose();
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Modal
      title={`Site report — ${task.enquiry_code}`}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose}>Cancel</button>
          <button className="primary" onClick={() => void submit()} disabled={create.isPending}>
            {create.isPending ? 'Submitting…' : 'Submit for review'}
          </button>
        </>
      }
    >
      <ErrorBanner error={error} />
      {task.instructions && (
        <div className="banner info small">
          <strong>Instructions:</strong> {task.instructions}
        </div>
      )}
      <div className="inline-fields">
        <Field label="Height *" error={error?.fields?.height?.join(' ')}>
          <input value={height} onChange={(event) => setHeight(event.target.value)} />
        </Field>
        <Field label="Width *" error={error?.fields?.width?.join(' ')}>
          <input value={width} onChange={(event) => setWidth(event.target.value)} />
        </Field>
        <Field label="Unit">
          <select value={unit} onChange={(event) => setUnit(event.target.value)}>
            <option value="MM">Millimetres</option>
            <option value="CM">Centimetres</option>
            <option value="M">Metres</option>
            <option value="FT">Feet</option>
          </select>
        </Field>
      </div>
      <Field label="Erection location">
        <input value={location} onChange={(event) => setLocation(event.target.value)} />
      </Field>
      <Field label="Layout notes">
        <textarea value={notes} onChange={(event) => setNotes(event.target.value)} />
      </Field>
      <Field label="Water sample ID">
        <input value={sample} onChange={(event) => setSample(event.target.value)} />
      </Field>
      <div className="small faint">
        Height and width must be greater than zero: validated by the serializer and by a
        Postgres CHECK constraint behind it. Photo upload is Part 2's job — the presign endpoint
        is already built.
      </div>
    </Modal>
  );
}
