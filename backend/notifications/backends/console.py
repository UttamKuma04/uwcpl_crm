"""Development backend: log it and move on.

The brief accepts a mock, and a console backend keeps the demo self-contained —
no SMTP credentials in a repo someone else will clone.
"""

import logging

from notifications.backends.base import NotificationBackend
from notifications.models import Notification

logger = logging.getLogger("notifications")


class ConsoleBackend(NotificationBackend):
    def send(self, notification: Notification) -> None:
        logger.info(
            "NOTIFICATION -> %s | %s | %s",
            notification.recipient.email,
            notification.subject,
            notification.body.replace("\n", " "),
        )
