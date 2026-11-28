"""Background work for enquiries.

The escalation sweep is the interesting one. Two designs were possible:

1. schedule a task per enquiry with `apply_async(countdown=1800)` — simple,
   but every pending escalation is lost if the broker restarts, and cancelling
   one means revoking a task;
2. sweep every minute for overdue enquiries — stateless, survives restarts,
   and one mechanism covers any number of enquiries.

The sweep wins. Two details make it safe to run on every worker:
`select_for_update(skip_locked=True)` so concurrent workers take disjoint row
sets rather than blocking on the same ones, and `escalated_at__isnull=True`
so the task is idempotent however often it runs.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from enquiries.models import Enquiry, EnquiryEvent, EnquiryStatus
from notifications.services import queue_notification

logger = logging.getLogger(__name__)

BATCH_SIZE = 100


@shared_task(name="enquiries.escalate_stale_critical_enquiries")
def escalate_stale_critical_enquiries() -> int:
    """Flag critical enquiries untouched for ESCALATION_MINUTES. Runs every minute.

    The threshold is a settings value, not a constant, so it can be dropped to
    1 minute for the demo — nobody watches a screen for half an hour.
    """
    cutoff = timezone.now() - timedelta(minutes=settings.ESCALATION_MINUTES)
    escalated = 0

    with transaction.atomic():
        stale = list(
            Enquiry.objects.select_for_update(skip_locked=True)
            .filter(
                is_critical=True,
                escalated_at__isnull=True,
                status=EnquiryStatus.NEW,
                created_at__lt=cutoff,
            )
            .select_related("customer")[:BATCH_SIZE]
        )

        managers = list(User.objects.filter(role=Role.DESIGN_MANAGER, is_active=True))

        for enquiry in stale:
            enquiry.escalated_at = timezone.now()
            enquiry.save(update_fields=["escalated_at", "updated_at"])

            # A same-status event: nothing transitioned, but the audit trail
            # should still record that the system acted.
            EnquiryEvent.objects.create(
                enquiry=enquiry,
                from_status=enquiry.status,
                to_status=enquiry.status,
                actor=None,
                comment=(f"Auto-escalated: no action within {settings.ESCALATION_MINUTES} minutes"),
            )

            for manager in managers:
                queue_notification(
                    recipient=manager,
                    subject=f"Escalation: {enquiry.code} untouched",
                    body=(
                        f"Critical enquiry {enquiry.code} ({enquiry.customer.name}) has had "
                        f"no action for {settings.ESCALATION_MINUTES} minutes."
                    ),
                    payload={"enquiry_code": enquiry.code, "kind": "escalation"},
                )
            escalated += 1

    if escalated:
        logger.info("Escalated %s critical enquiries", escalated)
    return escalated
