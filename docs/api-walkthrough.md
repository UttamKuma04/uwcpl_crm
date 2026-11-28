# API walkthrough

The whole flow as HTTP calls, in order, for anyone who wants to verify the backend without
clicking through the UI. Everything below was run against a freshly seeded stack.

Swagger UI at <http://localhost:8000/api/docs/> is the interactive version; the committed schema
is [`openapi.yml`](openapi.yml).

> **One caveat before you start:** login is throttled to **5 attempts per minute per IP**, and
> `django-axes` locks an account for 30 minutes after 5 failures. If you script this, log in once
> per user and reuse the token. Hitting the limit means the protection is working.

---

## 0. Setup

```bash
API=http://localhost:8000/api/v1

login() {
  curl -s -X POST $API/auth/login/ -H 'Content-Type: application/json' \
    -d "{\"email\":\"$1\",\"password\":\"uwcpl@2026\"}"
}

SALES=$(login sales@uwcpl.test | jq -r .access)
DM=$(login dm@uwcpl.test       | jq -r .access)
TL=$(login tl.rajesh@uwcpl.test| jq -r .access)
TECH=$(login tech@uwcpl.test   | jq -r .access)
```

The access token comes back in the body. The **refresh token does not** — it is set as an
`HttpOnly` cookie scoped to `/api/v1/auth/`, which JavaScript cannot read. `POST /auth/refresh/`
rotates it and blacklists the one it replaces.

---

## 1. Who am I

```bash
curl -s $API/me/ -H "Authorization: Bearer $SALES" | jq
```

```json
{
  "id": 1,
  "email": "sales@uwcpl.test",
  "full_name": "Priya Sharma",
  "role": "SALES",
  "actions": ["customer.create", "dashboard.view", "enquiry.classify", "enquiry.close",
              "enquiry.create", "enquiry.view", "followup.log", "price.read",
              "quotation.create", "quotation.view", "..."],
  "menus": ["dashboard", "enquiries", "quotations", "followups", "price-master"]
}
```

The React app builds its sidebar and route guards from `menus` and `actions` — there is no
role→menu map in TypeScript, so the UI cannot drift from what the server enforces.

## 2. Dropdowns, in one call

```bash
curl -s $API/lookups/ -H "Authorization: Bearer $SALES" | jq 'keys'
# ["enquiry_types","lost_reasons","plant_types","segments","source_channels"]
```

Cached for an hour, so the create-enquiry form does not fire four requests on mount.

---

## 3. Create an enquiry

```bash
curl -s -X POST $API/enquiries/ \
  -H "Authorization: Bearer $SALES" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d '{
    "customer": {"name":"Walkthrough Chemicals Ltd","contact_person":"R Nair",
                 "phone":"+91 98111 00222","city":"Vapi","state":"Gujarat"},
    "source_id": 1,
    "requirement": "STP 50 KLD for the new block, site visit needed.",
    "is_critical": true
  }' | jq '{code, status, owner: .owner.full_name}'
```

```json
{ "code": "ENQ-2026-0007", "status": "NEW", "owner": "Priya Sharma" }
```

No `code` and no `status` are accepted on input. The code comes from an atomic counter row (see
the README); the status is always `NEW`.

## 4. A role that lacks the action gets 403, not a hidden button

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST $API/enquiries/7/classify/ \
  -H "Authorization: Bearer $TL" -H 'Content-Type: application/json' \
  -d '{"enquiry_type":"SITE_VISIT","segment":"PLANTS"}'
# 403
```

## 5. Classify — which also routes

```bash
curl -s -X POST $API/enquiries/7/classify/ \
  -H "Authorization: Bearer $SALES" -H 'Content-Type: application/json' \
  -d '{"enquiry_type":"SITE_VISIT","segment":"PLANTS","plant_type_id":1}' \
  | jq '{status, segment, plant: .plant_type.code}'
