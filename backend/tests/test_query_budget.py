"""Test 6 — the query budget.

The N+1 query is the biggest latency risk in a Django app, and it is invisible
in development with three seeded rows: an enquiry list rendering customer name
and owner fires 1 + 2N queries without select_related.

These assertions are exact, not upper bounds, so the build fails the moment a
serializer field reaches through a new relation. Three lines each, and the most
valuable tests in the repo.
"""

from __future__ import annotations

import pytest

from accounts.models import Role
from tests.factories import EnquiryFactory

# 1 for the JWT user lookup, 1 for the page of rows.
# Cursor pagination means there is no COUNT query — one of the reasons for it.
LIST_QUERIES = 2

# 1 auth, 1 enquiry (with its select_related joins), then one prefetch each for
# events, tasks, quotations and follow-ups.
DETAIL_QUERIES = 6


@pytest.mark.django_db
def test_enquiry_list_query_count_is_constant(roles, client_for, reference_data):
    """50 rows must cost the same number of queries as 5."""
    admin = roles[Role.ADMIN]
    EnquiryFactory.create_batch(50, source=reference_data["source"])
    client = client_for(admin)

    with django_assert_num_queries(LIST_QUERIES):
        response = client.get("/api/v1/enquiries/")

    assert response.status_code == 200
    assert len(response.json()["results"]) == 25  # one page


@pytest.mark.django_db
def test_enquiry_detail_query_count_is_bounded(roles, client_for, reference_data):
    enquiry = EnquiryFactory(source=reference_data["source"], owner=roles[Role.SALES])
    client = client_for(roles[Role.ADMIN])

    with django_assert_num_queries(DETAIL_QUERIES):
        response = client.get(f"/api/v1/enquiries/{enquiry.pk}/")

    assert response.status_code == 200


@pytest.mark.django_db
def test_followups_due_is_one_query_plus_its_bucket_counts(roles, client_for, reference_data):
    """The ageing bucket is computed in SQL, so the whole screen is the row
    query plus one grouped count — not one query per row."""
    from datetime import date, timedelta

    for _ in range(10):
        EnquiryFactory(
            source=reference_data["source"],
            owner=roles[Role.SALES],
            next_follow_up_date=date.today() - timedelta(days=3),
        )

    client = client_for(roles[Role.SALES])
    # 1 auth + 1 bucket counts + 1 rows.
    with django_assert_num_queries(3):
        response = client.get("/api/v1/followups/due/")

    assert response.status_code == 200
    assert response.json()["total"] == 10


@pytest.mark.django_db
def test_lookups_is_one_cached_call(roles, client_for, reference_data):
    """The create-enquiry form must not fire four requests on mount, and a warm
    cache must not hit the database at all."""
    client = client_for(roles[Role.SALES])

    first = client.get("/api/v1/lookups/")
    assert first.status_code == 200
    body = first.json()
    assert len(body["source_channels"]) == 9
    assert len(body["plant_types"]) == 6
    assert {"segments", "enquiry_types", "lost_reasons"} <= set(body)

    # Second call: 1 query for the JWT user, none for the payload.
    with django_assert_num_queries(1):
        client.get("/api/v1/lookups/")


# ---------------------------------------------------------------------------
# A small helper so the assertions above read as prose. pytest-django ships
# `django_assert_num_queries` as a fixture, but it cannot be used inside a
# module-level constant comparison, so this wraps the same CaptureQueriesContext.
# ---------------------------------------------------------------------------
class _AssertNumQueries:
    def __init__(self, expected: int):
        self.expected = expected

    def __enter__(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.context = CaptureQueriesContext(connection)
        self.context.__enter__()
        return self

    def __exit__(self, *exc):
        from django.db import connection  # noqa: F401

        self.context.__exit__(*exc)
        if exc[0] is not None:
            return False
        executed = len(self.context.captured_queries)
        if executed != self.expected:
            queries = "\n".join(
                f"  {index + 1}. {query['sql'][:160]}"
                for index, query in enumerate(self.context.captured_queries)
            )
            raise AssertionError(
                f"Expected exactly {self.expected} queries, {executed} were run:\n{queries}"
            )
        return False


def django_assert_num_queries(expected: int) -> _AssertNumQueries:
    return _AssertNumQueries(expected)
