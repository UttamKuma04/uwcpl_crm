# Architecture

Companion to the README. This covers the shape of the running system, the latency budgets it
was built to, and the scaling path — which is documented rather than pre-built, because
explaining what you would change at each growth stage is a better answer than claiming a
five-day assignment needs Kubernetes.

---

## Services

```
                     ┌──────────────────────┐
  browser  ──────────▶  web (Vite, :5173)   │   React 18 + TypeScript
                     └──────────┬───────────┘
                                │  JSON over /api/v1, JWT bearer
                                │  + HttpOnly refresh cookie
                     ┌──────────▼───────────┐
  Part 2 mobile ─────▶  api (Django, :8000) │   DRF, the only writer of business state
  (same endpoints)   └───┬──────────────┬───┘
                         │              │
              ┌──────────▼───┐   ┌──────▼────────┐
              │ db           │   │ redis         │  cache · throttles · idempotency
              │ PostgreSQL16 │   │ Redis 7       │  · Celery broker
              └──────────▲───┘   └──────▲────────┘
                         │              │
                    ┌────┴──────────────┴────┐
                    │ worker  ·  beat        │   Celery: escalation sweep,
                    │ queues: default,       │   notification delivery,
                    │ notifications, reports │   PDF rendering
                    └────────────────────────┘
```

**The split between the Django process and the Celery worker is the latency boundary.** Anything
a user waits for runs in Django; anything that merely has to *happen* — escalation checks,
notification delivery, PDF rendering — runs in the worker. A request that touches only Postgres
and Redis has a predictable cost; a request that waits on an email provider does not.

**The mobile app in Part 2 is a second client against the same `/api/v1` routes and the same
PostgreSQL instance**, not a parallel stack. That is the whole point of versioning the API from
day one and of building `client_uuid` and the idempotency middleware before they were needed.

### Celery queues

Three queues from the start — `default`, `notifications`, `reports` — so a 3-second PDF render
cannot delay a 1-second escalation check, and each can be scaled independently later. One worker
process serves all three in development.

---

## Latency budgets

Set first, then built to. An unmeasured "it feels fast" is not an answer; a stated budget with
the test that enforces it is.

| Endpoint | p95 budget | How it is met |
| --- | --- | --- |
| `GET /enquiries/` | 120 ms | Covering index, `select_related`, cursor pagination, 25 rows |
| `GET /enquiries/{id}/` | 150 ms | Six queries max: auth, enquiry, events, tasks, quotations, follow-ups |
| `GET /dashboard/summary/` | 80 ms cached, 200 ms cold | One conditional-aggregation query, Redis 60 s |
| `GET /lookups/` | 20 ms | Redis, one-hour TTL, invalidated by the admin |
| `POST /enquiries/` | 200 ms | One counter update, one insert, one event insert |
| `GET /followups/due/` | 150 ms | Partial index on the due date; ageing bucketed in SQL |

**The N+1 query is the biggest latency risk in a Django app, and it is invisible in development
with three seeded rows.** An enquiry list rendering customer name and owner fires 1 + 2N queries
without `select_related`. The fix is routine; the discipline is making it non-negotiable:

```python
# tests/test_query_budget.py
LIST_QUERIES = 2    # auth + the page. Cursor pagination means no COUNT.
DETAIL_QUERIES = 6  # auth, enquiry, events, tasks, quotations, follow-ups

def test_enquiry_list_query_count_is_constant(...):
    EnquiryFactory.create_batch(50)
    with django_assert_num_queries(LIST_QUERIES):
        client.get('/api/v1/enquiries/')
```

Those assertions are **exact**, not upper bounds. The build fails the moment a serializer field
reaches through a new relation — which is the only way a query budget stays true past week one.

### Caching, three layers

- **Redis** for `/lookups/` (1 hour) and `/dashboard/summary/` (60 s), both invalidated by
  signals rather than left to expire. Invalidation bumps a *version* folded into the cache key
  rather than deleting by pattern, because key-pattern deletion is a Redis-only feature and the
  test settings use locmem.
- **`CONN_MAX_AGE = 60`**, so Django reuses database connections instead of paying TCP setup per
  request.
- **TanStack Query** on the frontend: cached data renders instantly and revalidates behind it,
  so navigating back to a list is not a spinner. Search inputs are debounced at 300 ms —
  without it, typing "sharma" fires six requests.

Routes are lazy-loaded (`React.lazy`), so a technician never downloads the quotation module.

---

## What is already in place for scale

These cost nothing now and cannot be retrofitted cheaply:

- **A stateless app tier.** No local disk writes, no in-process cache, no sticky sessions. Media
  goes to object storage, cache and throttle counters to Redis. Running four containers instead
  of one requires no code change — that is the difference between scaling horizontally and
  rewriting.
- **A service layer separate from views.** Business logic lives in `services.py`, so the same
  `create_enquiry` is callable from a DRF view, a management command, a Celery task or a future
  mobile-specific endpoint. `seed_demo` proves this: it builds its sample enquiries through the
  real services, audit events included.
- **Append-only event tables.** `enquiry_event` and `task_event` only ever grow, so they can be
  partitioned by month later without touching application code.
- **Idempotency keys on writes.** Stored with the response; a repeat returns the stored response
  rather than acting twice.
- **The outbox pattern for notifications.** The row is written in the same transaction as the
  business change; a worker delivers it and marks it sent. Calling an email API inside the
  request means a notification sent for a change that then rolled back.

## What changes at each stage

| Stage | Bottleneck that appears first | The change |
| --- | --- | --- |
| 1 app container | CPU during report uploads | Gunicorn with `2 × cores + 1` workers |
| ~50 users | Nothing yet | Two containers behind a load balancer; no code change |
| ~500 users | Dashboard aggregation on a growing table | Read replica + a database router for report queries |
| ~2 000 users | Connection count, not CPU | pgbouncer in transaction pooling mode |
| Millions of rows | Index bloat on `enquiry_event` | Monthly range partitioning |
| Dashboard over years of data | Full-table aggregation | Nightly `enquiry_daily_stats` rollup via Celery beat |

---

## Observability

`/healthz` answers "is the process up"; `/readyz` answers "can it actually serve" by checking
PostgreSQL and Redis. A load balancer needs the difference so it can route around a sick
container rather than sending it traffic that will 500.

What a production deployment would add, and why it is not here: structured JSON logging with a
request id propagated into Celery tasks (so one request is traceable end to end), Sentry for
exceptions, and `django-prometheus` exposing latency histograms — which is what would make the
p95 budgets above *observable* rather than aspirational. In development the same question is
answered by `assertNumQueries` and by `pg_stat_statements`, which ranks the slowest queries by
total time rather than by guesswork.

---

## Deployment sketch

For a demo: Docker Compose on a single small EC2 instance — Postgres on RDS single-AZ, Redis on
the same host, nginx terminating TLS, S3 for media. Roughly $20 a month, and it turns the
submission into a live URL rather than a localhost recording.

The production path — Fargate or ECS for the stateless app tier, RDS Multi-AZ, ElastiCache,
CloudFront in front of the built frontend, S3 with presigned URLs for photos — is a
configuration change from here, not a rewrite, because of the stateless-tier decisions above.
