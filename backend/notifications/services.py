"""Queue and deliver notifications."""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from notifications.models import Notification, NotificationChannel, NotificationStatus

logger = logging.getLogger(__name__)


def get_backend():
    """Resolve the configured backend. One settings line swaps the channel."""
    return import_string(settings.NOTIFICATION_BACKEND)()


def queue_notification(
    *,
    recipient,
    subject: str,
    body: str,
    payload: dict | None = None,
    channel: str = NotificationChannel.EMAIL,
) -> Notification:
    """Write the outbox row, and ask a worker to deliver it after commit.

    `transaction.on_commit` is the important line: the task is only dispatched
    once the surrounding business transaction has actually committed, so a
    worker can never pick up a row that was rolled back. The beat sweep
    (deliver_pending) is the safety net if the dispatch itself is lost.
    """
    notification = Notification.objects.create(
        recipient=recipient,
        channel=channel,
        subject=subject,
        body=body,
        payload=payload or {},
        status=NotificationStatus.PENDING,
    )

    def _dispatch() -> None:
        from notifications.tasks import deliver_notification

        try:
            deliver_notification.delay(notification.pk)
        except Exception:
            logger.warning(
                "Could not dispatch notification %s; the beat sweep will pick it up.",
                notification.pk,
            )

    transaction.on_commit(_dispatch)
    return notification


def deliver(notification: Notification) -> bool:
    """Attempt one delivery. Returns True on success."""
    backend = get_backend()
    notification.attempts += 1
    try:
        backend.send(notification)
    except Exception as exc:
        notification.status = NotificationStatus.FAILED
        notification.last_error = f"{exc.__class__.__name__}: {exc}"[:2000]
        notification.save(update_fields=["status", "attempts", "last_error", "updated_at"])
        logger.exception("Notification %s failed", notification.pk)
        return False

    notification.status = NotificationStatus.SENT
    notification.sent_at = timezone.now()
    notification.last_error = ""
    notification.save(update_fields=["status", "attempts", "sent_at", "last_error", "updated_at"])
    return True
