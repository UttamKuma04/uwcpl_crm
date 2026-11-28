/**
 * Quotation list and detail.
 *
 * The detail screen says plainly that every value shown is a snapshot taken
 * when the quotation was raised — it is the design decision most worth making
 * visible, since it is invisible in the data otherwise.
 */
import { Link, useParams } from 'react-router-dom';
import { parseApiError } from '@/api/client';
import { useQuotation, useQuotations, useSendQuotation } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import { Badge, Card, Empty, ErrorBanner, Spinner } from '@/components/ui';
import { date, dateTime, money } from '@/lib/format';

function statusTone(status: string): string {
  if (status === 'SENT') return 'ok';
  if (status === 'SUPERSEDED') return 'neutral';
  return 'info';
}

export function QuotationListPage() {
  const { data, isLoading, error } = useQuotations({});

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Quotations</h1>
          <p>
            Every version is kept. A revision is a new row, never an edit, capped at V3, and the
            previous version is marked superseded.
          </p>
        </div>
      </div>

      <ErrorBanner error={error ? parseApiError(error) : null} />

      <Card title="All versions" tight>
        {isLoading ? (
          <Spinner />
        ) : !data || data.results.length === 0 ? (
          <Empty>No quotations yet. Raise one from an enquiry.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Enquiry</th>
                  <th>Customer</th>
                  <th>Version</th>
                  <th>Status</th>
                  <th className="num">Subtotal</th>
                  <th className="num">GST</th>
                  <th className="num">Total</th>
                  <th>Valid until</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.results.map((quotation) => (
                  <tr key={quotation.id}>
                    <td>
                      <Link className="mono" to={`/enquiries/${quotation.enquiry}`}>
                        {quotation.enquiry_code}
                      </Link>
                    </td>
                    <td>{quotation.customer_name}</td>
                    <td>
                      <strong>V{quotation.version}</strong>
                    </td>
                    <td>
                      <Badge tone={statusTone(quotation.status)}>{quotation.status_label}</Badge>
                    </td>
                    <td className="num">{money(quotation.subtotal)}</td>
                    <td className="num">{money(quotation.tax_total)}</td>
                    <td className="num">
                      <strong>{money(quotation.grand_total)}</strong>
                    </td>
                    <td className="small">{date(quotation.valid_until)}</td>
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
    </>
  );
}

export function QuotationDetailPage() {
  const { id } = useParams();
  const { can } = useAuth();
  const { data: quotation, isLoading, error } = useQuotation(id);
  const send = useSendQuotation(id ?? 0);

  if (isLoading) return <Spinner />;
  if (error) return <ErrorBanner error={parseApiError(error)} />;
  if (!quotation) return <Empty>Quotation not found.</Empty>;

  return (
    <>
      <div className="page-head">
        <div>
          <div className="row">
            <h1>
              Quotation V{quotation.version}{' '}
              <span className="mono muted">{quotation.enquiry_code}</span>
            </h1>
            <Badge tone={statusTone(quotation.status)}>{quotation.status_label}</Badge>
          </div>
          <p>
            {quotation.customer_name} · raised by {quotation.created_by?.full_name ?? '—'} on{' '}
            {date(quotation.created_at)}
          </p>
        </div>
        <div className="row">
          {can('quotation.create') && quotation.status === 'DRAFT' && (
            <button className="primary" disabled={send.isPending} onClick={() => void send.mutateAsync()}>
              {send.isPending ? 'Marking…' : 'Mark as sent'}
            </button>
          )}
          <Link className="btn" to={`/enquiries/${quotation.enquiry}`}>
            Open enquiry
          </Link>
        </div>
      </div>

      <ErrorBanner error={send.error ? parseApiError(send.error) : null} />

      <Card title="Line items" tight>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Item</th>
                <th>Description</th>
                <th>UOM</th>
                <th className="num">Qty</th>
                <th className="num">Rate</th>
                <th className="num">Disc %</th>
                <th className="num">GST %</th>
                <th className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {quotation.items.map((item, index) => (
                <tr key={item.id}>
                  <td className="faint">{index + 1}</td>
                  <td className="mono">{item.item_code}</td>
                  <td>{item.description}</td>
                  <td className="small">{item.uom}</td>
                  <td className="num">{Number(item.qty)}</td>
                  <td className="num">{money(item.unit_price)}</td>
                  <td className="num">{Number(item.discount_pct)}</td>
                  <td className="num">{Number(item.gst_rate)}</td>
                  <td className="num">
                    <strong>{money(item.line_total)}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div style={{ height: 16 }} />

      <div className="grid cols-2">
        <Card title="Totals">
          <dl className="dl">
            <dt>Subtotal</dt>
            <dd>{money(quotation.subtotal)}</dd>
            <dt>GST</dt>
            <dd>{money(quotation.tax_total)}</dd>
            <dt>Grand total</dt>
            <dd>
              <strong style={{ fontSize: 18 }}>{money(quotation.grand_total)}</strong>
            </dd>
            <dt>Valid until</dt>
            <dd>{date(quotation.valid_until)}</dd>
            <dt>Sent</dt>
            <dd>{quotation.sent_at ? dateTime(quotation.sent_at) : 'not yet'}</dd>
          </dl>
          <p className="small faint" style={{ marginBottom: 0 }}>
            GST is summed per line from each line's own rate, because a quotation can mix 5% and
            18% items. Totals are stored on the quotation row so list screens never re-aggregate.
          </p>
        </Card>

        <Card title="Why these prices will not change">
          <p className="muted" style={{ marginTop: 0 }}>
            Each line <strong>snapshots</strong> the item code, description, UOM, unit price and
            GST rate at the moment the quotation was raised. The Price Master foreign key is kept
            for traceability, but nothing on this page is read through it.
          </p>
          <p className="muted">
            If the lines held only a foreign key, an Admin editing a price next month would
            retroactively rewrite every quotation ever sent — and a customer would open their PDF
            to find a different total from the one they were quoted.
          </p>
          {quotation.terms && (
            <>
              <h3>Terms</h3>
              <p className="muted" style={{ whiteSpace: 'pre-wrap', marginBottom: 0 }}>
                {quotation.terms}
              </p>
            </>
          )}
        </Card>
      </div>
    </>
  );
}
