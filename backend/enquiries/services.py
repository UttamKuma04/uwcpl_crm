"""Enquiry business logic.

Views validate and authorise; these functions decide; models store. Everything
here is callable from a DRF view, a management command, a Celery task or (in
Part 2) a mobile-specific endpoint, because none of it touches `request`.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.db import connection, transaction
from django.utils import timezone

from accounts.models import Role
from catalog.models import LostReason, PlantType, Segment, SourceChannel
from core.exceptions import BusinessRuleViolation
from enquiries.models import (
    Customer,
    Enquiry,
    EnquiryEvent,
    EnquiryStatus,
    EnquiryType,
)
from enquiries.state import transition
from routing.services import resolve_target

ENQUIRY_CODE_PREFIX = "ENQ"


# --------------------------------------------------------------------------
# Enquiry ID
# --------------------------------------------------------------------------
def next_enquiry_code(year: int) -> str:
    """Atomically reserve the next sequence number for `year`.

    Must be called inside a transaction.

    `MAX(id)+1` and `count()+1` both race: the read and the write are two
    statements, so two concurrent requests read the same value and build the
    same code. This is one statement. Postgres holds the row lock taken by the
    UPDATE until the transaction commits, so a concurrent caller *blocks* on
    the row rather than reading a stale value.

    The upsert form also means the first enquiry of a new year creates its own
    counter row — no January deployment step.

    Chosen over a Postgres sequence because this is gapless: a sequence burns
    its number on rollback, and a missing ENQ-2026-0042 in an audited document
    series invites the question "what happened to enquiry 42?".
    """
    with connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO enquiry_counter (year, last_value)
                 VALUES (%s, 1)
            ON CONFLICT (year)
              DO UPDATE SET last_value = enquiry_counter.last_value + 1
              RETURNING last_value
            """,
            [year],
        )
        seq = cur.fetchone()[0]
    return f"{ENQUIRY_CODE_PREFIX}-{year}-{seq:04d}"


# --------------------------------------------------------------------------
# Create
# --------------------------------------------------------------------------
@transaction.atomic
def create_enquiry(
    *,
    actor,
    customer: Customer,
    source: SourceChannel,
    requirement: str,
    is_critical: bool = False,
    owner=None,
) -> Enquiry:
    """Create an enquiry with a generated code and its first audit event.

    The code reservation, the insert and the event are one transaction, so a
    failure anywhere rolls the counter back with it and leaves no hole.
    """
    enquiry = Enquiry.objects.create(
        code=next_enquiry_code(timezone.localdate().year),
        customer=customer,
        source=source,
        requirement=requirement,
        is_critical=is_critical,
        status=EnquiryStatus.NEW,
        owner=owner or actor,
        created_by=actor,
    )
    EnquiryEvent.objects.create(
        enquiry=enquiry,
        from_status="",
        to_status=EnquiryStatus.NEW,
        actor=actor,
        comment="Enquiry created",
    )
    return enquiry


@transaction.atomic
def get_or_create_customer(*, actor, data: dict) -> Customer:
    """Reuse an existing customer when the name and phone already match.

    Keeps the create-enquiry form to one screen without accumulating a
    duplicate customer row per enquiry.
    """
    name = data["name"].strip()
    phone = (data.get("phone") or "").strip()
    existing = Customer.objects.filter(name__iexact=name, phone=phone).first()
    if existing:
        return existing
    return Customer.objects.create(
        name=name,
        contact_person=(data.get("contact_person") or "").strip(),
        phone=phone,
        email=(data.get("email") or "").strip(),
        city=(data.get("city") or "").strip(),
        state=(data.get("state") or "").strip(),
        created_by=actor,
    )


