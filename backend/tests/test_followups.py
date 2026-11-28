"""Test 7 — a follow-up remark sets the next date, atomically.

The brief states these as one requirement, so they have to be one transaction:
a remark saved without its next date leaves an enquiry that silently falls off
the follow-up list, which is the exact failure the feature exists to prevent.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from accounts.models import Role
from core.exceptions import BusinessRuleViolation
from enquiries import services as enquiry_services
from enquiries.models import Enquiry
from followups.models import FollowUp
from followups.services import bucket_counts, due_followups, log_followup
from tests.factories import EnquiryFactory


@pytest.fixture
def enquiry(roles, reference_data):
    sales = roles[Role.SALES]
    return enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Follow Up Ltd", "city": "Nashik"}
        ),
        source=reference_data["source"],
        requirement="Needs chasing",
    )


@pytest.mark.django_db
def test_remark_and_next_date_are_written_together(enquiry, roles, tomorrow):
    assert enquiry.next_follow_up_date is None

    followup = log_followup(
        enquiry=enquiry,
        actor=roles[Role.SALES],
        remark="Called, sending drawings",
        next_date=tomorrow,
    )

    enquiry.refresh_from_db()
    assert followup.remark == "Called, sending drawings"
    assert followup.next_follow_up_date == tomorrow
    # The denormalised column on the enquiry is what the due list filters on.
    assert enquiry.next_follow_up_date == tomorrow


@pytest.mark.django_db
def test_a_past_next_date_is_refused_and_nothing_is_written(enquiry, roles):
    yesterday = date.today() - timedelta(days=1)
    with pytest.raises(BusinessRuleViolation):
        log_followup(enquiry=enquiry, actor=roles[Role.SALES], remark="x", next_date=yesterday)

    enquiry.refresh_from_db()
    assert FollowUp.objects.filter(enquiry=enquiry).count() == 0
    assert enquiry.next_follow_up_date is None


@pytest.mark.django_db
def test_an_empty_remark_is_refused(enquiry, roles, tomorrow):
    with pytest.raises(BusinessRuleViolation):
        log_followup(enquiry=enquiry, actor=roles[Role.SALES], remark="   ", next_date=tomorrow)
    assert FollowUp.objects.filter(enquiry=enquiry).count() == 0


@pytest.mark.django_db
def test_the_log_is_append_only(enquiry, roles):
    """Each remark is its own row, so the history of what was said survives."""
    sales = roles[Role.SALES]
    log_followup(
        enquiry=enquiry,
        actor=sales,
        remark="First call",
        next_date=date.today() + timedelta(days=2),
    )
    log_followup(
        enquiry=enquiry,
        actor=sales,
        remark="Second call",
        next_date=date.today() + timedelta(days=9),
    )

    remarks = list(
        FollowUp.objects.filter(enquiry=enquiry)
        .order_by("created_at")
        .values_list("remark", flat=True)
    )
    assert remarks == ["First call", "Second call"]
    enquiry.refresh_from_db()
    assert enquiry.next_follow_up_date == date.today() + timedelta(days=9)


@pytest.mark.django_db
def test_ageing_buckets_are_computed_by_the_database(roles, reference_data):
    """Ageing is days since created_at, bucketed in SQL so the numbers stay
    correct under pagination."""
    today = date.today()
    sales = roles[Role.SALES]
    ages = {"0-30": 5, "31-90": 45, "90+": 200}

    for age in ages.values():
        enquiry = EnquiryFactory(
            source=reference_data["source"],
            owner=sales,
            next_follow_up_date=today - timedelta(days=1),
        )
        Enquiry.objects.filter(pk=enquiry.pk).update(
            created_at=enquiry.created_at - timedelta(days=age)
        )

    rows = list(due_followups(scope_qs=Enquiry.objects.all()))
    buckets = {row.ageing_bucket for row in rows}
    assert buckets == {"0-30", "31-90", "90+"}

    counts = bucket_counts(scope_qs=Enquiry.objects.all())
    assert counts == {"0-30": 1, "31-90": 1, "90+": 1}


@pytest.mark.django_db
def test_closed_enquiries_never_appear_on_the_due_list(roles, reference_data):
    from enquiries.models import EnquiryStatus

    enquiry = EnquiryFactory(
        source=reference_data["source"],
        owner=roles[Role.SALES],
        next_follow_up_date=date.today() - timedelta(days=5),
        status=EnquiryStatus.NEW,
    )
    assert due_followups(scope_qs=Enquiry.objects.all()).count() == 1

    # LOST requires a reason — the CHECK constraint refuses the row otherwise,
    # which is itself covered by tests/test_won_lost.py.
    Enquiry.objects.filter(pk=enquiry.pk).update(
        status=EnquiryStatus.LOST, lost_reason=reference_data["lost_reason"]
    )
    assert due_followups(scope_qs=Enquiry.objects.all()).count() == 0


@pytest.mark.django_db
def test_due_list_is_scoped_to_the_caller(roles, client_for, reference_data):
    """Sales sees its own pending items, not the other Sales user's."""
    from tests.factories import UserFactory

    other = UserFactory(email="other@test", full_name="Other Sales", role=Role.SALES)
    EnquiryFactory(
        source=reference_data["source"],
        owner=other,
        next_follow_up_date=date.today() - timedelta(days=2),
    )

    response = client_for(roles[Role.SALES]).get("/api/v1/followups/due/")
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.django_db
def test_follow_up_endpoint_reports_field_errors_in_the_standard_shape(enquiry, roles, client_for):
    response = client_for(roles[Role.SALES]).post(
        f"/api/v1/enquiries/{enquiry.pk}/followups/",
        {"remark": "too late", "next_follow_up_date": str(date.today() - timedelta(days=1))},
        format="json",
    )
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"detail", "code", "fields"}
    assert "next_follow_up_date" in body["fields"]
