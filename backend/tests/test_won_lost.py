"""Test 8 — Won without a PO amount is rejected, by the database itself.

The service refuses it, and so does the CHECK constraint behind the service.
The second half is the point: the constraint means no code path — not a view, a
shell session, or a future management command — can create a Won enquiry with
no PO. The test proves the constraint is really in the schema by bypassing the
service entirely.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from accounts.models import Role
from catalog.models import Segment
from core.exceptions import BusinessRuleViolation
from enquiries import services as enquiry_services
from enquiries.models import Enquiry, EnquiryStatus, EnquiryType
from quotations.services import create_revision


@pytest.fixture
def quoted(roles, reference_data, prices):
    sales = roles[Role.SALES]
    enquiry = enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Close Test Ltd", "city": "Pune"}
        ),
        source=reference_data["source"],
        requirement="Ready to close",
    )
    enquiry_services.classify_enquiry(
        enquiry=enquiry,
        actor=sales,
        enquiry_type=EnquiryType.DIRECT_QUOTATION,
        segment=Segment.CHEMICALS,
    )
    enquiry.refresh_from_db()
    create_revision(enquiry=enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "1"}])
    enquiry.refresh_from_db()
    return enquiry


@pytest.mark.django_db(transaction=True)
def test_database_refuses_won_without_a_po_amount(quoted):
    """Bypass the service and write the row directly: the CHECK constraint
    still refuses it."""
    with pytest.raises(IntegrityError), transaction.atomic():
        Enquiry.objects.filter(pk=quoted.pk).update(
            status=EnquiryStatus.WON, po_amount=None, order_date=None
        )


@pytest.mark.django_db(transaction=True)
def test_database_refuses_won_with_an_amount_but_no_order_date(quoted):
    with pytest.raises(IntegrityError), transaction.atomic():
        Enquiry.objects.filter(pk=quoted.pk).update(
            status=EnquiryStatus.WON, po_amount=Decimal("1000.00"), order_date=None
        )


@pytest.mark.django_db(transaction=True)
def test_database_refuses_lost_without_a_reason(quoted):
    with pytest.raises(IntegrityError), transaction.atomic():
        Enquiry.objects.filter(pk=quoted.pk).update(status=EnquiryStatus.LOST, lost_reason=None)


@pytest.mark.django_db
def test_service_refuses_a_zero_po_amount(quoted, roles):
    with pytest.raises(BusinessRuleViolation):
        enquiry_services.mark_won(
            enquiry=quoted,
            actor=roles[Role.SALES],
            po_amount=Decimal("0.00"),
            order_date=date.today(),
        )
    quoted.refresh_from_db()
    assert quoted.status == EnquiryStatus.QUOTED


@pytest.mark.django_db
def test_win_endpoint_requires_both_fields(quoted, roles, client_for):
    response = client_for(roles[Role.SALES]).post(
        f"/api/v1/enquiries/{quoted.pk}/win/", {"po_amount": "500000.00"}, format="json"
    )
    assert response.status_code == 400
    assert "order_date" in response.json()["fields"]


@pytest.mark.django_db
def test_winning_sets_po_order_date_and_closed_at_in_one_write(quoted, roles):
    enquiry_services.mark_won(
        enquiry=quoted,
        actor=roles[Role.SALES],
        po_amount=Decimal("1180000.00"),
        order_date=date.today(),
    )
    quoted.refresh_from_db()
    assert quoted.status == EnquiryStatus.WON
    assert quoted.po_amount == Decimal("1180000.00")
    assert quoted.order_date == date.today()
    assert quoted.closed_at is not None
    assert quoted.events.filter(to_status=EnquiryStatus.WON).exists()


@pytest.mark.django_db
def test_losing_requires_and_records_a_reason(quoted, roles, reference_data):
    enquiry_services.mark_lost(
        enquiry=quoted,
        actor=roles[Role.SALES],
        lost_reason=reference_data["lost_reason"],
        comment="Competitor undercut us",
    )
    quoted.refresh_from_db()
    assert quoted.status == EnquiryStatus.LOST
    assert quoted.lost_reason_id == reference_data["lost_reason"].pk
    assert quoted.closed_at is not None


@pytest.mark.django_db
def test_a_won_enquiry_is_terminal(quoted, roles, reference_data):
    from enquiries.state import InvalidTransition

    enquiry_services.mark_won(
        enquiry=quoted,
        actor=roles[Role.SALES],
        po_amount=Decimal("100.00"),
        order_date=date.today(),
    )
    with pytest.raises(InvalidTransition):
        enquiry_services.mark_lost(
            enquiry=quoted, actor=roles[Role.SALES], lost_reason=reference_data["lost_reason"]
        )


@pytest.mark.django_db
def test_dashboard_counts_match_the_won_and_lost_lists(roles, client_for, reference_data, prices):
    """The dashboard's conversion rate is won / (won + lost) — over decided
    enquiries, not over total, so still-open work is not counted as a loss."""
    from datetime import timedelta

    sales = roles[Role.SALES]

    def closed_enquiry(name: str, win: bool):
        enquiry = enquiry_services.create_enquiry(
            actor=sales,
            customer=enquiry_services.get_or_create_customer(
                actor=sales, data={"name": name, "city": "Pune"}
            ),
            source=reference_data["source"],
            requirement=name,
        )
        enquiry_services.classify_enquiry(
            enquiry=enquiry,
            actor=sales,
            enquiry_type=EnquiryType.DIRECT_QUOTATION,
            segment=Segment.CHEMICALS,
        )
        enquiry.refresh_from_db()
        create_revision(
            enquiry=enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "1"}]
        )
        enquiry.refresh_from_db()
        if win:
            enquiry_services.mark_won(
                enquiry=enquiry,
                actor=sales,
                po_amount=Decimal("1000.00"),
                order_date=date.today(),
            )
        else:
            enquiry_services.mark_lost(
                enquiry=enquiry, actor=sales, lost_reason=reference_data["lost_reason"]
            )
        return enquiry

    closed_enquiry("Won One", True)
    closed_enquiry("Won Two", True)
    closed_enquiry("Lost One", False)

    today = date.today()
    response = client_for(sales).get(
        "/api/v1/dashboard/summary/",
        {"date_from": str(today - timedelta(days=1)), "date_to": str(today)},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["won"] == 2
    assert body["lost"] == 1
    assert body["quoted"] == 3
    assert body["decided"] == 3
    # 2 / (2 + 1) = 66.7%, not 2 / total.
    assert body["conversion_rate"] == 66.7
    assert body["won_value"] == "2000.00"
