"""Site visits: assignment, the five task statuses, review and resubmission.

Covers the two must-haves the other tests do not reach — task assignment with
an actor and timestamp on every status change, and site-report review with
approve/reject — plus the idempotency the Part 2 sync depends on.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Role
from catalog.models import Segment
from core.exceptions import BusinessRuleViolation
from enquiries import services as enquiry_services
from enquiries.models import EnquiryStatus, EnquiryType
from fieldwork import services as fieldwork_services
from fieldwork.models import SiteReport, TaskStatus
from notifications.models import Notification


@pytest.fixture
def tl_assigned_enquiry(roles, reference_data):
    """A Plants/STP enquiry routed and assigned to its team leader."""
    sales, dm = roles[Role.SALES], roles[Role.DESIGN_MANAGER]
    enquiry = enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Fieldwork Ltd", "city": "Surat"}
        ),
        source=reference_data["source"],
        requirement="STP 50 KLD, tight site",
    )
    enquiry_services.classify_enquiry(
        enquiry=enquiry,
        actor=sales,
        enquiry_type=EnquiryType.SITE_VISIT,
        segment=Segment.PLANTS,
        plant_type=reference_data["stp"],
    )
    enquiry.refresh_from_db()
    enquiry_services.assign_team_leader(enquiry=enquiry, actor=dm)
    enquiry.refresh_from_db()
    return enquiry


@pytest.fixture
def submitted_report(tl_assigned_enquiry, roles):
    tech = roles[Role.TECHNICIAN]
    task = fieldwork_services.assign_site_visit(
        enquiry=tl_assigned_enquiry,
        actor=tl_assigned_enquiry.assigned_tl,
        technician=tech,
        due_date=timezone.localdate() + timedelta(days=1),
    )
    fieldwork_services.start_task(task=task, actor=tech)
    report = fieldwork_services.create_site_report(
        task=task,
        actor=tech,
        client_uuid=uuid.uuid4(),
        height=Decimal("3.00"),
        width=Decimal("10.00"),
        unit="M",
        erection_location="North yard",
    )
    fieldwork_services.submit_report(report=report, actor=tech)
    return report


@pytest.mark.django_db
def test_assignment_records_actor_and_timestamp_on_every_status_change(tl_assigned_enquiry, roles):
    tech = roles[Role.TECHNICIAN]
    tl = tl_assigned_enquiry.assigned_tl

    task = fieldwork_services.assign_site_visit(
        enquiry=tl_assigned_enquiry, actor=tl, technician=tech
    )
    fieldwork_services.start_task(task=task, actor=tech)

    events = list(task.events.order_by("created_at"))
    assert [event.to_status for event in events] == [
        TaskStatus.ASSIGNED,
        TaskStatus.IN_PROGRESS,
    ]
    for event in events:
        assert event.actor is not None
        assert event.created_at is not None
    assert events[0].actor_id == tl.pk
    assert events[1].actor_id == tech.pk

    task.refresh_from_db()
    assert task.started_at is not None
    tl_assigned_enquiry.refresh_from_db()
    assert tl_assigned_enquiry.status == EnquiryStatus.IN_PROGRESS


@pytest.mark.django_db
def test_assigning_to_a_non_technician_is_refused(tl_assigned_enquiry, roles):
    with pytest.raises(BusinessRuleViolation):
        fieldwork_services.assign_site_visit(
            enquiry=tl_assigned_enquiry,
            actor=tl_assigned_enquiry.assigned_tl,
            technician=roles[Role.ACCOUNTS],
        )


@pytest.mark.django_db
def test_assignment_writes_a_notification_in_the_same_transaction(tl_assigned_enquiry, roles):
    """The outbox pattern: the row exists because the assignment committed, not
    because an email provider happened to answer."""
    tech = roles[Role.TECHNICIAN]
    fieldwork_services.assign_site_visit(
        enquiry=tl_assigned_enquiry, actor=tl_assigned_enquiry.assigned_tl, technician=tech
    )
    notification = Notification.objects.filter(recipient=tech).first()
    assert notification is not None
    assert tl_assigned_enquiry.code in notification.subject
    assert notification.payload["kind"] == "task_assigned"


@pytest.mark.django_db
def test_team_leader_approves_a_submitted_report(submitted_report, roles):
    tl = submitted_report.task.enquiry.assigned_tl
    assert submitted_report.task.status == TaskStatus.SUBMITTED

    fieldwork_services.review_report(
        report=submitted_report, actor=tl, approve=True, comment="Looks right"
    )

    submitted_report.refresh_from_db()
    submitted_report.task.refresh_from_db()
    enquiry = submitted_report.task.enquiry
    enquiry.refresh_from_db()

    assert submitted_report.task.status == TaskStatus.APPROVED
    assert enquiry.status == EnquiryStatus.APPROVED
    assert submitted_report.reviewed_by_id == tl.pk
    assert submitted_report.reviewed_at is not None


@pytest.mark.django_db
def test_rejection_requires_a_comment(submitted_report):
    tl = submitted_report.task.enquiry.assigned_tl
    with pytest.raises(BusinessRuleViolation) as exc:
        fieldwork_services.review_report(report=submitted_report, actor=tl, approve=False)
    assert "comment" in str(exc.value).lower()

    submitted_report.task.refresh_from_db()
    assert submitted_report.task.status == TaskStatus.SUBMITTED


@pytest.mark.django_db
def test_rejected_report_is_corrected_and_resubmitted_as_a_new_attempt(submitted_report, roles):
    """The brief's resubmission loop. The first attempt's values are kept, not
    overwritten — "what did the technician originally report?" stays answerable.
    """
    tl = submitted_report.task.enquiry.assigned_tl
    tech = roles[Role.TECHNICIAN]

    fieldwork_services.review_report(
        report=submitted_report, actor=tl, approve=False, comment="Width is wrong, re-measure"
    )
    submitted_report.task.refresh_from_db()
    assert submitted_report.task.status == TaskStatus.REJECTED
    submitted_report.task.enquiry.refresh_from_db()
    assert submitted_report.task.enquiry.status == EnquiryStatus.REJECTED

    second = fieldwork_services.create_site_report(
        task=submitted_report.task,
        actor=tech,
        client_uuid=uuid.uuid4(),
        height=Decimal("3.00"),
        width=Decimal("11.50"),
        unit="M",
    )
    assert second.attempt == 2
    fieldwork_services.submit_report(report=second, actor=tech)

    submitted_report.refresh_from_db()
    assert submitted_report.attempt == 1
    assert submitted_report.width == Decimal("10.00")  # untouched
    assert submitted_report.review_comment == "Width is wrong, re-measure"
    assert SiteReport.objects.filter(task=submitted_report.task).count() == 2


@pytest.mark.django_db
def test_rejection_comment_is_returned_to_the_technician(submitted_report, roles, client_for):
    """Part 2 reads this field so the technician knows what to correct."""
    tl = submitted_report.task.enquiry.assigned_tl
    fieldwork_services.review_report(
        report=submitted_report, actor=tl, approve=False, comment="Re-measure the width"
    )

    response = client_for(roles[Role.TECHNICIAN]).get(
        f"/api/v1/site-reports/{submitted_report.pk}/"
    )
    assert response.status_code == 200
    assert response.json()["review_comment"] == "Re-measure the width"


@pytest.mark.django_db
def test_resending_the_same_client_uuid_does_not_duplicate_the_report(tl_assigned_enquiry, roles):
    """The Part 2 sync guarantee: a retry over a flaky network is a no-op."""
    tech = roles[Role.TECHNICIAN]
    task = fieldwork_services.assign_site_visit(
        enquiry=tl_assigned_enquiry, actor=tl_assigned_enquiry.assigned_tl, technician=tech
    )
    fieldwork_services.start_task(task=task, actor=tech)

    client_uuid = uuid.uuid4()
    fields = {"height": Decimal("2.00"), "width": Decimal("4.00"), "unit": "M"}
    first = fieldwork_services.create_site_report(
        task=task, actor=tech, client_uuid=client_uuid, **fields
    )
    again = fieldwork_services.create_site_report(
        task=task, actor=tech, client_uuid=client_uuid, **fields
    )

    assert first.pk == again.pk
    assert SiteReport.objects.filter(task=task).count() == 1


@pytest.mark.django_db
def test_idempotency_key_replays_the_stored_response(tl_assigned_enquiry, roles, client_for):
    """Two identical POSTs with one Idempotency-Key create one task."""
    from fieldwork.models import SiteTask

    client = client_for(tl_assigned_enquiry.assigned_tl)
    key = str(uuid.uuid4())
    body = {"enquiry_id": tl_assigned_enquiry.pk, "assigned_to_id": roles[Role.TECHNICIAN].pk}

    first = client.post("/api/v1/tasks/", body, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert first.status_code == 201

    second = client.post("/api/v1/tasks/", body, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert second.status_code == 201
    assert second["Idempotent-Replay"] == "true"
    assert second.json()["id"] == first.json()["id"]
    assert SiteTask.objects.filter(enquiry=tl_assigned_enquiry).count() == 1


@pytest.mark.django_db(transaction=True)
def test_database_refuses_a_non_positive_height(submitted_report):
    """Serializer validation is the gate; the CHECK constraint is the last line
    of defence behind it."""
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteReport.objects.filter(pk=submitted_report.pk).update(height=Decimal("0.00"))


@pytest.mark.django_db
def test_technician_cannot_see_another_technicians_task(tl_assigned_enquiry, roles, client_for):
    from tests.factories import UserFactory

    tech = roles[Role.TECHNICIAN]
    other = UserFactory(email="tech2@test", full_name="Other Tech", role=Role.TECHNICIAN)
    task = fieldwork_services.assign_site_visit(
        enquiry=tl_assigned_enquiry, actor=tl_assigned_enquiry.assigned_tl, technician=tech
    )

    assert client_for(tech).get(f"/api/v1/tasks/{task.pk}/").status_code == 200
    # Allowed to call the endpoint, but the row is not in their queryset.
    assert client_for(other).get(f"/api/v1/tasks/{task.pk}/").status_code == 404


@pytest.mark.django_db
def test_escalation_sweep_is_idempotent(roles, reference_data, settings):
    """The sweep can run every minute forever without escalating twice."""
    from enquiries.models import Enquiry
    from enquiries.tasks import escalate_stale_critical_enquiries

    settings.ESCALATION_MINUTES = 30
    sales = roles[Role.SALES]
    enquiry = enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Escalation Ltd", "city": "Pune"}
        ),
        source=reference_data["source"],
        requirement="Urgent",
        is_critical=True,
    )
    Enquiry.objects.filter(pk=enquiry.pk).update(created_at=timezone.now() - timedelta(minutes=45))

    assert escalate_stale_critical_enquiries() == 1
    enquiry.refresh_from_db()
    assert enquiry.escalated_at is not None
    # escalated_at__isnull=True filters it out of the next sweep.
    assert escalate_stale_critical_enquiries() == 0
