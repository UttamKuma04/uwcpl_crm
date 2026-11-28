"""Quotations.

The subtle requirement is what "full version history retained" has to mean.

`quotation_item` **snapshots** the price; it does not reference it. If a line
only held a foreign key to price_master, an Admin editing a price next month
would retroactively rewrite every quotation ever sent — the customer would open
their PDF and see a different total from the one they were quoted. The foreign
key is still stored, for traceability, but every displayed and computed value
comes from the snapshot columns.

A revision is a new row, never an edit: UNIQUE (enquiry_id, version), capped at
V3, with the previous version marked SUPERSEDED.
"""

from decimal import Decimal

from django.db import models

from catalog.models import PriceMaster
from core.models import ActorStampedModel, TimeStampedModel
from enquiries.models import Enquiry


class QuotationStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SENT = "SENT", "Sent"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class Quotation(ActorStampedModel):
    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name="quotations")
    version = models.PositiveSmallIntegerField()
    status = models.CharField(
        max_length=20, choices=QuotationStatus.choices, default=QuotationStatus.DRAFT
    )

    # Denormalised on purpose: list screens and the dashboard must never
    # re-aggregate line items to show a total.
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    grand_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    valid_until = models.DateField(null=True, blank=True)
    terms = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    pdf_key = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "quotation"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["enquiry", "version"], name="quotation_enquiry_version"
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1) & models.Q(version__lte=3),
                name="quotation_version_range",
            ),
        ]
        indexes = [
            models.Index(fields=["enquiry", "-version"], name="quotation_enquiry_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.enquiry.code} V{self.version} ({self.status})"

    @property
    def is_editable(self) -> bool:
        return self.status == QuotationStatus.DRAFT


class QuotationItem(TimeStampedModel):
    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="items")
    # Traceability only. Never read for a price or a label.
    price_master = models.ForeignKey(
        PriceMaster,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quotation_items",
    )

    # --- snapshot columns: copied at creation, never refreshed ---
    item_code = models.CharField(max_length=40)
    description = models.CharField(max_length=200)
    uom = models.CharField(max_length=20)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2)
    # -------------------------------------------------------------

    qty = models.DecimalField(max_digits=12, decimal_places=3)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    line_total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "quotation_item"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(qty__gt=0), name="quotation_item_qty_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0), name="quotation_item_price_nonneg"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_pct__gte=0) & models.Q(discount_pct__lte=100),
                name="quotation_item_discount_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_code} x {self.qty}"
