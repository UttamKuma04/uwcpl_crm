"""Shared fixtures.

`roles` builds one user per role once per test, which is what makes the RBAC
matrix test cheap enough to be exhaustive.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from accounts.models import Role, User
from catalog.models import LostReason, PlantType, PriceMaster, SourceChannel
from catalog.seed import seed_reference_data
from routing.models import RoutingRule
from routing.seed import seed_routing_rules
from tests.factories import CustomerFactory, UserFactory


@pytest.fixture(autouse=True)
def _clear_caches():
    """Routing and dashboard results are cached; a stale entry would leak
    between tests and make failures depend on ordering."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def reference_data(db):
    seed_reference_data(SourceChannel, PlantType, LostReason)
    return {
        "source": SourceChannel.objects.get(code="EMAIL"),
        "stp": PlantType.objects.get(code="STP"),
        "ro": PlantType.objects.get(code="RO"),
        "lost_reason": LostReason.objects.get(code="PRICE"),
    }


@pytest.fixture
def roles(db, reference_data) -> dict[str, User]:
    """One active user per role, plus the second team leader routing needs."""
    users = {
        Role.SALES: UserFactory(email="sales@test", full_name="Sales User", role=Role.SALES),
        Role.TEAM_LEADER: UserFactory(
            email="tl.rajesh@uwcpl.test", full_name="Rajesh Kumar", role=Role.TEAM_LEADER
        ),
        Role.DESIGN_MANAGER: UserFactory(
            email="dm@test", full_name="Design Manager", role=Role.DESIGN_MANAGER
        ),
        Role.ACCOUNTS: UserFactory(email="accounts@test", full_name="Accounts", role=Role.ACCOUNTS),
        Role.ADMIN: UserFactory(email="admin@test", full_name="Admin", role=Role.ADMIN),
        Role.TECHNICIAN: UserFactory(
            email="tech@test", full_name="Technician", role=Role.TECHNICIAN
        ),
    }
    users["tl_suresh"] = UserFactory(
        email="tl.suresh@uwcpl.test", full_name="Suresh Patil", role=Role.TEAM_LEADER
    )
    # Routing rules point at team leaders by email, so they are linked after
    # the users exist — the same two-pass order migrate + seed_demo uses.
    seed_routing_rules(RoutingRule, PlantType, User)
    return users


@pytest.fixture
def customer(db):
    return CustomerFactory()


@pytest.fixture
def prices(db):
    """Two items at different GST rates, so totals have to be per-line."""
    today = date.today()
    return {
        "plant": PriceMaster.objects.create(
            item_code="STP-50KLD",
            description="STP 50 KLD package plant",
            uom="NOS",
            unit_price=Decimal("1000000.00"),
            gst_rate=Decimal("18.00"),
            category="Plants",
            effective_from=today,
        ),
        "service": PriceMaster.objects.create(
            item_code="SERV-AMC-Q",
            description="Quarterly AMC visit",
            uom="LOT",
            unit_price=Decimal("20000.00"),
            gst_rate=Decimal("5.00"),
            category="Services",
            effective_from=today,
        ),
    }


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture
def client_for(api):
    """An APIClient authenticated as a given user, via a real JWT.

    force_authenticate would skip the authentication class and therefore skip
    one of the queries the query-budget test is measuring.
    """
    from rest_framework_simplejwt.tokens import RefreshToken

    def _login(user: User) -> APIClient:
        client = APIClient()
        token = RefreshToken.for_user(user).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    return _login


@pytest.fixture
def tomorrow() -> date:
    return date.today() + timedelta(days=1)
