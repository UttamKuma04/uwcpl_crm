"""Test 3 — illegal transitions are rejected.

The value here is not that NEW -> WON raises; it is that *every* move not in
the table raises, which is checked exhaustively below. A state machine that is
only tested on its happy path is a state machine with holes.
"""

from __future__ import annotations

import pytest

from accounts.models import Role
from enquiries import services as enquiry_services
from enquiries.models import EnquiryEvent, EnquiryStatus
from enquiries.state import ALLOWED, InvalidTransition, transition


@pytest.fixture
def enquiry(roles, reference_data):
    return enquiry_services.create_enquiry(
        actor=roles[Role.SALES],
        customer=enquiry_services.get_or_create_customer(
            actor=roles[Role.SALES], data={"name": "State Machine Ltd", "city": "Pune"}
        ),
        source=reference_data["source"],
        requirement="State machine fixture",
    )


@pytest.mark.django_db
def test_new_cannot_jump_straight_to_won(enquiry, roles):
    with pytest.raises(InvalidTransition) as exc:
        transition(enquiry, to=EnquiryStatus.WON, actor=roles[Role.SALES])
    assert "cannot move to WON" in str(exc.value)

    enquiry.refresh_from_db()
    assert enquiry.status == EnquiryStatus.NEW


@pytest.mark.django_db
def test_rejected_transition_writes_no_event(enquiry, roles):
    """A refused transition must leave no trace: no status change and no audit
    row claiming one happened."""
    before = EnquiryEvent.objects.filter(enquiry=enquiry).count()

    with pytest.raises(InvalidTransition):
        transition(enquiry, to=EnquiryStatus.QUOTED, actor=roles[Role.SALES])

    assert EnquiryEvent.objects.filter(enquiry=enquiry).count() == before


@pytest.mark.django_db
def test_every_transition_outside_the_table_is_refused(enquiry, roles, reference_data):
    """Exhaustive: for each state, assert that every target not listed in
    ALLOWED raises.

    Forcing the row into a state uses a raw UPDATE — the only way to bypass the
    state machine — and has to satisfy the CHECK constraints while doing so,
    which is a second reminder that the terminal states carry required columns.
    """
    from datetime import date
    from decimal import Decimal

    actor = roles[Role.SALES]
    companions = {
        EnquiryStatus.WON: {"po_amount": Decimal("1000.00"), "order_date": date.today()},
        EnquiryStatus.LOST: {"lost_reason": reference_data["lost_reason"]},
    }

    for from_status, permitted in ALLOWED.items():
        for target in EnquiryStatus.values:
            if target in permitted:
                continue
            type(enquiry).objects.filter(pk=enquiry.pk).update(
                status=from_status, **companions.get(from_status, {})
            )
            enquiry.refresh_from_db()
            with pytest.raises(InvalidTransition):
                transition(enquiry, to=target, actor=actor)


@pytest.mark.django_db
def test_terminal_states_have_no_exits():
    assert ALLOWED[EnquiryStatus.WON] == set()
    assert ALLOWED[EnquiryStatus.LOST] == set()


@pytest.mark.django_db
def test_every_status_appears_in_the_transition_table():
    """A status added to the enum but not to ALLOWED would raise KeyError at
    runtime inside transition(). Cheaper to catch here."""
    assert set(ALLOWED) == set(EnquiryStatus.values)


@pytest.mark.django_db
def test_rejected_report_can_be_resubmitted():
    """The brief's resubmission requirement — the only loop in the diagram."""
    assert EnquiryStatus.SUBMITTED in ALLOWED[EnquiryStatus.REJECTED]


@pytest.mark.django_db
def test_every_status_change_records_actor_and_timestamp(enquiry, roles):
    actor = roles[Role.SALES]
    transition(enquiry, to=EnquiryStatus.CLASSIFIED, actor=actor, comment="Classified")

    event = EnquiryEvent.objects.filter(enquiry=enquiry).order_by("-created_at").first()
    assert event.from_status == EnquiryStatus.NEW
    assert event.to_status == EnquiryStatus.CLASSIFIED
    assert event.actor_id == actor.pk
    assert event.created_at is not None
    assert event.comment == "Classified"
