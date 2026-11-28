# UWCPL CRM — Part 1 (Web Application)

Sales and Operations CRM for **Universal Water Chemicals Pvt. Ltd.** — a Django + DRF backend,
a PostgreSQL schema, and a React + TypeScript web client.

Part 2 (the field team's mobile app) is out of scope here but shares **this** backend and
**this** database. The endpoints it needs already exist and are exercised by this submission,
not merely declared — see [Part 2 readiness](#8-known-gaps-and-what-is-next).

## Live demo

**https://13.127.238.80.nip.io** — sign in with any account from
[Demo credentials](#2-demo-credentials); they all share the password `uwcpl@2026`.

| | |
| --- | --- |
| API documentation | https://13.127.238.80.nip.io/api/docs/ |
| Django admin (Price Master, routing rules) | https://13.127.238.80.nip.io/admin/ |

Running on a single EC2 instance in `ap-south-1` from `docker-compose.prod.yml`:
nginx serves the built SPA and proxies the API to gunicorn. A real Let's Encrypt
certificate, issued for the `nip.io` hostname — which resolves to the instance's
address, so HTTPS needs no domain purchase. Port 22 is closed; administration is
through SSM. See [`deploy/aws/`](deploy/aws/) for the bootstrap.

> It is a demo host with seeded data and published credentials. Treat anything
> you enter there as public.

---

## 1. What this is and how to run it

Requires Docker Desktop (or Docker Engine + Compose v2). Nothing else — no local Python, no
local Node, no manual database setup.

```bash
git clone <repo-url> uwcpl-crm && cd uwcpl-crm
cp .env.example .env
docker compose up -d --build
```

That is the whole setup. The `api` container waits for PostgreSQL, applies migrations and runs
`seed_demo` before it starts serving — both are idempotent, so restarting changes nothing.

| URL | What it is |
| --- | --- |
| http://localhost:5173 | The web app |
| http://localhost:8000/api/docs/ | Swagger UI (live, generated from the code) |
| http://localhost:8000/api/schema/ | OpenAPI 3 schema — also committed at [`docs/openapi.yml`](docs/openapi.yml) |
| http://localhost:8000/admin/ | Django admin — Price Master and routing rules (Admin role only) |
| http://localhost:8000/readyz | Readiness probe: checks the database and Redis |

The two steps the container runs for you, if you prefer them explicit:

```bash
docker compose exec api python manage.py migrate
docker compose exec api python manage.py seed_demo
```

Other useful commands:

```bash
docker compose exec api pytest -q                 # 165 tests
docker compose exec api ruff check . && docker compose exec api ruff format --check .
docker compose logs -f api worker beat            # includes console notifications
docker compose down -v                            # stop and wipe the database
```

### Services

Six containers in one `docker-compose.yml`: `db` (PostgreSQL 16), `redis` (7), `api` (Django),
`worker` (Celery), `beat` (Celery beat) and `web` (Vite dev server).

---

## 2. Demo credentials

Every account shares one password: **`uwcpl@2026`**. The login screen lists them with a
one-click fill, so switching roles during a demo takes two clicks.

| Email | Role | Name | What they can do |
| --- | --- | --- | --- |
| `sales@uwcpl.test` | Sales | Priya Sharma | Create and classify enquiries, quote, win/lose, follow up |
| `tl.rajesh@uwcpl.test` | Team Leader | Rajesh Kumar | Site visits for **STP / ETP**; assign technicians, review reports |
| `tl.suresh@uwcpl.test` | Team Leader | Suresh Patil | Site visits for **DM / RO / Softener / WTP** |
| `dm@uwcpl.test` | Design Manager | Anita Desai | Assign team leaders to Plants enquiries |
| `accounts@uwcpl.test` | Accounts | Vikram Mehta | Company-wide read access and the dashboard |
| `admin@uwcpl.test` | Admin | Asha Nair | Everything, plus the Django admin (Price Master, routing rules) |
| `tech@uwcpl.test` | Technician | Mohan Yadav | Own site visits: start, file and resubmit reports |

Seven accounts for six roles: a **second team leader** exists because the routing requirement is
that STP/ETP and DM/RO/Softener/WTP land on *different* people. One of them is the point of the
demo.

**Each role sees only its own menus** — and the endpoint behind every hidden button returns
**403**, not a blank page. Sign in as the Team Leader and try to classify an enquiry; the API
refuses it. That is asserted by a test, not just by hand (`tests/test_rbac.py`, 6 roles ×
16 endpoints).

### What the seed data gives you

Five enquiries, each parked at a different point in the workflow, so every screen has something
to show before you click anything:

| Enquiry | State | Why it is there |
| --- | --- | --- |
| ENQ-2026-0001 | **New**, critical, 95 days old | Classification screen; the 90+ ageing bucket |
| ENQ-2026-0002 | **Report submitted**, 45 days old | Site-report review with two real photos; the 31–90 bucket |
| ENQ-2026-0003 | **Quoted** (V1), 10 days old | Quotation screens; the 0–30 bucket |
| ENQ-2026-0004 | **Won**, ₹11,15,325 | The Win list and the dashboard |
| ENQ-2026-0005 | **Lost** (price) | The Lost list and the conversion rate |

Plus 7 users, 9 source channels, 6 plant types, 5 loss reasons, 9 routing rules and 8 Price
Master items (deliberately mixing 5% and 18% GST, because a quotation has to handle both).

### Screens

| | |
| --- | --- |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Enquiry list](docs/screenshots/enquiry-list.png) |
| **Dashboard** — counts, conversion rate and its definition | **Enquiries** — filters, search, role-scoped |
| ![Enquiry detail](docs/screenshots/enquiry-detail.png) | ![Site report review](docs/screenshots/report-review.png) |
| **Enquiry detail** — V1–V3, site visits, audit trail | **Report review** — values, photos, approve/reject |

![Follow-ups](docs/screenshots/followups.png)

*Follow-ups due, with all three ageing buckets populated from the seed data.*

---

## 3. The end-to-end flow

The assignment's six steps, and the screen each one happens on. Running it with the seeded data
takes about three minutes.

| # | Step | Who | Screen | What happens underneath |
| --- | --- | --- | --- | --- |
| 1 | **Enquiry comes in** | Sales | Enquiries → New enquiry | Customer, requirement and one of nine source channels. The ID `ENQ-2026-0006` is generated server-side from a counter row — see [Design decisions](#51-enquiry-id-two-users-at-once-never-collide) |
| 2 | **Classify** | Sales | Enquiry detail → Classify | Direct Quotation, or Site Visit with a segment. Plants also needs a plant type |
| 3 | **Auto-route** | — | (same action) | A Plants site visit routes to the **Design Manager**; Chemicals and Spares route to Sales. Rules are read from `routing_rule`, never hard-coded |
| 4 | **Assign team leader** | Design Manager | Enquiry detail → Assign a team leader | The panel shows what the routing table says — **STP → Rajesh, RO → Suresh** — with an override for one-off cases |
| 5 | **Assign the site visit** | Team Leader | Enquiry detail → Assign the site visit | Picks a technician and a due date. A notification row is written in the same transaction |
| 6 | **Visit and report** | Technician | Site visits | Start the task, file measurements. Five task statuses, each with an actor and a timestamp |
| 7 | **Review** | Team Leader | Site visits → Review | Values and photos; approve, or reject with a comment. A rejected report is corrected and resubmitted as **attempt 2** — attempt 1 is kept |
| 8 | **Quote** | Sales | Enquiry detail → Create quotation V1 | Prices auto-filled from the Price Master. Revise to V2 and V3; each version is a new row |
| 9 | **Close** | Sales | Enquiry detail → Mark won / lost | Won takes a PO amount and an order date; Lost takes a reason |
| 10 | **Chase and measure** | Sales | Follow-ups, Dashboard | Today's pending items in three ageing buckets; counts and conversion rate with a date filter |

Every status change in that chain appears in the **Audit trail** panel at the bottom of the
enquiry detail screen, with who did it and when.

### The one-minute version

Sign in as `sales@uwcpl.test`, open **ENQ-2026-0003** (already quoted) and mark it won. The
dashboard count moves. Then sign in as `tl.rajesh@uwcpl.test`, open **Site visits**, and review
the submitted report on ENQ-2026-0002.

---

## 4. Technology choices, and why

| Layer | Choice | Why this one, for this brief |
| --- | --- | --- |
| Backend | **Django 5 + DRF** | Serializers make server-side validation a first-class layer rather than scattered `if` statements; DRF permission classes map cleanly onto the five-role requirement; and `select_for_update` is what makes the Enquiry ID and the state machine safe |
| Database | **PostgreSQL 16** | Real `CHECK` constraints, partial indexes, and `pg_trgm` for customer search. MySQL would work, but the constraint story is what makes "a Won enquiry without a PO cannot exist" true rather than aspirational |
| Admin | **Django admin** | Price Master is "editable by Admin only". The admin delivers that — with an audit log — in minutes instead of a day of CRUD screens. That day went into features that carry marks |
| Cache + broker | **Redis 7** | One service covers the dashboard cache, the `/lookups/` cache, DRF throttle counters, idempotency records and the Celery broker |
| Async | **Celery 5 + beat** | The 30-minute escalation sweep, notification delivery and PDF rendering all have to run off the request path |
| Frontend | **React 18 + TypeScript + Vite** | The API contract is mirrored in `src/api/types.ts`, so renaming a status or a role breaks the build rather than the demo |
| Data fetching | **TanStack Query** | Caching, stale-while-revalidate and invalidation-on-mutation — which is most of the perceived latency work, and the reason a status change updates the list and the dashboard without a refresh |
| Auth | **SimpleJWT** | One token scheme serves the web app now and the mobile app in Part 2, with no second login path to maintain |
| Packaging | **Docker Compose** | `docker compose up` has to be the only setup step |

**What this trades away, said out loud.** Django is heavier than FastAPI at idle, and its ORM
hides SQL well enough that a careless list endpoint becomes an N+1 query. The answer is a query
budget enforced by tests (`tests/test_query_budget.py` asserts *exact* query counts, so adding a
serializer field that reaches through a new relation fails the build). Django is chosen because
the batteries this brief specifically asks for — admin, auth, migrations, validation — are
already in the box, and five days is the real constraint.

**Deliberately not used:** no microservices, no GraphQL, no Kubernetes, no event bus. A single
well-structured monolith with a service layer is the correct architecture at this size. The
scaling path is documented in [`docs/architecture.md`](docs/architecture.md) rather than
pre-built.

---

## 5. Design decisions

The four worth defending in a walkthrough.

### 5.1 Enquiry ID: two users at once never collide

The brief singles this out, so it should be *provable*, not asserted.

The wrong answer, which is the common one: read the highest existing number, add one, write it
back. That fails because the read and the write are two separate statements. Two concurrent
requests both read 41, both build `ENQ-2026-0042`, and one dies on the unique constraint — or,
with no unique constraint, both rows persist.

| Approach | Collision-safe | Gapless | Verdict |
| --- | --- | --- | --- |
| `MAX()+1` / `count()+1` | No | No | Fails the requirement outright |
| One Postgres sequence per year | Yes | **No** — a rolled-back transaction burns its number | Fastest, but gaps |
| **Counter row updated atomically** | Yes | Yes | Chosen |

The counter row wins because business document numbers are audited, and a missing
ENQ-2026-0042 invites the question "what happened to enquiry 42?". Enquiry creation is a handful
per minute at most, so serialising on one row per year costs nothing real.

The whole mechanism is one statement — [`enquiries/services.py`](backend/enquiries/services.py):

```sql
INSERT INTO enquiry_counter (year, last_value) VALUES (%s, 1)
ON CONFLICT (year) DO UPDATE SET last_value = enquiry_counter.last_value + 1
RETURNING last_value
```

Postgres holds the row lock taken by that `UPDATE` until the transaction commits, so a
concurrent caller **blocks** rather than reading a stale value. The `ON CONFLICT` form also
means the first enquiry of a new year creates its own counter row — no January deployment step.

Two backstops: `enquiry.code` carries a `UNIQUE` constraint, and the code generation, the insert
and the first audit event are one `@transaction.atomic`, so a failure anywhere rolls the counter
back with it.

**The proof** — [`tests/test_enquiry_code.py`](backend/tests/test_enquiry_code.py) fires 50
creates across 16 threads and asserts 50 unique, **gapless** codes. It uses `TransactionTestCase`
rather than `TestCase` on purpose: `TestCase` wraps each test in a transaction that never
commits, which would hide the exact behaviour under test.

### 5.2 Quotations snapshot prices; they do not reference them

`quotation_item` copies `item_code`, `description`, `uom`, `unit_price` and `gst_rate` at the
moment the quotation is raised. The `price_master` foreign key is still stored — for
traceability — but **nothing displayed or computed is read through it**.

If a line held only the foreign key, an Admin editing a price next month would retroactively
rewrite every quotation ever sent, and a customer would open their PDF to find a different total
from the one they were quoted.

A revision is a **new row**, never an edit: `UNIQUE (enquiry_id, version)`, capped at V3, with
the previous version marked `SUPERSEDED`. `select_for_update` on the enquiry means two Sales
users clicking "Revise" at the same moment cannot both mint V2.

Money is `Decimal` throughout (`max_digits=14, decimal_places=2`), converted via
`Decimal(str(x))`. GST is summed **per line** from each line's own snapshotted rate, because a
quotation legitimately mixes 5% and 18% items — one blended rate on the subtotal would be wrong.

Proved by [`tests/test_quotations.py`](backend/tests/test_quotations.py): raise V1, change the
Price Master by 20%, raise V2, and assert V1's line price and totals are byte-for-byte
unchanged.

### 5.3 Routing is data, with exactly one reader

The brief's wording is a design instruction: rules must be easy to change, stored in the
database, *not hard-coded in many places*. Two things are being tested — rules as data, and one
place in the code that reads them.

`routing/services.py::resolve_target()` is the only function that touches `routing_rule`. A rule
is a match pattern plus a target, where `NULL plant_type` means "matches anything":

| segment | plant_type | assign_to_role | assign_to_user | priority |
| --- | --- | --- | --- | --- |
| PLANTS | STP, ETP | TEAM_LEADER | Rajesh | 100 |
| PLANTS | DM, RO, SOFTENER, WTP | TEAM_LEADER | Suresh | 100 |
| PLANTS | *(any)* | DESIGN_MANAGER | — | 50 |
| CHEMICALS | *(any)* | SALES | — | 50 |
| SPARES_SERVICES | *(any)* | SALES | — | 50 |

It is called twice in the lifecycle, with different knowledge each time. At **classification**
it is called without a plant type, so a Plants enquiry hits the Design Manager fallback — which
is the brief's flow. At **assign-team-leader** it is called *with* the plant type, so the
specific rows beat the fallback and STP and RO land on different people.

Four points worth defending:

1. **Ordering is explicit, not incidental.** `-specificity, -priority, id` makes the winner
   deterministic even when two rules tie. Relying on insertion order is a latent bug.
2. **`valid_from` / `valid_to` let a rule change be scheduled** without touching code.
3. **A missing rule raises** `NoRoutingRule` (surfaced as 422). An enquiry quietly routed
   nowhere is worse than an error that names the gap.
4. **The result is cached in Redis**, invalidated by a `post_save` signal on `RoutingRule`.

**The live demo:** open the Django admin, reassign STP from Rajesh to Suresh, and classify the
next STP enquiry. It lands on Suresh. One `UPDATE`, no redeploy, no cache flush. That is
asserted by a test too (`test_editing_one_rule_row_changes_routing_with_no_redeploy`).

### 5.4 One state machine, so the audit trail cannot be forgotten

The brief asks for "a timestamp and user for every status change". The reliable way to get that
is to make a status change *impossible* without one.

[`enquiries/state.py`](backend/enquiries/state.py) holds the transition table as a dict — twelve
states, one rejection loop — and a single `transition()` function that is the only code in the
system allowed to write `enquiry.status`. It:

1. runs in `@transaction.atomic` and takes `select_for_update()` on the enquiry;
2. refuses the move if the target is not in `ALLOWED[current]` → `InvalidTransition` (409);
3. writes the `enquiry_event` row **before** mutating the status, so a crash can leave an event
   without a status change, never a status change without an event;
4. saves with `update_fields`, including any status-coupled columns (`po_amount`, `lost_reason`)
   in the *same* UPDATE — so the CHECK constraints can never see a half-applied row.

`site_task` runs the same pattern over the five task statuses, writing `task_event`.

That dictionary **is** the business process — the brief's "work moves from department to
department through triggers", readable in twenty lines.
[`tests/test_state_machine.py`](backend/tests/test_state_machine.py) asserts exhaustively that
every move *not* in the table raises.

### 5.5 Authorisation in two layers

Worth separating, because only one of them is security.

**Layer 1 — can this role call this endpoint?** `core/permissions.py` holds a dict of
`action → {roles}`, read by one `HasAction` permission class. `GET /me/` serves the resolved
action and menu list to the frontend, so the React guard and the sidebar render from the same
source of truth the backend enforces with. There is no role→menu map in TypeScript to drift.

**Layer 2 — may this user see this row?** A role check stops a Technician from calling the
approve endpoint; it does **not** stop Technician A from reading Technician B's task by guessing
an id. That is an IDOR, and the fix is queryset scoping, not a permission class.
`core/mixins.py::scope_enquiries()` filters by role *before any object is fetched*, so an
out-of-scope id returns **404 rather than 403** — the row is invisible rather than forbidden,
which also avoids leaking which ids exist. The default branch is `qs.none()`: a role added later
gets nothing until it is granted explicitly.

| Action | Sales | Team Leader | Design Mgr | Accounts | Admin | Technician |
| --- | --- | --- | --- | --- | --- | --- |
| Create / classify enquiry | ✅ | — | — | — | ✅ | — |
| Assign team leader | — | — | ✅ | — | ✅ | — |
| Assign technician | — | ✅ | — | — | ✅ | — |
| Approve / reject site report | — | ✅ | — | — | ✅ | — |
| File / resubmit site report | — | — | — | — | ✅ | ✅ |
| Create quotation V1–V3 | ✅ | — | — | — | ✅ | — |
| Read Price Master | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Write Price Master | — | — | — | — | ✅ (admin only) | — |
| Mark Won / Lost | ✅ | — | — | — | ✅ | — |
| Log follow-up | ✅ | — | — | — | ✅ | — |
| View dashboard | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| **View enquiries** | own only | assigned only | Plants segment | all | all | own tasks only |

### 5.6 Other decisions, briefly

- **Follow-ups.** `log_followup()` writes the remark **and** updates `enquiry.next_follow_up_date`
  in one transaction. The brief states them as one requirement, so they are one transaction: a
  remark saved without its next date leaves an enquiry that silently falls off the list, which
  is the exact failure the feature exists to prevent. A past date is refused.
- **Ageing** is days since `enquiry.created_at`, bucketed **in SQL** (`0-30 / 31-90 / 90+`), so
  the whole screen is one query and the numbers stay right under pagination. Supported by a
  partial index covering only rows that are not Won or Lost.
- **Dashboard** is one conditional-aggregation query, not five `count()` calls, cached 60 s in
  Redis and invalidated by a `post_save` on `Enquiry`.
- **Conversion rate is `won / (won + lost)`** — over *decided* enquiries, not over total.
  Counting still-open enquiries as losses understates the rate and makes the number move every
  time someone creates an enquiry. The definition is printed on the dashboard itself.
- **State changes are POSTs to named sub-resources** (`POST /enquiries/{id}/classify/`), never
  `PATCH {status: ...}`. A generic status PATCH would let any client drive an enquiry into any
  state, and there would be nowhere natural to require a PO amount.
- **Cursor pagination, 25 per page.** `OFFSET 10000` makes Postgres walk 10,000 rows it then
  discards. The trade-off is that a cursor response has no total count — totals come from the
  dashboard, which computes them in one aggregate.
- **One error shape everywhere**: `{"detail", "code", "fields"}` from a custom DRF exception
  handler, so React forms bind field errors generically instead of per-form.
- **Idempotency.** Every write accepts an `Idempotency-Key` header; the response is stored and
  replayed on a repeat. Not strictly needed by the web app — it exists because Part 2's offline
  sync will retry over flaky networks, and that fix has to be server-side.

### Security

- **JWT**: 15-minute access token held in **JavaScript memory, never `localStorage`** (anything
  in `localStorage` is readable by an injected script); 7-day refresh token in an
  `HttpOnly; SameSite; Secure` cookie scoped to `/api/v1/auth/`, with rotation and
  blacklist-after-rotation, so a stolen refresh token is usable at most once.
  *(Dev relaxes `Secure` to `False` — browsers drop Secure cookies over plain http, which would
  make login look broken on localhost. Prod sets it back; see `config/settings/prod.py`.)*
- **Argon2 first** in `PASSWORD_HASHERS`, PBKDF2 second so legacy hashes still verify and
  upgrade transparently on next login.
- **Validation in three layers**: zod on the React form (UX only, zero trust), DRF serializers
  (the real gate), Postgres `CHECK` constraints (last line of defence). A negative height is
  *impossible*, not merely rejected.
- **Throttling**: 5 login attempts/min/IP, plus `django-axes` locking an account for 30 minutes
  after 5 failures. (You will hit the login limit if you script more than five logins a minute —
  that is the feature working.)
- **Uploads**: content type sniffed with `python-magic` rather than trusting the extension or
  the client MIME type, 10 MB cap, UUID filenames, private bucket, presigned URLs only.
- **Audit tables are append-only**: no update or delete path exists in the API for
  `enquiry_event`, `task_event` or `price_history`.
- `manage.py check --deploy` is clean against production settings, and CI runs it alongside
  `pip-audit`, `bandit` and `detect-secrets`.

---

## 6. ER diagram

![ER diagram](docs/er-diagram.png)

Higher resolution: [`docs/er-diagram.svg`](docs/er-diagram.svg).

**Generated from the models, not drawn**, so it cannot drift:

```bash
docker compose exec api sh -c "python manage.py graph_models \
  accounts catalog enquiries routing fieldwork quotations followups notifications \
  --verbose-names --no-inheritance --group-models \
  --exclude-models='TimeStampedModel,ActorStampedModel,LookupModel,AbstractBaseUser,PermissionsMixin,Group,Permission' \
  > /app/docs/er-diagram.dot && dot -Tpng -Gdpi=110 /app/docs/er-diagram.dot -o /app/docs/er-diagram.png"
```

### The 19 tables

| Group | Tables |
| --- | --- |
| Accounts | `app_user` |
| Catalog | `source_channel`, `plant_type`, `lost_reason`, `price_master`, `price_history` |
| Enquiries | `customer`, `enquiry`, `enquiry_counter`, `enquiry_event` |
| Routing | `routing_rule` |
| Field work | `site_task`, `task_event`, `site_report`, `site_photo` |
| Quotations | `quotation`, `quotation_item` |
| Follow-ups | `follow_up` |
| Notifications | `notification` |

Every table carries `created_at` and `updated_at`; every table recording an action carries
`created_by`.

*(The implementation plan called this "17 tables" while listing 19 — the count was wrong in the
plan, not the schema. Django additionally creates `app_user_groups` and
`app_user_user_permissions` for `PermissionsMixin`, which are framework plumbing rather than
business tables.)*

**Constraints that live in migrations, not in hope:**

```sql
CHECK (height > 0 AND height <= 100000)                                   -- site_report
CHECK (width  > 0 AND width  <= 100000)                                   -- site_report
CHECK (qty > 0), CHECK (unit_price >= 0)                                  -- quotation_item
CHECK (gst_rate BETWEEN 0 AND 100)                                        -- price_master
CHECK (status <> 'WON'  OR (po_amount IS NOT NULL AND order_date IS NOT NULL))
CHECK (status <> 'LOST' OR lost_reason_id IS NOT NULL)
```

The last two are the ones to point at: the **database itself** refuses a Won enquiry with no PO
amount, so no code path — not a view, a shell session, or a future management command — can
create one. `tests/test_won_lost.py` proves it by bypassing the service layer entirely.

**Indexes**, each tied to a named query:

```sql
enquiry (status, created_at DESC)              -- the list screen
enquiry (owner_id, status)                     -- Sales' own pipeline
site_task (assigned_to_id, status)             -- a technician's task list
enquiry_event (enquiry_id, created_at DESC)    -- the audit panel
enquiry (next_follow_up_date) WHERE status NOT IN ('WON','LOST')   -- partial
customer USING gin (name gin_trgm_ops)         -- substring search
```

The trigram index is the one worth explaining: `WHERE name ILIKE '%sharma%'` cannot use a B-tree
index at all, because the leading wildcard destroys the ordering a B-tree relies on. A GIN
trigram index makes that same query indexed.

---

## 7. Assumptions

Recorded rather than guessed at silently.

1. **Technician is a sixth role.** The brief lists five web roles, but says the mobile app logs
   in "using the same users", so `TECHNICIAN` was added. One user table serves both apps.
2. **A second team leader exists.** The routing requirement is that STP/ETP and
   DM/RO/Softener/WTP go to *different* team leaders, so the seed creates two.
3. **Ageing is measured from `enquiry.created_at`**, not from the last contact date. Stated on
   the follow-up screen.
4. **Conversion rate is `won / (won + lost)`** — over decided enquiries. The definition is shown
   on the dashboard.
5. **A Plants enquiry routes to the Design Manager first**, who then picks the team leader by
   plant type. The same `resolve_target()` serves both steps; the difference is whether the
   plant type is passed.
6. **`user` is a reserved word in PostgreSQL**, so the table is `app_user`. Every other table
   uses the name from the brief.
7. **The create-enquiry form captures the customer inline.** An existing customer with the same
   name and phone is reused rather than duplicated.
8. **Reference data lives in migrations; demo data lives in `seed_demo`.** The nine channels and
   six plant types are part of the schema's meaning — a dropdown that is empty until someone
   remembers to run a command is a broken form. Users, prices and sample enquiries are not.
9. **Idempotency records live in Redis**, not in an 18th table: they are short-lived (24 h) and
   write-heavy, and nothing reports on them.
10. **`GET /api/v1/users/?role=TECHNICIAN` was added** to the endpoint list. The assign-a-visit
    screen needs a dropdown, and a team leader with no task history has no other way to fill
    one. It is restricted to the roles that make assignments and returns only id, name, email
    and role.
11. **`POST /quotations/{id}/send/` was added**, so the `SENT` status (and the immutability rule
    attached to it) is reachable rather than dead code.
12. **A technician screen is included in the web app.** Part 2 owns that flow, but having it
    here means a reviewer can exercise the full enquiry→report→review loop without the mobile
    app, and it exercises the exact API contract Part 2 will use.

---

## 8. Known gaps and what is next

Being honest about these is worth more than hiding them.

### Built, but with limits

- **Photo upload is contract-only.** `POST /site-photos/presign/` returns presigned S3 URLs and
  `POST /site-photos/` registers the result, but with no S3 bucket configured the presign
  response says so and names the local fallback. The seeded report carries two real photos so
  the review screen is not empty. Part 2 is where upload is actually driven.
- **The quotation PDF renders on demand.** `GET /quotations/{id}/pdf/` returns `202` and queues
  a Celery task the first time, then the URL once it is rendered. There is no polling UI — you
  call the endpoint again.
- **Notifications ship a console backend.** The outbox row, the worker, the retry sweep and the
  pluggable backend interface are all real; an SMTP backend is included and selected by one
  settings line. Swapping in the WhatsApp Business API is one more backend class.
- **The escalation window is a settings value** (`ESCALATION_MINUTES`, default 30). Set it to
  `1` in `.env` and restart `beat` to watch it fire during a demo — nobody waits half an hour.
- **The frontend `web` service runs the Vite dev server**, not a production build behind nginx.
  Right for a demo, wrong for a deployment; `npm run build` is what CI checks.

### Not built, deliberately

Password reset, email verification, self-registration, WebSockets, dashboard charts, soft
deletes, multi-tenancy, i18n, and a custom admin UI for Price Master or routing rules. None are
in the brief, and each would have cost a feature that is.

### Part 2 readiness

Everything the mobile app needs exists today and is covered by tests:

| Endpoint | Purpose | Status |
| --- | --- | --- |
| `POST /auth/login/` | Same users, same JWT — nothing mobile-specific | ✅ |
| `GET /tasks/` | Scoped to the technician: another technician's id is a 404 | ✅ |
| `POST /site-reports/` | Accepts `client_uuid` **and** `Idempotency-Key`, so an offline retry cannot duplicate | ✅ tested both ways |
| `POST /site-reports/{id}/submit/` | Marks submitted; the report then appears for the team leader | ✅ |
| `GET /site-reports/{id}/` | Returns `review_comment`, so the technician sees what to correct | ✅ tested |
| `POST /site-photos/presign/` | Presigned S3 URLs — photos never stream through Django | ✅ contract built |

`client_uuid` and the idempotency middleware are the two things that had to exist *before* Part 2
starts. A sync retrying over a flaky network will send the same report twice, and retrofitting
the fix after the mobile app is written means changing both sides at once.

### The scaling path

Documented rather than pre-built — see [`docs/architecture.md`](docs/architecture.md) for the
stage-by-stage table (read replica → pgbouncer → partitioned event tables → nightly rollups) and
what is already in place to make each step a configuration change rather than a rewrite.

---

## 9. Repository layout

```
.
├─ docker-compose.yml        # db, redis, api, worker, beat, web
├─ .env.example              # committed; .env is gitignored
├─ docs/
│  ├─ er-diagram.png/.svg    # generated by graph_models
│  ├─ openapi.yml            # generated by drf-spectacular
│  ├─ architecture.md        # services, latency budgets, scaling path
│  ├─ api-walkthrough.md     # the whole flow as curl commands, with real output
│  ├─ screenshots/           # the screens above
│  └─ brief/                 # the original assignment brief and plan
├─ backend/
│  ├─ config/settings/{base,dev,prod,test}.py
│  ├─ core/        # BaseModel, permissions, scoping, pagination,
│  │               # exception handler, idempotency middleware, seed_demo
│  ├─ accounts/    # User, roles, JWT views, /me/
│  ├─ catalog/     # lookups, Price Master, price history
│  ├─ enquiries/   # models, state.py, services.py, views, tasks
│  ├─ routing/     # routing_rule + resolve_target
│  ├─ fieldwork/   # site_task, site_report, site_photo
│  ├─ quotations/  # versions, snapshots, PDF task
│  ├─ followups/   # remarks and ageing
│  ├─ dashboard/   # one aggregate query
│  ├─ notifications/  # outbox + pluggable backends
│  └─ tests/       # 165 tests
└─ frontend/src/
   ├─ api/         # axios client, contract types, query hooks
   ├─ auth/        # AuthContext, route guards
   ├─ components/  # Layout and shared UI
   ├─ features/    # enquiries, quotations, tasks, followups, dashboard, price master
   └─ routes.tsx
```

The rule that keeps it readable: **views validate and authorise, services decide, models store.**
A view containing a business rule is a view that cannot be reused from a management command or a
Celery task, and that separation is what `services.py` exists for.

### Tests

165 tests, in the order they were written — each alongside its feature, not at the end.

| File | What it protects |
| --- | --- |
| `test_enquiry_code.py` | 50 concurrent creates → 50 unique, gapless codes |
| `test_rbac.py` | 6 roles × 16 endpoints, plus the 404-not-403 scoping case |
| `test_state_machine.py` | Every transition outside the table is refused |
| `test_routing.py` | STP and RO resolve to different team leaders; editing a rule takes effect |
| `test_quotations.py` | V2 keeps V1's prices after a Price Master edit; mixed GST; the V3 cap |
| `test_query_budget.py` | Exact query counts on the list and detail endpoints |
| `test_followups.py` | Remark and next date are one transaction; ageing buckets |
| `test_won_lost.py` | The database refuses Won with no PO; dashboard counts match the lists |
| `test_fieldwork.py` | The five task statuses, review, resubmission, idempotency |

```bash
docker compose exec api pytest -q
```