# --------------------------------------------------------------------------
# Classify and route
# --------------------------------------------------------------------------
@transaction.atomic
def classify_enquiry(
    *,
    enquiry: Enquiry,
    actor,
    enquiry_type: str,
    segment: str | None = None,
    plant_type: PlantType | None = None,
) -> Enquiry:
    """Set type and segment, then route.

    Direct Quotation stops at CLASSIFIED — Sales raises the quotation straight
    away. Site Visit is routed by segment: that call deliberately passes
    *segment only*, because the brief's flow sends a Plants enquiry to the
    Design Manager first, and it is the Design Manager who then picks a team
    leader by plant type (see assign_team_leader).
    """
    if enquiry_type == EnquiryType.SITE_VISIT and not segment:
        raise BusinessRuleViolation(
            "A site-visit enquiry needs a segment.",
            fields={"segment": ["Required for a site visit."]},
        )
    if segment == Segment.PLANTS and plant_type is None:
        raise BusinessRuleViolation(
            "A Plants enquiry needs a plant type so it can be routed to the right team leader.",
            fields={"plant_type_id": ["Required for the Plants segment."]},
        )

    enquiry.enquiry_type = enquiry_type
    enquiry.segment = segment or ""
    enquiry.plant_type = plant_type
    enquiry.save(update_fields=["enquiry_type", "segment", "plant_type", "updated_at"])

    transition(
        enquiry,
        to=EnquiryStatus.CLASSIFIED,
        actor=actor,
        comment=f"Classified as {enquiry.get_enquiry_type_display()}"
        + (f" / {enquiry.get_segment_display()}" if segment else ""),
    )

    if enquiry_type == EnquiryType.DIRECT_QUOTATION:
        return enquiry

    role, user = resolve_target(segment=segment, plant_type=None)
    target = user.full_name if user else role
    transition(
        enquiry,
        to=EnquiryStatus.ROUTED,
        actor=actor,
        comment=f"Auto-routed to {target} by rule for segment {segment}",
    )
    return enquiry


@transaction.atomic
def assign_team_leader(*, enquiry: Enquiry, actor, team_leader=None) -> Enquiry:
    """Assign the team leader who will raise the site visit.

    With no explicit user, the routing table decides — and this is the call
    that passes the plant type, so STP and RO land on different team leaders.
    An explicit `team_leader` lets the Design Manager override a rule for one
    enquiry without editing the rule for everyone.
    """
    if team_leader is None:
        role, team_leader = resolve_target(segment=enquiry.segment, plant_type=enquiry.plant_type)
        if team_leader is None:
            raise BusinessRuleViolation(
                f"The routing rule for {enquiry.segment}/{enquiry.plant_type} resolves to "
                f"role {role} with no specific user. Pick a team leader explicitly."
            )

    if team_leader.role != Role.TEAM_LEADER:
        raise BusinessRuleViolation(
            f"{team_leader.full_name} is {team_leader.get_role_display()}, not a Team Leader.",
            fields={"team_leader_id": ["Must be a user with the TEAM_LEADER role."]},
        )

    enquiry.assigned_tl = team_leader
    enquiry.save(update_fields=["assigned_tl", "updated_at"])
    transition(
        enquiry,
        to=EnquiryStatus.TL_ASSIGNED,
        actor=actor,
        comment=f"Team leader set to {team_leader.full_name}",
    )
    return enquiry


def routing_suggestion(*, enquiry: Enquiry) -> dict:
    """What the routing table says about this enquiry, without changing it.

    Lets the Design Manager's screen show the rule-derived team leader before
    committing — and makes the "edit one rule row, no redeploy" demo visible.
    """
    role, user = resolve_target(segment=enquiry.segment, plant_type=enquiry.plant_type)
    return {
        "assign_to_role": role,
        "assign_to_user": None
        if user is None
        else {"id": user.id, "full_name": user.full_name, "role": user.role},
    }


# --------------------------------------------------------------------------
# Close
# --------------------------------------------------------------------------
@transaction.atomic
def mark_won(*, enquiry: Enquiry, actor, po_amount: Decimal, order_date: date) -> Enquiry:
    """Won needs a PO amount and an order date. Both are written in the same
    UPDATE as the status, because the CHECK constraint requires them together."""
    if po_amount is None or order_date is None:
        raise BusinessRuleViolation(
            "A won enquiry needs both a PO amount and an order date.",
            fields={
                **({} if po_amount is not None else {"po_amount": ["Required."]}),
                **({} if order_date is not None else {"order_date": ["Required."]}),
            },
        )
    if po_amount <= 0:
        raise BusinessRuleViolation(
            "PO amount must be greater than zero.",
            fields={"po_amount": ["Must be greater than zero."]},
        )

    return transition(
        enquiry,
        to=EnquiryStatus.WON,
        actor=actor,
        comment=f"Won — PO {po_amount} dated {order_date}",
        po_amount=po_amount,
        order_date=order_date,
        closed_at=timezone.now(),
    )


@transaction.atomic
def mark_lost(*, enquiry: Enquiry, actor, lost_reason: LostReason, comment: str = "") -> Enquiry:
    if lost_reason is None:
        raise BusinessRuleViolation(
            "A lost enquiry needs a reason.",
            fields={"lost_reason_id": ["Required."]},
        )
    return transition(
        enquiry,
        to=EnquiryStatus.LOST,
        actor=actor,
        comment=comment or f"Lost — {lost_reason.label}",
        lost_reason=lost_reason,
        closed_at=timezone.now(),
    )
