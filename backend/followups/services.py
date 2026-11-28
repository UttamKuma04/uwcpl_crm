"""Follow-up logic and the ageing query."""

from __future__ import annotations

from datetime import date

from django.db import transaction
from django.db.models import (
    Case,
    CharField,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    QuerySet,
    Value,
    When,
)
from django.db.models.functions import ExtractDay, Now
from django.utils import timezone

from core.exceptions import BusinessRuleViolation
from enquiries.models import CLOSED_STATUSES, Enquiry
from followups.models import FollowUp

# Ageing is days since enquiry.created_at. Stated here and in the README so the
# definition is not ambiguous during the demo.
AGEING_BUCKETS = ("0-30", "31-90", "90+")


def ageing_annotation():
    """Ageing in days, and its bucket, computed by Postgres.

    In SQL rather than in Python because the whole follow-up screen is then one
    query — and because a bucket computed in the view would be wrong as soon as
    the list is paginated, since you can only bucket the rows you fetched.
    """
    age = ExpressionWrapper(Now() - F("created_at"), output_field=DurationField())
    age_days = ExtractDay(age)
    bucket = Case(
        When(age_days__lte=30, then=Value("0-30")),
        When(age_days__lte=90, then=Value("31-90")),
        default=Value("90+"),
        output_field=CharField(),
    )
    return age_days, bucket


def due_followups(*, scope_qs: QuerySet, on_date: date | None = None) -> QuerySet:
    """Enquiries whose follow-up is due on or before `on_date`, with ageing.

    Supported by a partial index on next_follow_up_date covering only rows that
    are not already Won or Lost — the only rows that can appear here.
    """
    on_date = on_date or timezone.localdate()
    age_days, bucket = ageing_annotation()
    return (
        scope_qs.filter(next_follow_up_date__lte=on_date)
        .exclude(status__in=CLOSED_STATUSES)
        .annotate(age_days=age_days)
        .annotate(ageing_bucket=bucket)
        .select_related("customer", "source", "owner", "plant_type")
        .order_by("next_follow_up_date", "id")
    )


def log_followup(*, enquiry: Enquiry, actor, remark: str, next_date: date) -> FollowUp:
    """Save a remark and set the next follow-up date — one transaction.

    The brief states this as a single requirement, so it has to be a single
    transaction: a remark saved without its next date leaves an enquiry that
    silently drops off the follow-up list, which is the exact failure this
    feature exists to prevent.
    """
    if enquiry.status in CLOSED_STATUSES:
        raise BusinessRuleViolation(
            f"{enquiry.code} is already {enquiry.status}; there is nothing left to follow up."
        )
    if not remark or not remark.strip():
        raise BusinessRuleViolation("A follow-up needs a remark.", fields={"remark": ["Required."]})
    if next_date <= timezone.localdate():
        raise BusinessRuleViolation(
            "The next follow-up date must be in the future.",
            fields={"next_follow_up_date": ["Must be a future date."]},
        )

    with transaction.atomic():
        followup = FollowUp.objects.create(
            enquiry=enquiry,
            remark=remark.strip(),
            next_follow_up_date=next_date,
            created_by=actor,
        )
        # .update() on the queryset rather than save(): one UPDATE statement
        # touching one column, so it cannot clobber a concurrent change made to
        # an unrelated column of the same row.
        Enquiry.objects.filter(pk=enquiry.pk).update(
            next_follow_up_date=next_date, updated_at=timezone.now()
        )
        enquiry.next_follow_up_date = next_date
    return followup


def bucket_counts(*, scope_qs: QuerySet, on_date: date | None = None) -> dict[str, int]:
    """Counts per ageing bucket, in one grouped query."""
    rows = (
        due_followups(scope_qs=scope_qs, on_date=on_date)
        .values("ageing_bucket")
        .order_by()
        .annotate(count=Count("id"))
    )
    counts = dict.fromkeys(AGEING_BUCKETS, 0)
    for row in rows:
        counts[row["ageing_bucket"]] = row["count"]
    return counts
