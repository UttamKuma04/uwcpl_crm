"""Field-work business logic.

Every function here keeps the task status and the enquiry status in step, in
one transaction. The enquiry mirrors the task deliberately: the follow-up and
dashboard screens then read one indexed column instead of joining through
tasks on every row.
"""

from __future__ import annotations

import uuid
from datetime import date

from django.db import transaction
from django.utils import timezone

from accounts.models import Role
from core.exceptions import BusinessRuleViolation
from enquiries.models import Enquiry, EnquiryStatus
from enquiries.state import transition
from fieldwork.models import SiteReport, SiteTask, TaskStatus
from fieldwork.state import transition_task
from notifications.services import queue_notification


@transaction.atomic
def assign_site_visit(
    *,
    enquiry: Enquiry,
    actor,
    technician,
    due_date: date | None = None,
    instructions: str = "",
) -> SiteTask:

    if technician.role != Role.TECHNICIAN:
        raise BusinessRuleViolation(
            f"{technician.full_name} is {technician.get_role_display()}, not a Technician.",
            fields={"assigned_to_id": ["Must be a user with the TECHNICIAN role."]},
        )
    if due_date and due_date < timezone.localdate():
        raise BusinessRuleViolation(
            "A site visit cannot be due in the past.",
            fields={"due_date": ["Must be today or later."]},
        )

    task = SiteTask.objects.create(
        enquiry=enquiry,
        assigned_to=technician,
        assigned_by=actor,
        status=TaskStatus.ASSIGNED,
        due_date=due_date,
        instructions=instructions,
        created_by=actor,
    )
    # The task's own first audit row, so "actor + timestamp on every status
    # change" holds for the initial state too, not just for later moves.
    task.events.create(
        from_status="",
        to_status=TaskStatus.ASSIGNED,
        actor=actor,
        comment=f"Assigned to {technician.full_name}",
    )

    transition(
        enquiry,
        to=EnquiryStatus.VISIT_ASSIGNED,
        actor=actor,
        comment=f"Site visit assigned to {technician.full_name}",
    )

    queue_notification(
        recipient=technician,
        subject=f"New site visit: {enquiry.code}",
        body=(
            f"{actor.full_name} assigned you a site visit for {enquiry.customer.name} "
            f"({enquiry.code}). Due: {due_date or 'not set'}."
        ),
        payload={"enquiry_code": enquiry.code, "task_id": task.pk, "kind": "task_assigned"},
    )
    return task


@transaction.atomic
def start_task(*, task: SiteTask, actor) -> SiteTask:
    """Assigned -> In Progress. The technician has arrived on site."""
    transition_task(task, to=TaskStatus.IN_PROGRESS, actor=actor, started_at=timezone.now())
    transition(
        task.enquiry,
        to=EnquiryStatus.IN_PROGRESS,
        actor=actor,
        comment="Site visit started",
    )
    return task


@transaction.atomic
def create_site_report(*, task: SiteTask, actor, client_uuid: uuid.UUID, **fields) -> SiteReport:

    existing = SiteReport.objects.filter(client_uuid=client_uuid).first()
    if existing is not None:
        return existing

    if task.status not in (TaskStatus.IN_PROGRESS, TaskStatus.REJECTED):
        raise BusinessRuleViolation(
            f"A report can only be filed while the task is in progress or rejected "
            f"(this one is {task.status})."
        )

    last_attempt = task.reports.order_by("-attempt").values_list("attempt", flat=True).first()
    return SiteReport.objects.create(
        task=task,
        client_uuid=client_uuid,
        attempt=(last_attempt or 0) + 1,
        created_by=actor,
        **fields,
    )


@transaction.atomic
def submit_report(*, report: SiteReport, actor) -> SiteReport:
    """Hand the report to the team leader for review."""
    now = timezone.now()
    report.submitted_at = now
    report.save(update_fields=["submitted_at", "updated_at"])

    transition_task(report.task, to=TaskStatus.SUBMITTED, actor=actor, submitted_at=now)
    transition(
        report.task.enquiry,
        to=EnquiryStatus.SUBMITTED,
        actor=actor,
        comment=f"Site report submitted (attempt {report.attempt})",
    )

    enquiry = report.task.enquiry
    if enquiry.assigned_tl_id:
        queue_notification(
            recipient=enquiry.assigned_tl,
            subject=f"Site report ready for review: {enquiry.code}",
            body=f"{actor.full_name} submitted the site report for {enquiry.code}.",
            payload={"enquiry_code": enquiry.code, "report_id": report.pk, "kind": "report_ready"},
        )
    return report


@transaction.atomic
def review_report(*, report: SiteReport, actor, approve: bool, comment: str = "") -> SiteReport:
    """Approve or reject a submitted report.

    Rejection requires a comment: the technician has to know what to correct,
    and an empty rejection is the one thing that makes the resubmit loop
    useless.
    """
    if not approve and not comment.strip():
        raise BusinessRuleViolation(
            "Rejecting a report requires a comment explaining what to correct.",
            fields={"comment": ["Required when rejecting."]},
        )

    report.review_comment = comment
    report.reviewed_by = actor
    report.reviewed_at = timezone.now()
    report.save(update_fields=["review_comment", "reviewed_by", "reviewed_at", "updated_at"])

    task_target = TaskStatus.APPROVED if approve else TaskStatus.REJECTED
    enquiry_target = EnquiryStatus.APPROVED if approve else EnquiryStatus.REJECTED
    verb = "Approved" if approve else "Rejected"

    transition_task(report.task, to=task_target, actor=actor, comment=comment)
    transition(
        report.task.enquiry,
        to=enquiry_target,
        actor=actor,
        comment=f"{verb} site report (attempt {report.attempt}){': ' + comment if comment else ''}",
    )

    queue_notification(
        recipient=report.task.assigned_to,
        subject=f"Site report {verb.lower()}: {report.task.enquiry.code}",
        body=comment or f"Your site report was {verb.lower()}.",
        payload={
            "enquiry_code": report.task.enquiry.code,
            "report_id": report.pk,
            "kind": "report_reviewed",
        },
    )
    return report
