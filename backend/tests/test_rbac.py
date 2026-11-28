"""Test 2 — the RBAC matrix.

Generated from a table rather than written by hand, so adding an endpoint means
adding one row and the test immediately covers all six roles against it. This
is the test that catches a mis-wired permission class, which a happy-path test
never would.

Two distinct protections are asserted here:

* 403 — the role may not perform this action at all;
* 404 — the role may call the endpoint, but this particular row is outside its
  scope. Returning 404 rather than 403 is deliberate: a 403 would confirm that
  the id exists, which is an information leak on its own.
"""

from __future__ import annotations

import pytest
from django.urls import reverse

from accounts.models import Role
from catalog.models import Segment
from enquiries import services as enquiry_services
from enquiries.models import EnquiryType

ALL_ROLES = [
    Role.SALES,
    Role.TEAM_LEADER,
    Role.DESIGN_MANAGER,
    Role.ACCOUNTS,
    Role.ADMIN,
    Role.TECHNICIAN,
]

# (label, method, path_template, body, roles that must be ALLOWED)
# "Allowed" means "not 403": the request reaches the view. It may still fail
# validation or 404 on scope, which is asserted separately below.
MATRIX = [
    ("enquiry list", "get", "/api/v1/enquiries/", None, ALL_ROLES),
    (
        "enquiry create",
        "post",
        "/api/v1/enquiries/",
        {"customer": {"name": "RBAC Ltd"}, "source_id": "SOURCE_ID", "requirement": "x"},
        [Role.SALES, Role.ADMIN],
    ),
    (
        "classify",
        "post",
        "/api/v1/enquiries/ENQ_ID/classify/",
        {"enquiry_type": EnquiryType.DIRECT_QUOTATION, "segment": Segment.CHEMICALS},
        [Role.SALES, Role.ADMIN],
    ),
    (
        "assign team leader",
        "post",
        "/api/v1/enquiries/ENQ_ID/assign-tl/",
        {},
        [Role.DESIGN_MANAGER, Role.ADMIN],
    ),
    (
        "mark won",
        "post",
        "/api/v1/enquiries/ENQ_ID/win/",
        {"po_amount": "1000.00", "order_date": "2026-01-01"},
        [Role.SALES, Role.ADMIN],
    ),
    (
        "mark lost",
        "post",
        "/api/v1/enquiries/ENQ_ID/lose/",
        {"lost_reason_id": "LOST_REASON_ID"},
        [Role.SALES, Role.ADMIN],
    ),
    ("task list", "get", "/api/v1/tasks/", None, [Role.TEAM_LEADER, Role.TECHNICIAN, Role.ADMIN]),
    (
        "assign technician",
        "post",
        "/api/v1/tasks/",
        {"enquiry_id": "ENQ_ID", "assigned_to_id": "TECH_ID"},
        [Role.TEAM_LEADER, Role.ADMIN],
    ),
    (
        "approve report",
        "post",
        "/api/v1/site-reports/1/approve/",
        {},
        [Role.TEAM_LEADER, Role.ADMIN],
    ),
    (
        "reject report",
        "post",
        "/api/v1/site-reports/1/reject/",
        {"comment": "redo"},
        [Role.TEAM_LEADER, Role.ADMIN],
    ),
    ("price master read", "get", "/api/v1/price-master/", None, ALL_ROLES),
    (
        "create quotation",
        "post",
        "/api/v1/enquiries/ENQ_ID/quotations/",
        {"items": [{"item_code": "STP-50KLD", "qty": "1"}]},
        [Role.SALES, Role.ADMIN],
    ),
    (
        "log follow-up",
        "post",
        "/api/v1/enquiries/ENQ_ID/followups/",
        {"remark": "called", "next_follow_up_date": "2099-01-01"},
        [Role.SALES, Role.ADMIN],
    ),
    ("follow-ups due", "get", "/api/v1/followups/due/", None, [Role.SALES, Role.ADMIN]),
    (
        "dashboard",
        "get",
        "/api/v1/dashboard/summary/",
        None,
        [Role.SALES, Role.TEAM_LEADER, Role.DESIGN_MANAGER, Role.ACCOUNTS, Role.ADMIN],
    ),
    (
        "assignable users",
        "get",
        "/api/v1/users/?role=TECHNICIAN",
        None,
        [Role.TEAM_LEADER, Role.DESIGN_MANAGER, Role.ADMIN],
    ),
]


