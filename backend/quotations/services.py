"""Quotation business logic.

Money is Decimal everywhere. A float-based total that lands on 124999.99999 in
a demo is avoidable, and GST percentages make binary floating point visibly
wrong very quickly.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import DecimalField, F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from catalog.models import PriceMaster
from core.exceptions import BusinessRuleViolation
from enquiries.models import Enquiry, EnquiryStatus
from enquiries.state import transition
from quotations.models import Quotation, QuotationItem, QuotationStatus

PAISE = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    """Round half-up to paise. Banker's rounding on invoices surprises people."""
    return Decimal(value).quantize(PAISE, rounding=ROUND_HALF_UP)


def recompute_totals(quotation: Quotation) -> Quotation:
    """Aggregate the lines in one query and write the totals onto the quotation.

    GST is summed per line from each line's own snapshotted rate, because a
    single quotation legitimately mixes 5% and 18% items — one blended rate
    applied to the subtotal would be wrong.
    """
    agg = quotation.items.aggregate(
        subtotal=Coalesce(Sum("line_total"), Decimal("0.00")),
        tax_total=Coalesce(
            Sum(
                F("line_total") * F("gst_rate") / Decimal("100"),
                output_field=DecimalField(max_digits=18, decimal_places=4),
            ),
            Decimal("0.00"),
        ),
    )
    quotation.subtotal = _money(agg["subtotal"])
    quotation.tax_total = _money(agg["tax_total"])
    quotation.grand_total = _money(quotation.subtotal + quotation.tax_total)
    quotation.save(update_fields=["subtotal", "tax_total", "grand_total", "updated_at"])
    return quotation


@transaction.atomic
def create_revision(
    *,
    enquiry: Enquiry,
    actor,
    items: list[dict],
    valid_until: date | None = None,
    terms: str = "",
) -> Quotation:
    """Create the next version of an enquiry's quotation.

    `select_for_update` locks the enquiry row, so two Sales users clicking
    "Revise" at the same moment cannot both mint V2 — the second waits, reads
    the committed V2 and is told the cap is reached (or mints V3).
    """
    if not items:
        raise BusinessRuleViolation(
            "A quotation needs at least one line item.",
            fields={"items": ["Add at least one line."]},
        )

    locked = Enquiry.objects.select_for_update().get(pk=enquiry.pk)

    current = locked.quotations.order_by("-version").first()
    version = 1 if current is None else current.version + 1
    if version > settings.QUOTATION_MAX_VERSION:
        raise BusinessRuleViolation(
            f"Maximum {settings.QUOTATION_MAX_VERSION} quotation versions per enquiry "
            f"(V{settings.QUOTATION_MAX_VERSION} already exists)."
        )

    quotation = Quotation.objects.create(
        enquiry=locked,
        version=version,
        status=QuotationStatus.DRAFT,
        valid_until=valid_until,
        terms=terms,
        created_by=actor,
    )

    # One query for every referenced price, not one per line.
    codes = [row["item_code"] for row in items]
    prices = {
        price.item_code: price
        for price in PriceMaster.objects.filter(item_code__in=codes, is_active=True)
    }
    missing = sorted(set(codes) - set(prices))
    if missing:
        raise BusinessRuleViolation(
            f"Unknown or inactive Price Master items: {', '.join(missing)}",
            fields={"items": [f"Unknown item codes: {', '.join(missing)}"]},
        )

    lines = []
    for row in items:
        price = prices[row["item_code"]]
        qty = Decimal(str(row["qty"]))
        discount = Decimal(str(row.get("discount_pct", 0) or 0))
        effective_unit = price.unit_price * (Decimal("1") - discount / Decimal("100"))
        lines.append(
            QuotationItem(
                quotation=quotation,
                price_master=price,  # traceability only
                item_code=price.item_code,  # snapshot from here down
                description=price.description,
                uom=price.uom,
                unit_price=price.unit_price,
                gst_rate=price.gst_rate,
                qty=qty,
                discount_pct=discount,
                line_total=_money(effective_unit * qty),
            )
        )
    QuotationItem.objects.bulk_create(lines)

    if current is not None:
        # .update() rather than save(): a superseded version must not have its
        # totals or lines touched, only its status.
        Quotation.objects.filter(pk=current.pk).update(
            status=QuotationStatus.SUPERSEDED, updated_at=timezone.now()
        )

    recompute_totals(quotation)

    transition(
        locked,
        to=EnquiryStatus.QUOTED,
        actor=actor,
        comment=f"Quotation V{version} created — {quotation.grand_total}",
    )
    return quotation


@transaction.atomic
def send_quotation(*, quotation: Quotation, actor) -> Quotation:
    """Mark a quotation SENT, after which it is immutable.

    Enforced here, in the service layer, rather than left to the UI: the rule
    is "a quotation the customer has seen never changes", and only a revision
    (a new row) can supersede it.
    """
    locked = Quotation.objects.select_for_update().get(pk=quotation.pk)
    if locked.status == QuotationStatus.SENT:
        return locked
    if locked.status == QuotationStatus.SUPERSEDED:
        raise BusinessRuleViolation("A superseded quotation cannot be sent.")

    locked.status = QuotationStatus.SENT
    locked.sent_at = timezone.now()
    locked.save(update_fields=["status", "sent_at", "updated_at"])

    locked.enquiry.events.create(
        from_status=locked.enquiry.status,
        to_status=locked.enquiry.status,
        actor=actor,
        comment=f"Quotation V{locked.version} sent to customer",
    )
    return locked
