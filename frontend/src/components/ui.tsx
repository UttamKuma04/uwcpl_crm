/**
 * Small shared pieces.
 *
 * `ErrorBanner` is the one that earns its keep: because every API failure has
 * the same {detail, code, fields} shape, one component renders every error in
 * the app and each form binds its field messages generically.
 */
import type { ReactNode } from 'react';
import type { ParsedApiError } from '@/api/client';
import type { EnquiryStatus, TaskStatus } from '@/api/types';

export function Card({
  title,
  actions,
  children,
  tight,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  tight?: boolean;
}) {
  return (
    <section className="card">
      {(title || actions) && (
        <header>
          {typeof title === 'string' ? <h2>{title}</h2> : title}
          {actions}
        </header>
      )}
      <div className={tight ? 'body tight' : 'body'}>{children}</div>
    </section>
  );
}

export function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
}) {
  return (
    <div className="stat">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}

export function ErrorBanner({ error }: { error: ParsedApiError | null | undefined }) {
  if (!error) return null;
  const fieldEntries = Object.entries(error.fields ?? {});
  return (
    <div className="banner error">
      <strong>{error.detail}</strong>
      {fieldEntries.length > 0 && (
        <ul>
          {fieldEntries.map(([field, messages]) => (
            <li key={field}>
              <code>{field}</code>: {messages.join(' ')}
            </li>
          ))}
        </ul>
      )}
      {error.code ? <div className="small faint">code: {error.code}</div> : null}
    </div>
  );
}

export function Field({
  label,
  error,
  help,
  children,
}: {
  label: string;
  error?: string;
  help?: string;
  children: ReactNode;
}) {
  return (
    <div className="field">
      <label>{label}</label>
      {children}
      {help ? <div className="help">{help}</div> : null}
      {error ? <div className="error">{error}</div> : null}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return <div className="spinner">{label}</div>;
}

export function Modal({
  title,
  onClose,
  children,
  footer,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div
      className="modal-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <header>
          <h2>{title}</h2>
          <button className="ghost" onClick={onClose} aria-label="Close">
            ✕
          </button>
        </header>
        <div className="body">{children}</div>
        {footer ? <footer>{footer}</footer> : null}
      </div>
    </div>
  );
}

/** Status colour, mapped once. */
const ENQUIRY_TONE: Record<EnquiryStatus, string> = {
  NEW: 'info',
  CLASSIFIED: 'info',
  ROUTED: 'brand',
  TL_ASSIGNED: 'brand',
  VISIT_ASSIGNED: 'brand',
  IN_PROGRESS: 'warn',
  SUBMITTED: 'warn',
  APPROVED: 'ok',
  REJECTED: 'danger',
  QUOTED: 'brand',
  WON: 'ok',
  LOST: 'danger',
};

const TASK_TONE: Record<TaskStatus, string> = {
  ASSIGNED: 'info',
  IN_PROGRESS: 'warn',
  SUBMITTED: 'warn',
  APPROVED: 'ok',
  REJECTED: 'danger',
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const tone =
    ENQUIRY_TONE[status as EnquiryStatus] ?? TASK_TONE[status as TaskStatus] ?? 'neutral';
  return <span className={`badge ${tone}`}>{label ?? status}</span>;
}

export function Badge({ tone = 'neutral', children }: { tone?: string; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
