/**
 * Price Master — read-only for every role.
 *
 * There is no edit button here because there is no write endpoint to call.
 * "Editable by Admin only" is implemented as the absence of an API write path
 * plus the Django admin, which also records every change in price_history.
 */
import { apiOrigin, parseApiError } from '@/api/client';
import { usePriceMaster } from '@/api/hooks';
import { useAuth } from '@/auth/AuthContext';
import { Badge, Card, Empty, ErrorBanner, Spinner } from '@/components/ui';
import { date, money } from '@/lib/format';

export function PriceMasterPage() {
  const { data, isLoading, error } = usePriceMaster();
  const { hasMenu } = useAuth();

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Price Master</h1>
          <p>
            Quotation lines are filled from these prices server-side and then snapshotted, so
            editing a price here never changes a quotation that has already been raised.
          </p>
        </div>
        {hasMenu('admin') && (
          <a
            className="btn primary"
            href={`${apiOrigin}/admin/catalog/pricemaster/`}
            target="_blank"
            rel="noreferrer"
          >
            Edit in Django admin ↗
          </a>
        )}
      </div>

      <ErrorBanner error={error ? parseApiError(error) : null} />

      <Card title="Items" tight>
        {isLoading ? (
          <Spinner />
        ) : !data || data.length === 0 ? (
          <Empty>No price items. Run seed_demo.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Item code</th>
                  <th>Description</th>
                  <th>UOM</th>
                  <th className="num">Unit price</th>
                  <th className="num">GST %</th>
                  <th>Category</th>
                  <th>Effective from</th>
                </tr>
              </thead>
              <tbody>
                {data.map((item) => (
                  <tr key={item.id}>
                    <td className="mono">{item.item_code}</td>
                    <td>{item.description}</td>
                    <td className="small">{item.uom}</td>
                    <td className="num">{money(item.unit_price)}</td>
                    <td className="num">{Number(item.gst_rate)}</td>
                    <td>
                      <Badge tone="neutral">{item.category || '—'}</Badge>
                    </td>
                    <td className="small faint">{date(item.effective_from)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <p className="small faint" style={{ marginTop: 10 }}>
        Read-only for Sales, Team Leaders, the Design Manager and Accounts. A POST to{' '}
        <code>/api/v1/price-master/</code> returns 405 for every role, including Admin — the
        write path simply does not exist.
      </p>
    </>
  );
}
