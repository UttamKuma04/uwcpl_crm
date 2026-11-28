"""Celery tasks for the notifications queue."""

from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction

from notifications.models import Notification, NotificationStatus
from notifications.services import deliver

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5


@shared_task(name="notifications.deliver_notification", queue="notifications")
def deliver_notification(notification_id: int) -> str:
    notification = Notification.objects.filter(pk=notification_id).first()
    if notification is None:
        return "missing"
    if notification.status == NotificationStatus.SENT:
        return "already sent"
    return "sent" if deliver(notification) else "failed"


@shared_task(name="notifications.deliver_pending", queue="notifications")
def deliver_pending(limit: int = 100) -> int:
    """Sweep the outbox.

    The safety net behind on_commit dispatch, and the retry path: if the broker
    dropped a message the row is still PENDING, and a row that FAILED against a
    temporarily unreachable provider is retried here until MAX_ATTEMPTS.

    skip_locked so several workers take disjoint rows instead of contending.
    """
    sent = 0
    with transaction.atomic():
        pending = list(
            Notification.objects.select_for_update(skip_locked=True)
            .filter(
                status__in=[NotificationStatus.PENDING, NotificationStatus.FAILED],
                attempts__lt=MAX_ATTEMPTS,
            )
            .order_by("created_at")[:limit]
        )
        for notification in pending:
            if deliver(notification):
                sent += 1
    return sent
