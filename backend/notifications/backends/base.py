"""Pluggable delivery.

One method, so adding a channel (SMS, WhatsApp Business API) is a new class and
one settings change — not a change to the code that decides *when* to notify.
"""

from abc import ABC, abstractmethod

from notifications.models import Notification


class NotificationBackend(ABC):
    @abstractmethod
    def send(self, notification: Notification) -> None:
        """Deliver, or raise. Raising marks the row FAILED and keeps the error."""
