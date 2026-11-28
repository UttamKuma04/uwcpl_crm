"""Reference data.

Every dropdown in the UI is a table, not a hard-coded choice list, so adding a
tenth source channel is a row insert in the admin rather than a migration plus
a deploy. `code` is the stable key referenced by seed data and routing rules;
`label` is what the user reads and is free to change.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from core.models import TimeStampedModel


class Segment(models.TextChoices):
    """Business lines. Lives here, with the other reference data, because both
    `enquiry` and `routing_rule` depend on it and neither should depend on the
    other."""

    PLANTS = "PLANTS", "Plants"
    CHEMICALS = "CHEMICALS", "Chemicals"
    SPARES_SERVICES = "SPARES_SERVICES", "Spares & Services"


class LookupModel(TimeStampedModel):
    code = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=80)
    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["label"]

    def __str__(self) -> str:
        return self.label


class SourceChannel(LookupModel):
    """The nine enquiry sources: Email, WhatsApp, Phone, IndiaMART, ..."""

    sort_order = models.PositiveSmallIntegerField(default=100)

    class Meta(LookupModel.Meta):
        db_table = "source_channel"
        ordering = ["sort_order", "label"]


class PlantType(LookupModel):
    """STP, ETP, DM, RO, SOFTENER, WTP."""

    class Meta(LookupModel.Meta):
        db_table = "plant_type"


class LostReason(LookupModel):
    """Why an enquiry was lost. A table, not free text, so the Lost list stays
    reportable."""

    class Meta(LookupModel.Meta):
        db_table = "lost_reason"


class PriceMaster(TimeStampedModel):
    """The price list quotations are built from.

    Readable by every role through the API, writable only by Admin through the
    Django admin. Every price change writes a price_history row (see signals).
    """

    item_code = models.CharField(max_length=40, unique=True)
    description = models.CharField(max_length=200)
    uom = models.CharField(max_length=20, help_text="Unit of measure, e.g. NOS, KG, LTR, LOT")
    unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("18.00"))
    category = models.CharField(max_length=60, blank=True)
    is_active = models.BooleanField(default=True)
    effective_from = models.DateField()
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        db_table = "price_master"
        ordering = ["item_code"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(gst_rate__gte=0) & models.Q(gst_rate__lte=100),
                name="price_master_gst_range",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0),
                name="price_master_price_nonneg",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_code} — {self.description}"


class PriceHistory(models.Model):
    """Append-only. There is no API path that updates or deletes these rows.

    "Who changed this price, and when" is the question the Admin-only rule is
    really protecting, so the answer has to be recorded rather than inferred.
    """

    price_master = models.ForeignKey(PriceMaster, on_delete=models.CASCADE, related_name="history")
    old_price = models.DecimalField(max_digits=14, decimal_places=2)
    new_price = models.DecimalField(max_digits=14, decimal_places=2)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "price_history"
        ordering = ["-changed_at"]
        indexes = [
            models.Index(fields=["price_master", "-changed_at"], name="price_history_item_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.price_master.item_code}: {self.old_price} -> {self.new_price}"