# { "status": "ROUTED", "segment": "PLANTS", "plant": "STP" }
```

Two transitions happened: `NEW → CLASSIFIED`, then `CLASSIFIED → ROUTED`, each with its own audit
row. The routing call at this point deliberately passes **no plant type**, so a Plants enquiry
goes to the Design Manager first — the brief's flow.

## 6. What the routing table says

```bash
curl -s $API/enquiries/7/routing/ -H "Authorization: Bearer $DM" | jq
# { "assign_to_role": "TEAM_LEADER",
#   "assign_to_user": { "id": 2, "full_name": "Rajesh Kumar", "role": "TEAM_LEADER" } }
```

**This is the demo worth rehearsing.** Open <http://localhost:8000/admin/routing/routingrule/>,
change the `PLANTS / STP` row's assigned user from Rajesh to Suresh, save, and call this endpoint
again. It returns Suresh. One `UPDATE`, no redeploy, no cache flush — a `post_save` signal bumps
the cache version.

## 7. Assign the team leader

```bash
curl -s -X POST $API/enquiries/7/assign-tl/ -H "Authorization: Bearer $DM" \
  -H 'Content-Type: application/json' -d '{}' \
  | jq '{status, tl: .assigned_tl.full_name}'
# { "status": "TL_ASSIGNED", "tl": "Rajesh Kumar" }
```

An empty body means "use the routing table". `{"team_leader_id": N}` overrides it for this one
enquiry without editing the rule for everyone.

---

## 8. Assign the site visit — and prove idempotency

```bash
KEY=$(uuidgen)
BODY='{"enquiry_id":7,"assigned_to_id":6,"due_date":"2026-12-05","instructions":"Measure the pump room."}'

curl -s -X POST $API/tasks/ -H "Authorization: Bearer $TL" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -d "$BODY" | jq '{id, status}'
# { "id": 2, "status": "ASSIGNED" }

# Exactly the same request again:
curl -si -X POST $API/tasks/ -H "Authorization: Bearer $TL" \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -d "$BODY" | grep -i 'idempotent-replay'
# Idempotent-Replay: true
```

Same task id, one row in the database. This is what makes Part 2's offline sync safe: a mobile
client that never saw our response can retry without creating a duplicate.

## 9. Technician: start, file, submit

```bash
curl -s -X POST $API/tasks/2/start/ -H "Authorization: Bearer $TECH" | jq '.status'
# "IN_PROGRESS"

curl -s -X POST $API/site-reports/ -H "Authorization: Bearer $TECH" \
  -H 'Content-Type: application/json' \
  -d "{\"task_id\":2,\"client_uuid\":\"$(uuidgen)\",\"height\":\"3.40\",\"width\":\"11.00\",
       \"unit\":\"M\",\"erection_location\":\"North yard\",\"water_sample_id\":\"WS-2026-0999\"}" \
  | jq '{id, attempt}'
# { "id": 2, "attempt": 1 }

curl -s -X POST $API/site-reports/2/submit/ -H "Authorization: Bearer $TECH" | jq '.task_status'
# "SUBMITTED"
```

Validation, three layers deep:

```bash
curl -s -X POST $API/site-reports/ -H "Authorization: Bearer $TECH" \
  -H 'Content-Type: application/json' -d '{"task_id":2,"height":"0","width":"5"}' | jq
# 400 { "detail": "Validation failed.", "code": "invalid",
#       "fields": { "height": ["Ensure this value is greater than or equal to 0.01."] } }
```

The serializer refuses it; a `CHECK (height > 0)` constraint sits behind the serializer in case
anything ever reaches the table another way.

## 10. Review: reject, correct, resubmit, approve

```bash
# An empty rejection is refused — the technician has to know what to fix.
curl -s -X POST $API/site-reports/2/reject/ -H "Authorization: Bearer $TL" \
  -H 'Content-Type: application/json' -d '{"comment":""}' | jq '{code, detail}'
# { "code": "business_rule_violation", "detail": "Rejecting a report requires a comment..." }

curl -s -X POST $API/site-reports/2/reject/ -H "Authorization: Bearer $TL" \
  -H 'Content-Type: application/json' -d '{"comment":"Width is wrong, re-measure."}' \
  | jq '{task_status, review_comment}'
# { "task_status": "REJECTED", "review_comment": "Width is wrong, re-measure." }

# The technician reads the comment — this is the Part 2 contract.
curl -s $API/site-reports/2/ -H "Authorization: Bearer $TECH" | jq -r .review_comment

# Corrected values are a NEW attempt; attempt 1 is preserved.
curl -s -X POST $API/site-reports/ -H "Authorization: Bearer $TECH" \
  -H 'Content-Type: application/json' \
  -d "{\"task_id\":2,\"client_uuid\":\"$(uuidgen)\",\"height\":\"3.40\",\"width\":\"12.80\",\"unit\":\"M\"}" \
  | jq '.attempt'
# 2

