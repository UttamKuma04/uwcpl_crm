"""The enquiry spine.

`enquiry` is the only table whose status drives the workflow, so the status
column is deliberately narrow: twelve values, one transition table
(enquiries/state.py), one function allowed to change it.
"""

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models

from catalog.models import LostReason, PlantType, Segment, SourceChannel
from core.models import ActorStampedModel, TimeStampedModel


class EnquiryStatus(models.TextChoices):
    NEW = "NEW", "New"
    CLASSIFIED = "CLASSIFIED", "Classified"
    ROUTED = "ROUTED", "Routed"
    TL_ASSIGNED = "TL_ASSIGNED", "Team Leader Assigned"
    VISIT_ASSIGNED = "VISIT_ASSIGNED", "Visit Assigned"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    SUBMITTED = "SUBMITTED", "Report Submitted"
    APPROVED = "APPROVED", "Report Approved"
    REJECTED = "REJECTED", "Report Rejected"
    QUOTED = "QUOTED", "Quoted"
    WON = "WON", "Won"
    LOST = "LOST", "Lost"


# Terminal states. Used by the follow-up partial index and by the ageing query:
# a decided enquiry never needs chasing again.
CLOSED_STATUSES = (EnquiryStatus.WON, EnquiryStatus.LOST)
OPEN_STATUSES = tuple(s for s in EnquiryStatus.values if s not in CLOSED_STATUSES)


class EnquiryType(models.TextChoices):
    DIRECT_QUOTATION = "DIRECT_QUOTATION", "Direct Quotation"
    SITE_VISIT = "SITE_VISIT", "Site Visit"


class Customer(ActorStampedModel):
    """Separate from enquiry so one customer can hold many enquiries, and so the
    same contact is not retyped (and mistyped) on every new enquiry."""

    name = models.CharField(max_length=160)
    contact_person = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)

    class Meta:
        db_table = "customer"
        ordering = ["name"]
        indexes = [
            # A leading-wildcard ILIKE '%sharma%' cannot use a B-tree index at
            # all; a GIN trigram index makes exactly that query indexed.
            GinIndex(
                fields=["name"],
                name="customer_name_trgm_idx",
                opclasses=["gin_trgm_ops"],
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Enquiry(ActorStampedModel):
    code = models.CharField(
        max_length=20,
        unique=True,
        help_text="ENQ-<year>-<sequence>, e.g. ENQ-2026-0001",
    )
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="enquiries")
    source = models.ForeignKey(SourceChannel, on_delete=models.PROTECT, related_name="enquiries")
    requirement = models.TextField()

    # Set by classification, not by creation.
    enquiry_type = models.CharField(max_length=20, choices=EnquiryType.choices, blank=True)
    segment = models.CharField(max_length=20, choices=Segment.choices, blank=True)
    plant_type = models.ForeignKey(
        PlantType, null=True, blank=True, on_delete=models.PROTECT, related_name="enquiries"
    )

    status = models.CharField(
        max_length=20, choices=EnquiryStatus.choices, default=EnquiryStatus.NEW
    )
    is_critical = models.BooleanField(
        default=False, help_text="Critical enquiries are swept for 30-minute escalation."
    )

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_enquiries",
        help_text="The Sales user accountable for this enquiry.",
    )
    assigned_tl = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tl_enquiries",
    )

    next_follow_up_date = models.DateField(null=True, blank=True)
    escalated_at = models.DateTimeField(null=True, blank=True)

    # Won
    po_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    order_date = models.DateField(null=True, blank=True)
    # Lost
    lost_reason = models.ForeignKey(
        LostReason, null=True, blank=True, on_delete=models.PROTECT, related_name="enquiries"
    )
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "enquiry"
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "enquiries"
        constraints = [
            # The database itself refuses a Won enquiry with no PO, so no code
            # path — not a view, a shell, or a management command — can create one.
            models.CheckConstraint(
                condition=~models.Q(status=EnquiryStatus.WON)
                | (models.Q(po_amount__isnull=False) & models.Q(order_date__isnull=False)),
                name="enquiry_won_needs_po",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=EnquiryStatus.LOST)
                | models.Q(lost_reason__isnull=False),
                name="enquiry_lost_needs_reason",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="enquiry_status_created_idx"),
            models.Index(fields=["owner", "status"], name="enquiry_owner_status_idx"),
            # Partial: only rows that can actually appear on the follow-up screen.
            models.Index(
                fields=["next_follow_up_date"],
                name="enquiry_followup_due_idx",
                condition=~models.Q(status__in=CLOSED_STATUSES),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.customer_id and self.customer.name}"

    @property
    def is_open(self) -> bool:
        return self.status not in CLOSED_STATUSES


class EnquiryCounter(models.Model):
    """One row per year, holding the last sequence number issued.

    This table exists so that generating an Enquiry ID is a single atomic SQL
    statement instead of a read followed by a write. See
    enquiries/services.next_enquiry_code.
    """

    year = models.PositiveIntegerField(primary_key=True)
    last_value = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "enquiry_counter"

    def __str__(self) -> str:
        return f"{self.year}: {self.last_value}"


class EnquiryEvent(TimeStampedModel):
    """Append-only audit trail. The API exposes no update or delete path.

    This is what makes "a timestamp and user for every status change"
    structural rather than remembered: the only function that writes `status`
    also writes one of these, in the same transaction.
    """

    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Null only for system actions such as the escalation sweep.",
    )
    comment = models.TextField(blank=True)

    class Meta:
        db_table = "enquiry_event"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["enquiry", "-created_at"], name="event_enquiry_time_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.enquiry_id}: {self.from_status or '-'} -> {self.to_status}"
