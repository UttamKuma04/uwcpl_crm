"""Row-level scoping — the IDOR defence.

A permission class answers "may this role call this endpoint?". It cannot
answer "may this user see this row?". Filtering the queryset by role *before*
any object is fetched means an out-of-scope id returns 404, not 403: the row is
invisible rather than forbidden, so the API never leaks which ids exist.

The rules live in one function, so every caller — the enquiry viewset, the
quotation create view, the follow-up list, the dashboard — scopes identically.
"""

from django.db.models import Q, QuerySet

from accounts.models import Role


def scope_enquiries(qs: QuerySet, user, prefix: str = "") -> QuerySet:
    """Restrict a queryset of enquiries, or of rows reachable from one, by role.

    `prefix` is the path from the queryset's model to `enquiry`: empty when the
    model *is* Enquiry, "enquiry__" for quotations and follow-ups.
    """

    def f(lookup: str) -> str:
        return f"{prefix}{lookup}" if prefix else lookup

    role = getattr(user, "role", None)

    # Admin runs the system; Accounts needs company-wide numbers to reconcile.
    if role in (Role.ADMIN, Role.ACCOUNTS):
        return qs

    if role == Role.SALES:
        return qs.filter(**{f("owner"): user})

    if role == Role.TEAM_LEADER:
        # Enquiries assigned to this TL, plus any whose site visit they raised.
        return qs.filter(
            Q(**{f("assigned_tl"): user}) | Q(**{f("tasks__assigned_by"): user})
        ).distinct()

    if role == Role.DESIGN_MANAGER:
        # The Design Manager owns the Plants pipeline.
        return qs.filter(**{f("segment"): "PLANTS"})

    if role == Role.TECHNICIAN:
        return qs.filter(**{f("tasks__assigned_to"): user}).distinct()

    # Deny by default. A role added later gets nothing until it is granted
    # here, rather than silently inheriting everything.
    return qs.none()


class ScopedQuerysetMixin:
    """Apply scope_enquiries to a DRF view's queryset.

    Views needing extra select_related/prefetch_related build the optimised
    queryset themselves and then call scope_queryset; get_queryset covers the
    simple case.
    """

    scope_prefix = ""

    def scope_queryset(self, qs: QuerySet, user) -> QuerySet:
        return scope_enquiries(qs, user, self.scope_prefix)

    def get_queryset(self) -> QuerySet:
        return self.scope_queryset(super().get_queryset(), self.request.user)