curl -s -X POST $API/site-reports/3/submit/ -H "Authorization: Bearer $TECH" > /dev/null
curl -s -X POST $API/site-reports/3/approve/ -H "Authorization: Bearer $TL" \
  -H 'Content-Type: application/json' -d '{"comment":"Approved."}' | jq '.task_status'
# "APPROVED"

curl -s $API/site-reports/2/ -H "Authorization: Bearer $TL" | jq '{attempt, width}'
# { "attempt": 1, "width": "11.00" }   <- the original values, untouched
```

---

## 11. Quotation V1, a price change, then V2

```bash
curl -s $API/price-master/ -H "Authorization: Bearer $SALES" \
  | jq '.[] | select(.item_code=="STP-50KLD") | {unit_price, gst_rate}'
# { "unit_price": "1850000.00", "gst_rate": "18.00" }

curl -s -X POST $API/enquiries/7/quotations/ -H "Authorization: Bearer $SALES" \
  -H 'Content-Type: application/json' \
  -d '{"items":[{"item_code":"STP-50KLD","qty":"1","discount_pct":"5"},
                {"item_code":"CHEM-CHLORINE","qty":"10"}],
       "valid_until":"2026-12-31","terms":"50% advance."}' \
  | jq '{version, subtotal, tax_total, grand_total}'
# { "version": 1, "subtotal": "1789000.00", "tax_total": "317925.00", "grand_total": "2106925.00" }
```

Note the tax: `1,757,500 × 18%` **plus** `31,500 × 5%` = `317,925`. GST is summed per line from
each line's own snapshotted rate, because a quotation mixes rates.

Note also what the request does **not** contain: any price. The serializer does not accept
`unit_price` at all, so a crafted request cannot quote its own price — that is what "Price Master
is read-only for Sales" means in practice.

Now the Admin raises the price by 20% (in the Django admin, or equivalently):

```bash
docker compose exec api python manage.py shell -c "
from decimal import Decimal
from accounts.models import Role, User
from catalog.models import PriceMaster
item = PriceMaster.objects.get(item_code='STP-50KLD')
item.unit_price = item.unit_price * Decimal('1.20')
item.updated_by = User.objects.get(role=Role.ADMIN)
item.save()"
```

A `price_history` row is written automatically by a `pre_save` signal — who changed it, from
what, to what, and when. Then V2:

```bash
curl -s -X POST $API/enquiries/7/quotations/ -H "Authorization: Bearer $SALES" \
  -H 'Content-Type: application/json' \
  -d '{"items":[{"item_code":"STP-50KLD","qty":"1","discount_pct":"5"},
                {"item_code":"CHEM-CHLORINE","qty":"10"}]}' \
  | jq '{version, grand_total, line_price: .items[0].unit_price}'
# { "version": 2, "grand_total": "2521695.00", "line_price": "2220000.00" }

curl -s $API/quotations/1/ -H "Authorization: Bearer $SALES" \
  | jq '{version, status, grand_total, line_price: .items[0].unit_price}'
# { "version": 1, "status": "SUPERSEDED", "grand_total": "2106925.00", "line_price": "1850000.00" }
```

**V1 is unchanged.** That is the snapshot design working: V2 took its own copy of the new price,
and V1 still shows the customer exactly what they were quoted.

V3 is allowed; V4 is not:

```bash
# ... after creating V3 ...
# 422 { "detail": "Maximum 3 quotation versions per enquiry (V3 already exists)." }
```

---

## 12. Win — and the constraint behind it

```bash
# PO amount without an order date:
curl -s -X POST $API/enquiries/7/win/ -H "Authorization: Bearer $SALES" \
  -H 'Content-Type: application/json' -d '{"po_amount":"2500000.00"}' | jq '.fields'
# { "order_date": ["This field is required."] }

curl -s -X POST $API/enquiries/7/win/ -H "Authorization: Bearer $SALES" \
  -H 'Content-Type: application/json' \
  -d '{"po_amount":"2500000.00","order_date":"2026-11-28"}' \
  | jq '{status, po_amount, order_date}'
# { "status": "WON", "po_amount": "2500000.00", "order_date": "2026-11-28" }
```

WON is terminal, and the state machine says so:

```bash
curl -s -X POST $API/enquiries/7/lose/ -H "Authorization: Bearer $SALES" \
  -H 'Content-Type: application/json' -d '{"lost_reason_id":1}' | jq '{code, detail}'