def _resolve(value, context):
    """Substitute the id placeholders in the table with real primary keys."""
    if isinstance(value, str) and value in context:
        return context[value]
    if isinstance(value, dict):
        return {key: _resolve(item, context) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, context) for item in value]
    return value


@pytest.fixture
def matrix_context(roles, reference_data, prices):
    """One enquiry owned by Sales, for every role to be pointed at."""
    enquiry = enquiry_services.create_enquiry(
        actor=roles[Role.SALES],
        customer=enquiry_services.get_or_create_customer(
            actor=roles[Role.SALES], data={"name": "RBAC Target Ltd", "city": "Pune"}
        ),
        source=reference_data["source"],
        requirement="RBAC fixture",
    )
    return {
        "ENQ_ID": str(enquiry.pk),
        "SOURCE_ID": reference_data["source"].pk,
        "LOST_REASON_ID": reference_data["lost_reason"].pk,
        "TECH_ID": roles[Role.TECHNICIAN].pk,
    }


@pytest.mark.django_db
@pytest.mark.parametrize("label,method,path,body,allowed", MATRIX, ids=[row[0] for row in MATRIX])
@pytest.mark.parametrize("role", ALL_ROLES)
def test_rbac_matrix(role, label, method, path, body, allowed, roles, client_for, matrix_context):
    client = client_for(roles[role])
    url = _resolve(path, matrix_context)
    for placeholder, value in matrix_context.items():
        url = url.replace(placeholder, str(value))

    response = getattr(client, method)(url, _resolve(body, matrix_context), format="json")

    if role in allowed:
        assert response.status_code != 403, (
            f"{role} should be permitted to {label}, got 403: {response.data}"
        )
    else:
        assert response.status_code == 403, (
            f"{role} must be refused {label}, got {response.status_code}"
        )


@pytest.mark.django_db
def test_unauthenticated_requests_are_rejected(api):
    assert api.get("/api/v1/enquiries/").status_code == 401
    assert api.get("/api/v1/me/").status_code == 401
    assert api.get("/api/v1/lookups/").status_code == 401


@pytest.mark.django_db
def test_out_of_scope_enquiry_is_404_not_403(roles, client_for, reference_data):
    """The IDOR case.

    A second Sales user may call the detail endpoint — the role is allowed —
    but must not see another owner's enquiry. 404, not 403: a 403 would confirm
    the id exists.
    """
    from tests.factories import UserFactory

    owner = roles[Role.SALES]
    other = UserFactory(email="other.sales@test", full_name="Other Sales", role=Role.SALES)

    enquiry = enquiry_services.create_enquiry(
        actor=owner,
        customer=enquiry_services.get_or_create_customer(
            actor=owner, data={"name": "Private Ltd", "city": "Pune"}
        ),
        source=reference_data["source"],
        requirement="Owned by the first sales user",
    )

    assert client_for(owner).get(f"/api/v1/enquiries/{enquiry.pk}/").status_code == 200
    assert client_for(other).get(f"/api/v1/enquiries/{enquiry.pk}/").status_code == 404


@pytest.mark.django_db
def test_me_returns_actions_and_menus_the_frontend_renders_from(roles, client_for):
    response = client_for(roles[Role.SALES]).get(reverse("me"))
    assert response.status_code == 200
    body = response.json()
    assert body["role"] == Role.SALES
    assert "enquiry.create" in body["actions"]
    assert "price.write" not in body["actions"]
    assert "tasks" not in body["menus"]
    assert set(body["menus"]) == {
        "dashboard",
        "enquiries",
        "quotations",
        "followups",
        "price-master",
    }


@pytest.mark.django_db
def test_price_master_has_no_write_path_for_any_role(roles, client_for, prices):
    """Admin-only writes are enforced by the absence of an endpoint, not by a
    permission check on one that exists. Even Admin gets 405 here."""
    for role in ALL_ROLES:
        response = client_for(roles[role]).post(
            "/api/v1/price-master/", {"item_code": "HACK-1"}, format="json"
        )
        assert response.status_code in (403, 405), f"{role} got {response.status_code}"
