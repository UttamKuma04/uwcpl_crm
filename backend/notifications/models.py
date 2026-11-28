"""The notification outbox.

A row is written in the *same transaction* as the business change that caused
it, and a Celery worker delivers it afterwards. Calling an email API inline
would mean a message sent for an assignment that then rolled back — or an
assignment that succeeded with its notification lost because the provider
timed out.

Keeping `status`, `attempts` and `sent_at` on the row means a failed delivery
is retryable and visible, rather than gone.
"""

from django.conf import settings
from django.db import models

from core.models import TimeStampedModel


class NotificationChannel(models.TextChoices):
    EMAIL = "EMAIL", "Email"
    CONSOLE = "CONSOLE", "Console"
    # Swapping in the WhatsApp Business API is one backend class; the
    # architecture is the point, not the vendor.
    WHATSAPP = "WHATSAPP", "WhatsApp"


class NotificationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    SENT = "SENT", "Sent"
    FAILED = "FAILED", "Failed"


class Notification(TimeStampedModel):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    channel = models.CharField(
        max_length=20, choices=NotificationChannel.choices, default=NotificationChannel.EMAIL
    )
    subject = models.CharField(max_length=200)
    body = models.TextField()
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20, choices=NotificationStatus.choices, default=NotificationStatus.PENDING
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notification"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="notification_status_idx"),
            models.Index(fields=["recipient", "-created_at"], name="notification_user_idx"),
        ]

    def __str__(self) -> str:
        return f"[{self.status}] {self.subject} -> {self.recipient_id}"
