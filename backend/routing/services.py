"""The only code that reads routing_rule.

One table, one reader. If routing ever looks wrong, there is exactly one
function to read — which is the other half of "not hard-coded in many places".
"""

from __future__ import annotations

from django.core.cache import cache
from django.db.models import Case, IntegerField, Q, When
from django.utils import timezone
from rest_framework import status as http_status

from core.exceptions import DomainError

VERSION_KEY = "routing:rules:version"


class NoRoutingRule(DomainError):
    """No active rule matched.

    Surfaced as 422 rather than silently defaulting: an enquiry quietly routed
    nowhere is worse than an error that names the gap.
    """

    status_code = http_status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "no_routing_rule"
    default_detail = "No active routing rule matched this enquiry."


def _cache_version() -> int:
    """A monotonically increasing number folded into every cache key.

    Bumping it on save invalidates every cached resolution at once, without
    needing key patterns (which not every cache backend supports).
    """
    version = cache.get(VERSION_KEY)
    if version is None:
        version = 1
        cache.set(VERSION_KEY, version, None)
    return version


def bump_cache_version() -> None:
    try:
        cache.incr(VERSION_KEY)
    except ValueError:  # key absent — the next read seeds it
        cache.set(VERSION_KEY, 1, None)


def resolve_target(*, segment: str, plant_type=None) -> tuple[str, object | None]:
    """Return (role, user_or_None) for an enquiry.

    Called twice in the lifecycle, with different knowledge each time:

    * at classification, with `plant_type=None` — routes a Plants enquiry to
      the Design Manager, and Chemicals / Spares to Sales;
    * at assign-team-leader, with the plant type — the specific rows then beat
      the segment fallback, so STP and RO resolve to different team leaders.

    Ordering is explicit, not incidental: `-specificity, -priority, id` makes
    the winner deterministic even when two rules tie. Relying on insertion
    order would be a latent bug that only shows up after someone edits a rule.
    """
    from routing.models import RoutingRule

    plant_type_id = getattr(plant_type, "pk", plant_type)
    today = timezone.localdate()
    cache_key = (
        f"routing:resolve:v{_cache_version()}"
        f":{segment}:{plant_type_id or 'any'}:{today.isoformat()}"
    )

    cached = cache.get(cache_key)
    if cached is None:
        rule = (
            RoutingRule.objects.filter(is_active=True, segment=segment)
            .filter(Q(plant_type=plant_type_id) | Q(plant_type__isnull=True))
            .filter(Q(valid_from__lte=today) | Q(valid_from__isnull=True))
            .filter(Q(valid_to__gte=today) | Q(valid_to__isnull=True))
            .annotate(
                specificity=Case(
                    When(plant_type__isnull=False, then=1),
                    default=0,
                    output_field=IntegerField(),
                )
            )
            .order_by("-specificity", "-priority", "id")
            .values("assign_to_role", "assign_to_user_id")
            .first()
        )
        if rule is None:
            raise NoRoutingRule(
                f"No active routing rule for segment={segment} plant_type="
                f"{getattr(plant_type, 'code', plant_type)}."
            )
        cached = (rule["assign_to_role"], rule["assign_to_user_id"])
        # Routing is read on every classification and the table changes a few
        # times a year, so a long TTL behind explicit invalidation is right.
        cache.set(cache_key, cached, 60 * 60)

    role, user_id = cached
    if user_id is None:
        return role, None

    from accounts.models import User

    return role, User.objects.filter(pk=user_id, is_active=True).first()
