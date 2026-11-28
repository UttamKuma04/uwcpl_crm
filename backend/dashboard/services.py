"""Dashboard aggregation.

One query, not five. Total, quoted, won, lost and won value all come from
conditional aggregation in a single round trip; five separate `count()` calls
would be five round trips for a screen that loads on every login.
"""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import Coalesce

from enquiries.models import EnquiryStatus

CACHE_PREFIX = "dashboard:summary"
VERSION_KEY = f"{CACHE_PREFIX}:version"


def summary(*, scope_qs: QuerySet, date_from: date, date_to: date) -> dict:
    agg = scope_qs.filter(created_at__date__range=(date_from, date_to)).aggregate(
        total=Count("id", distinct=True),
        quoted=Count("id", filter=Q(quotations__isnull=False), distinct=True),
        won=Count("id", filter=Q(status=EnquiryStatus.WON), distinct=True),
        lost=Count("id", filter=Q(status=EnquiryStatus.LOST), distinct=True),
        won_value=Coalesce(Sum("po_amount", filter=Q(status=EnquiryStatus.WON)), Decimal("0.00")),
    )

    # Conversion rate is won over *decided* enquiries, not won over total.
    # Counting still-open enquiries as losses understates the rate, and makes
    # the number move every time someone creates an enquiry.
    decided = agg["won"] + agg["lost"]
    agg["decided"] = decided
    agg["open"] = agg["total"] - decided
    agg["conversion_rate"] = round(agg["won"] / decided * 100, 1) if decided else 0.0
    agg["conversion_rate_definition"] = "won / (won + lost), over enquiries created in range"
    agg["won_value"] = str(agg["won_value"])
    agg["date_from"] = date_from.isoformat()
    agg["date_to"] = date_to.isoformat()
    return agg


def cached_summary(*, user, scope_qs: QuerySet, date_from: date, date_to: date) -> dict:
    """60-second Redis cache keyed by role, user and date range.

    A dashboard that is 60 seconds stale is fine; one that re-aggregates on
    every window focus is not. The key includes the role because the scoped
    queryset differs per role — the user id alone would be enough, but naming
    the role makes that dependency obvious to the next reader.

    The version segment is what a post_save on Enquiry bumps, so a new enquiry
    shows up immediately rather than up to 60 seconds later.
    """
    raw = f"v{_cache_version()}:{user.role}:{user.pk}:{date_from.isoformat()}:{date_to.isoformat()}"
    key = f"{CACHE_PREFIX}:{hashlib.sha256(raw.encode()).hexdigest()[:24]}"

    payload = cache.get(key)
    if payload is None:
        payload = summary(scope_qs=scope_qs, date_from=date_from, date_to=date_to)
        cache.set(key, payload, settings.DASHBOARD_CACHE_SECONDS)
    return payload


def _cache_version() -> int:
    version = cache.get(VERSION_KEY)
    if version is None:
        version = 1
        cache.set(VERSION_KEY, version, None)
    return version


def invalidate_summary_cache() -> None:
    """Called by a post_save signal on Enquiry.

    Bumps a version rather than deleting keys by pattern: pattern deletion is a
    Redis-only feature, and the test settings use locmem.
    """
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 1, None)
