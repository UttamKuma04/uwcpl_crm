"""The routing table.

The brief's wording is a design instruction: routing rules must be easy to
change, stored in the database, not hard-coded in many places. So a rule is a
match pattern plus a target, and `NULL plant_type` means "matches anything",
which is what gives the table a fallback row.

Reassigning STP from Rajesh to Suresh is one UPDATE — or two clicks in the
Django admin. No deployment.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import Role
from catalog.models import PlantType, Segment
from core.models import TimeStampedModel


class RoutingRule(TimeStampedModel):
    segment = models.CharField(max_length=20, choices=Segment.choices)
    plant_type = models.ForeignKey(
        PlantType,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="routing_rules",
        help_text="Leave empty to match any plant type (the segment-level fallback).",
    )
    assign_to_role = models.CharField(max_length=20, choices=Role.choices)
    assign_to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="routing_rules",
        help_text="Optional. Routes to a named person rather than just a role.",
    )
    priority = models.IntegerField(
        default=100, help_text="Higher wins when two rules are equally specific."
    )
    is_active = models.BooleanField(default=True)
    # A rule change can be scheduled rather than applied the moment it is saved.
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "routing_rule"
        ordering = ["segment", "-priority", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["segment", "plant_type", "assign_to_role"],
                name="routing_rule_unique_target",
            ),
        ]
        indexes = [
            models.Index(fields=["segment", "is_active"], name="routing_segment_active_idx"),
        ]

    def __str__(self) -> str:
        scope = f"{self.segment}/{self.plant_type.code if self.plant_type else 'ANY'}"
        target = self.assign_to_user.full_name if self.assign_to_user else self.assign_to_role
        return f"{scope} -> {target} (p{self.priority})"

    def clean(self) -> None:
        if self.assign_to_user and self.assign_to_user.role != self.assign_to_role:
            raise ValidationError(
                {
                    "assign_to_user": (
                        f"{self.assign_to_user.full_name} has role "
                        f"{self.assign_to_user.role}, which does not match "
                        f"assign_to_role={self.assign_to_role}."
                    )
                }
            )
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValidationError({"valid_to": "valid_to cannot be before valid_from."})
