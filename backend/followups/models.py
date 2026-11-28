"""Follow-up log.

`follow_up` is the append-only history of remarks; `enquiry.next_follow_up_date`
is the denormalised current value. The duplication is deliberate: "pending
follow-ups for today" becomes an indexed single-column filter instead of a
correlated subquery over the log, and that query runs on every login.
"""

from django.conf import settings
from django.db import models

from enquiries.models import Enquiry


class FollowUp(models.Model):
    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name="followups")
    remark = models.TextField()
    next_follow_up_date = models.DateField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "follow_up"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["enquiry", "-created_at"], name="followup_enquiry_time_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.enquiry_id} @ {self.created_at:%Y-%m-%d} -> {self.next_follow_up_date}"
