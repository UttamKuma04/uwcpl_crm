/**
 * The workflow actions on an enquiry.
 *
 * Each one POSTs to the sub-resource named after the transition —
 * /classify/, /assign-tl/, /win/, /lose/ — rather than PATCHing a status
 * field. That is what makes every state change validated, authorised and
 * audited on the server.
 *
 * Which of these render is driven by two things: the enquiry's current status,
 * and `can(action)` from /me/. Neither is a security decision; the endpoints
 * enforce the same rules.
 */
import { useState } from 'react';
import { parseApiError, type ParsedApiError } from '@/api/client';
import {
  useAssignTask,
  useAssignableUsers,
  useCreateQuotation,
  useEnquiryAction,
  useLogFollowUp,
  useLookups,
  usePriceMaster,
  useRoutingSuggestion,
} from '@/api/hooks';
import type { Enquiry } from '@/api/types';
import { Card, ErrorBanner, Field, Modal } from '@/components/ui';
import { daysFromNow, money, today } from '@/lib/format';

/* ------------------------------------------------------------------ classify */
export function ClassifyPanel({ enquiry }: { enquiry: Enquiry }) {
  const { data: lookups } = useLookups();
  const classify = useEnquiryAction(enquiry.id, 'classify');
  const [enquiryType, setEnquiryType] = useState('SITE_VISIT');
  const [segment, setSegment] = useState('PLANTS');
  const [plantType, setPlantType] = useState('');
  const [error, setError] = useState<ParsedApiError | null>(null);

  const needsSegment = enquiryType === 'SITE_VISIT';
  const needsPlantType = segment === 'PLANTS';

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await classify.mutateAsync({
        enquiry_type: enquiryType,
        segment: needsSegment || segment ? segment : null,
        plant_type_id: plantType ? Number(plantType) : null,
      });
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Card title="Classify this enquiry">
      <form onSubmit={submit}>
        <ErrorBanner error={error} />
        <div className="inline-fields">
          <Field label="Type">
            <select value={enquiryType} onChange={(event) => setEnquiryType(event.target.value)}>
              {lookups?.enquiry_types.map((option) => (
                <option key={option.code} value={option.code}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Segment">
            <select value={segment} onChange={(event) => setSegment(event.target.value)}>
              <option value="">—</option>
              {lookups?.segments.map((option) => (
                <option key={option.code} value={option.code}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
          {needsPlantType && (
            <Field label="Plant type" help="Decides which team leader the visit goes to.">
              <select value={plantType} onChange={(event) => setPlantType(event.target.value)}>
                <option value="">Select…</option>
                {lookups?.plant_types.map((option) => (
                  <option key={option.id} value={String(option.id)}>
                    {option.code} — {option.label}
                  </option>
                ))}
              </select>
            </Field>
          )}
        </div>
        <p className="small faint">
          A Site Visit is routed by segment: Plants goes to the Design Manager, Chemicals and
          Spares &amp; Services go to Sales. A Direct Quotation skips routing entirely.
        </p>
        <button className="primary" disabled={classify.isPending}>
          {classify.isPending ? 'Classifying…' : 'Classify and route'}
        </button>
      </form>
    </Card>
  );
}

/* --------------------------------------------------------------- assign TL */
export function AssignTLPanel({ enquiry }: { enquiry: Enquiry }) {
  const suggestion = useRoutingSuggestion(enquiry.id, true);
  const leaders = useAssignableUsers('TEAM_LEADER');
  const assign = useEnquiryAction(enquiry.id, 'assign-tl');
  const [override, setOverride] = useState('');
  const [error, setError] = useState<ParsedApiError | null>(null);

  async function submit(useRule: boolean) {
    setError(null);
    try {
      await assign.mutateAsync(useRule ? {} : { team_leader_id: Number(override) });
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  const suggested = suggestion.data?.assign_to_user;

  return (
    <Card title="Assign a team leader">
      <ErrorBanner error={error} />
      <div className="banner info">
        <strong>The routing table says: {suggested ? suggested.full_name : '—'}</strong>
        <div className="small">
          Resolved from <code>routing_rule</code> for segment {enquiry.segment || '—'} and plant
          type {enquiry.plant_type?.code ?? '—'}. Change that one row in the Django admin and
          this answer changes immediately — no redeploy.
        </div>
      </div>

      <div className="row">
        <button className="primary" disabled={assign.isPending || !suggested} onClick={() => void submit(true)}>
          Accept routing{suggested ? ` (${suggested.full_name})` : ''}
        </button>
      </div>

      <fieldset style={{ marginTop: 16 }}>
        <legend>Or override for this enquiry only</legend>
        <Field label="Team leader">
          <select value={override} onChange={(event) => setOverride(event.target.value)}>
            <option value="">Select…</option>
            {leaders.data?.map((user) => (
              <option key={user.id} value={String(user.id)}>
                {user.full_name}
              </option>
            ))}
          </select>
        </Field>
        <button disabled={!override || assign.isPending} onClick={() => void submit(false)}>
          Assign override
        </button>
      </fieldset>
    </Card>
  );
}

/* ---------------------------------------------------------- assign visit */
export function AssignVisitPanel({ enquiry }: { enquiry: Enquiry }) {
  const technicians = useAssignableUsers('TECHNICIAN');
  const assign = useAssignTask();
  const [technician, setTechnician] = useState('');
  const [dueDate, setDueDate] = useState(daysFromNow(2));
  const [instructions, setInstructions] = useState('');
  const [error, setError] = useState<ParsedApiError | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await assign.mutateAsync({
        enquiry_id: enquiry.id,
        assigned_to_id: Number(technician),
        due_date: dueDate || null,
        instructions,
      });
      setTechnician('');
      setInstructions('');
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Card title="Assign the site visit">
      <form onSubmit={submit}>
        <ErrorBanner error={error} />
        <div className="inline-fields">
          <Field label="Technician">
            <select value={technician} onChange={(event) => setTechnician(event.target.value)}>
              <option value="">Select…</option>
              {technicians.data?.map((user) => (
                <option key={user.id} value={String(user.id)}>
                  {user.full_name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Due date">
            <input
              type="date"
              value={dueDate}
              min={today()}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </Field>
        </div>
        <Field label="Instructions">
          <textarea
            value={instructions}
            placeholder="What to measure, who to ask for on site…"
            onChange={(event) => setInstructions(event.target.value)}
          />
        </Field>
        <p className="small faint">
          The notification row is written in the same transaction as the assignment (the outbox
          pattern) and delivered by a Celery worker — so a notification can never describe an
          assignment that rolled back.
        </p>
        <button className="primary" disabled={!technician || assign.isPending}>
          {assign.isPending ? 'Assigning…' : 'Assign visit'}
        </button>
      </form>
    </Card>
  );
}

/* ----------------------------------------------------------- quotation */
interface Line {
  item_code: string;
  qty: string;
  discount_pct: string;
}

export function QuotationDialog({
  enquiry,
  nextVersion,
  onClose,
}: {
  enquiry: Enquiry;
  nextVersion: number;
  onClose: () => void;
}) {
  const prices = usePriceMaster();
  const create = useCreateQuotation(enquiry.id);
  const [lines, setLines] = useState<Line[]>([{ item_code: '', qty: '1', discount_pct: '0' }]);
  const [validUntil, setValidUntil] = useState(daysFromNow(21));
  const [terms, setTerms] = useState('50% advance, balance against delivery. Freight extra.');
  const [error, setError] = useState<ParsedApiError | null>(null);

  function update(index: number, patch: Partial<Line>) {
    setLines((previous) =>
      previous.map((line, position) => (position === index ? { ...line, ...patch } : line)),
    );
  }

  const estimate = lines.reduce(
    (totals, line) => {
      const item = prices.data?.find((price) => price.item_code === line.item_code);
      if (!item) return totals;
      const qty = Number(line.qty || 0);
      const discount = Number(line.discount_pct || 0);
      const net = Number(item.unit_price) * (1 - discount / 100) * qty;
      return {
        subtotal: totals.subtotal + net,
        tax: totals.tax + (net * Number(item.gst_rate)) / 100,
      };
    },
    { subtotal: 0, tax: 0 },
  );

  async function submit() {
    setError(null);
    try {
      await create.mutateAsync({
        items: lines
          .filter((line) => line.item_code)
          .map((line) => ({
            item_code: line.item_code,
            qty: line.qty,
            discount_pct: line.discount_pct || '0',
          })),
        valid_until: validUntil || null,
        terms,
      });
      onClose();
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Modal
      title={`Create quotation V${nextVersion}`}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose}>Cancel</button>
          <button className="primary" onClick={() => void submit()} disabled={create.isPending}>
            {create.isPending ? 'Creating…' : `Create V${nextVersion}`}
          </button>
        </>
      }
    >
      <ErrorBanner error={error} />

      <div className="banner info small">
        Prices are filled from the Price Master on the server. This form does not send a unit
        price at all — it cannot, which is what "read-only for Sales" means here. Each line
        <em> snapshots</em> the price, so a later Admin edit never changes this document.
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th style={{ width: 90 }}>Qty</th>
              <th style={{ width: 90 }}>Disc %</th>
              <th className="num">Rate</th>
              <th className="num">GST</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {lines.map((line, index) => {
              const item = prices.data?.find((price) => price.item_code === line.item_code);
              return (
                <tr key={index}>
                  <td>
                    <select
                      value={line.item_code}
                      onChange={(event) => update(index, { item_code: event.target.value })}
                    >
                      <option value="">Select an item…</option>
                      {prices.data?.map((price) => (
                        <option key={price.item_code} value={price.item_code}>
                          {price.item_code} — {price.description}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <input
                      value={line.qty}
                      onChange={(event) => update(index, { qty: event.target.value })}
                    />
                  </td>
                  <td>
                    <input
                      value={line.discount_pct}
                      onChange={(event) => update(index, { discount_pct: event.target.value })}
                    />
                  </td>
                  <td className="num small">{item ? money(item.unit_price) : '—'}</td>
                  <td className="num small">{item ? `${Number(item.gst_rate)}%` : '—'}</td>
                  <td>
                    <button
                      className="ghost small"
                      type="button"
                      onClick={() =>
                        setLines((previous) => previous.filter((_, position) => position !== index))
                      }
                      disabled={lines.length === 1}
                    >
                      remove
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <button
        className="small"
        type="button"
        style={{ marginTop: 10 }}
        onClick={() =>
          setLines((previous) => [...previous, { item_code: '', qty: '1', discount_pct: '0' }])
        }
      >
        + Add line
      </button>

      <div className="inline-fields" style={{ marginTop: 16 }}>
        <Field label="Valid until">
          <input
            type="date"
            value={validUntil}
            onChange={(event) => setValidUntil(event.target.value)}
          />
        </Field>
      </div>
      <Field label="Terms">
        <textarea value={terms} onChange={(event) => setTerms(event.target.value)} />
      </Field>

      <div className="banner ok small">
        Estimated subtotal {money(estimate.subtotal)} + GST {money(estimate.tax)} ={' '}
        <strong>{money(estimate.subtotal + estimate.tax)}</strong>. The server recomputes this
        authoritatively — GST is summed per line, because a quotation can mix 5% and 18% items.
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------- win / lose */
export function CloseDialog({
  enquiry,
  mode,
  onClose,
}: {
  enquiry: Enquiry;
  mode: 'win' | 'lose';
  onClose: () => void;
}) {
  const { data: lookups } = useLookups();
  const action = useEnquiryAction(enquiry.id, mode);
  const latest = enquiry.quotations[0];
  const [poAmount, setPoAmount] = useState(latest?.grand_total ?? '');
  const [orderDate, setOrderDate] = useState(today());
  const [lostReason, setLostReason] = useState('');
  const [comment, setComment] = useState('');
  const [error, setError] = useState<ParsedApiError | null>(null);

  async function submit() {
    setError(null);
    try {
      await action.mutateAsync(
        mode === 'win'
          ? { po_amount: poAmount, order_date: orderDate }
          : { lost_reason_id: Number(lostReason), comment },
      );
      onClose();
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Modal
      title={mode === 'win' ? 'Mark as won' : 'Mark as lost'}
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose}>Cancel</button>
          <button
            className={mode === 'win' ? 'primary' : 'danger'}
            onClick={() => void submit()}
            disabled={action.isPending || (mode === 'lose' && !lostReason)}
          >
            {action.isPending ? 'Saving…' : mode === 'win' ? 'Mark won' : 'Mark lost'}
          </button>
        </>
      }
    >
      <ErrorBanner error={error} />

      {mode === 'win' ? (
        <>
          <div className="inline-fields">
            <Field label="PO amount *" help="Pre-filled from the latest quotation total.">
              <input value={poAmount} onChange={(event) => setPoAmount(event.target.value)} />
            </Field>
            <Field label="Order date *">
              <input
                type="date"
                value={orderDate}
                onChange={(event) => setOrderDate(event.target.value)}
              />
            </Field>
          </div>
          <div className="small faint">
            Both are required, and a database CHECK constraint enforces it — not just this form.
            A Won enquiry without a PO amount cannot exist in the table.
          </div>
        </>
      ) : (
        <>
          <Field label="Loss reason *" help="A table, not free text, so the Lost list stays reportable.">
            <select value={lostReason} onChange={(event) => setLostReason(event.target.value)}>
              <option value="">Select…</option>
              {lookups?.lost_reasons.map((reason) => (
                <option key={reason.id} value={String(reason.id)}>
                  {reason.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Note">
            <textarea value={comment} onChange={(event) => setComment(event.target.value)} />
          </Field>
        </>
      )}
    </Modal>
  );
}

/* -------------------------------------------------------------- follow-up */
export function FollowUpPanel({ enquiry }: { enquiry: Enquiry }) {
  const log = useLogFollowUp(enquiry.id);
  const [remark, setRemark] = useState('');
  const [nextDate, setNextDate] = useState(daysFromNow(7));
  const [error, setError] = useState<ParsedApiError | null>(null);
  const [saved, setSaved] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSaved(false);
    try {
      await log.mutateAsync({ remark, next_follow_up_date: nextDate });
      setRemark('');
      setSaved(true);
    } catch (caught) {
      setError(parseApiError(caught));
    }
  }

  return (
    <Card title="Log a follow-up">
      <form onSubmit={submit}>
        <ErrorBanner error={error} />
        {saved && <div className="banner ok small">Remark saved and the next date updated.</div>}
        <Field label="Remark">
          <textarea
            value={remark}
            placeholder="Called the customer, sending revised drawings…"
            onChange={(event) => setRemark(event.target.value)}
          />
        </Field>
        <Field
          label="Next follow-up date"
          help="Must be in the future. Saved in the same transaction as the remark."
        >
          <input
            type="date"
            value={nextDate}
            min={daysFromNow(1)}
            onChange={(event) => setNextDate(event.target.value)}
          />
        </Field>
        <button className="primary" disabled={!remark.trim() || log.isPending}>
          {log.isPending ? 'Saving…' : 'Save follow-up'}
        </button>
      </form>
    </Card>
  );
}