# 409 { "code": "invalid_transition",
#       "detail": "ENQ-2026-0007 is WON and cannot move to LOST. Allowed: nothing (terminal state)." }
```

The service refuses it *and* a `CHECK (status <> 'WON' OR (po_amount IS NOT NULL AND
order_date IS NOT NULL))` constraint means no code path can write a Won row without a PO.
`tests/test_won_lost.py` proves that by bypassing the service entirely and asserting the
`IntegrityError`.

---

## 13. Follow-ups with ageing buckets

```bash
curl -s $API/followups/due/ -H "Authorization: Bearer $SALES" \
  | jq '{ageing_definition, buckets, total}'
```

```json
{
  "ageing_definition": "Days since the enquiry was created.",
  "buckets": { "0-30": 1, "31-90": 1, "90+": 1 },
  "total": 3
}
```

All three buckets populated by the seed. The bucket is computed by Postgres (`ExtractDay` plus a
`CASE`), so the whole screen is one query and the numbers stay right under pagination.

Logging a remark also sets the next date — one transaction, because they are one requirement:

```bash
curl -s -X POST $API/enquiries/3/followups/ -H "Authorization: Bearer $SALES" \
  -H 'Content-Type: application/json' \
  -d '{"remark":"Called, revised drawing promised.","next_follow_up_date":"2026-12-10"}' | jq
```

A past date is refused with a field-level error (`422`), because a user should never be able to
schedule one.

## 14. Dashboard

```bash
curl -s "$API/dashboard/summary/?date_from=2025-01-01&date_to=2026-12-31" \
  -H "Authorization: Bearer $SALES" | jq
```

```json
{
  "total": 7, "quoted": 4, "won": 2, "lost": 1,
  "decided": 3, "open": 4,
  "won_value": "8615325.00",
  "conversion_rate": 66.7,
  "conversion_rate_definition": "won / (won + lost), over enquiries created in range",
  "scope": "SALES"
}
```

One conditional-aggregation query, not five `count()` calls. `scope` names the role whose
queryset produced the numbers: sign in as Accounts or Admin and the same endpoint returns
company-wide figures from the same code path.

## 15. The audit trail

```bash
curl -s $API/enquiries/7/events/ -H "Authorization: Bearer $SALES" \
  | jq -r 'reverse | .[] | "\(.from_status // "(new)") -> \(.to_status)  \(.actor.full_name // "system")"'
```

```
(new)          -> NEW              Priya Sharma
NEW            -> CLASSIFIED       Priya Sharma
CLASSIFIED     -> ROUTED           Priya Sharma
ROUTED         -> TL_ASSIGNED      Anita Desai
TL_ASSIGNED    -> VISIT_ASSIGNED   Rajesh Kumar
VISIT_ASSIGNED -> IN_PROGRESS      Mohan Yadav
IN_PROGRESS    -> SUBMITTED        Mohan Yadav
SUBMITTED      -> REJECTED         Rajesh Kumar
REJECTED       -> SUBMITTED        Mohan Yadav
SUBMITTED      -> APPROVED         Rajesh Kumar
APPROVED       -> QUOTED           Priya Sharma
QUOTED         -> QUOTED           Priya Sharma
QUOTED         -> WON              Priya Sharma
```

Every row written by `transition()`, in the same transaction as the status change it describes.
There is no API path that updates or deletes any of them.

---

## 16. Scoping: 404, not 403

A second Sales user may call the detail endpoint — the role permits it — but must not see
another owner's enquiry:

```bash
curl -s -o /dev/null -w '%{http_code}\n' $API/enquiries/7/ -H "Authorization: Bearer $OTHER_SALES"
# 404
```

404 rather than 403 is deliberate: a 403 would confirm the id exists. The queryset is filtered
by role before any object is fetched, so the row is invisible rather than forbidden.

## 17. The escalation sweep

```bash
# Drop the window to one minute, restart beat, and watch:
sed -i 's/^ESCALATION_MINUTES=.*/ESCALATION_MINUTES=1/' .env
docker compose up -d --force-recreate api worker beat
docker compose logs -f worker | grep -i escalat
```

A Celery beat task sweeps every minute for critical enquiries with no action inside the window.
It uses `select_for_update(skip_locked=True)` so concurrent workers take disjoint row sets, and
filters `escalated_at__isnull=True` so it is idempotent however often it runs — the escalated
enquiry shows an `escalated` badge in the UI and an audit event naming the system as the actor.
