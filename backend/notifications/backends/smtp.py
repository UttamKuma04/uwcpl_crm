"""Real email, same interface."""

from django.conf import settings
from django.core.mail import send_mail

from notifications.backends.base import NotificationBackend
from notifications.models import Notification


class SMTPBackend(NotificationBackend):
    def send(self, notification: Notification) -> None:
        sent = send_mail(
            subject=notification.subject,
            message=notification.body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[notification.recipient.email],
            fail_silently=False,
        )
        if sent != 1:
            raise RuntimeError("SMTP backend reported no message sent")
