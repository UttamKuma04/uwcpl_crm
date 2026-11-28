"""Abstract bases.

Every table carries created_at and updated_at; every table that records an
action also carries created_by. Inheriting that from here means it cannot be
forgotten on a new model.
"""

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ActorStampedModel(TimeStampedModel):
    """A row that records who created it.

    SET_NULL rather than CASCADE: deleting a user must never delete the audit
    history of what that user did.
    """

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        abstract = True
