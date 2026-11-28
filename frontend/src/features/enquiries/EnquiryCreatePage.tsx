/**
 * Create enquiry.
 *
 * The Enquiry ID is not on this form: the server generates it from a counter
 * row inside the same transaction as the insert, so two users submitting at
 * the same moment cannot collide. The dropdowns come from one /lookups/ call,
 * not four requests on mount.
 *
 * zod validates here for instant feedback only — zero trust is placed in it.
 * The DRF serializer is the real gate and the CHECK constraints sit behind it.
 */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { z } from 'zod';
import { fieldError, parseApiError, type ParsedApiError } from '@/api/client';
import { useCreateEnquiry, useLookups } from '@/api/hooks';
import { Card, ErrorBanner, Field, Spinner } from '@/components/ui';

const schema = z.object({
  name: z.string().trim().min(2, 'Customer name is required.'),
  contact_person: z.string().trim().optional(),
  phone: z.string().trim().min(6, 'A contact number helps Sales follow up.').optional(),
  email: z.string().trim().email('Enter a valid email.').or(z.literal('')).optional(),
  city: z.string().trim().min(2, 'Location is required.'),
  state: z.string().trim().optional(),
  source_id: z.string().min(1, 'Pick a source channel.'),
  requirement: z.string().trim().min(10, 'Describe the requirement (at least 10 characters).'),
});

type FormState = z.input<typeof schema> & { is_critical: boolean };

const EMPTY: FormState = {
  name: '',
  contact_person: '',
  phone: '',
  email: '',
  city: '',
  state: '',
  source_id: '',
  requirement: '',
  is_critical: false,
};

export function EnquiryCreatePage() {
  const navigate = useNavigate();
  const { data: lookups, isLoading } = useLookups();
  const create = useCreateEnquiry();

  const [form, setForm] = useState<FormState>(EMPTY);
  const [localErrors, setLocalErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<ParsedApiError | null>(null);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((previous) => ({ ...previous, [key]: value }));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setApiError(null);

    const parsed = schema.safeParse(form);
    if (!parsed.success) {
      const errors: Record<string, string> = {};
      parsed.error.issues.forEach((issue) => {
        errors[String(issue.path[0])] = issue.message;
      });
      setLocalErrors(errors);
      return;
    }
    setLocalErrors({});

    try {
      const created = await create.mutateAsync({
        customer: {
          name: form.name,
          contact_person: form.contact_person,
          phone: form.phone,
          email: form.email,
          city: form.city,
          state: form.state,
        },
        source_id: Number(form.source_id),
        requirement: form.requirement,
        is_critical: form.is_critical,
      });
      navigate(`/enquiries/${created.id}`);
    } catch (error) {
      setApiError(parseApiError(error));
    }
  }

  if (isLoading) return <Spinner label="Loading dropdowns…" />;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>New enquiry</h1>
          <p>
            The Enquiry ID is generated server-side as ENQ-{new Date().getFullYear()}-0001 and
            cannot collide, however many people submit at once.
          </p>
        </div>
      </div>

      <form onSubmit={submit} style={{ maxWidth: 760 }}>
        <ErrorBanner error={apiError} />

        <Card title="Customer">
          <div className="inline-fields">
            <Field label="Customer name *" error={localErrors.name ?? fieldError(apiError, 'name')}>
              <input value={form.name} onChange={(event) => set('name', event.target.value)} />
            </Field>
            <Field label="Contact person" error={localErrors.contact_person}>
              <input
                value={form.contact_person}
                onChange={(event) => set('contact_person', event.target.value)}
              />
            </Field>
            <Field label="Phone" error={localErrors.phone}>
              <input value={form.phone} onChange={(event) => set('phone', event.target.value)} />
            </Field>
            <Field label="Email" error={localErrors.email}>
              <input value={form.email} onChange={(event) => set('email', event.target.value)} />
            </Field>
            <Field label="City *" error={localErrors.city}>
              <input value={form.city} onChange={(event) => set('city', event.target.value)} />
            </Field>
            <Field label="State" error={localErrors.state}>
              <input value={form.state} onChange={(event) => set('state', event.target.value)} />
            </Field>
          </div>
          <div className="small faint">
            An existing customer with the same name and phone is reused rather than duplicated.
          </div>
        </Card>

        <div style={{ height: 16 }} />

        <Card title="Enquiry">
          <Field
            label="Source channel *"
            error={localErrors.source_id ?? fieldError(apiError, 'source_id')}
          >
            <select
              value={form.source_id}
              onChange={(event) => set('source_id', event.target.value)}
            >
              <option value="">Select…</option>
              {lookups?.source_channels.map((channel) => (
                <option key={channel.id} value={String(channel.id)}>
                  {channel.label}
                </option>
              ))}
            </select>
          </Field>

          <Field
            label="Requirement *"
            error={localErrors.requirement ?? fieldError(apiError, 'requirement')}
            help="What the customer asked for. Classification happens on the next screen."
          >
            <textarea
              value={form.requirement}
              onChange={(event) => set('requirement', event.target.value)}
            />
          </Field>

          <div className="field">
            <label style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <input
                type="checkbox"
                checked={form.is_critical}
                onChange={(event) => set('is_critical', event.target.checked)}
              />
              Mark as critical
            </label>
            <div className="help">
              Critical enquiries are swept by a Celery beat task and escalated to the Design
              Manager if nothing happens within the configured window.
            </div>
          </div>
        </Card>

        <div className="row end" style={{ marginTop: 16 }}>
          <button type="button" onClick={() => navigate('/enquiries')}>
            Cancel
          </button>
          <button className="primary" type="submit" disabled={create.isPending}>
            {create.isPending ? 'Creating…' : 'Create enquiry'}
          </button>
        </div>
      </form>
    </>
  );
}
