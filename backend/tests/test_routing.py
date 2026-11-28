"""Test 4 — routing resolves STP and RO to the correct, different team leaders.

Also covers the two behaviours that make the rule table defensible: a missing
rule raises rather than silently defaulting, and editing one row changes the
outcome with no redeploy and no cache flush.
"""

from __future__ import annotations

import pytest

from accounts.models import Role
from catalog.models import PlantType, Segment
from enquiries import services as enquiry_services
from enquiries.models import EnquiryStatus, EnquiryType
from routing.models import RoutingRule
from routing.services import NoRoutingRule, resolve_target


@pytest.mark.django_db
def test_stp_and_ro_resolve_to_different_team_leaders(roles):
    stp_role, stp_user = resolve_target(
        segment=Segment.PLANTS, plant_type=PlantType.objects.get(code="STP")
    )
    ro_role, ro_user = resolve_target(
        segment=Segment.PLANTS, plant_type=PlantType.objects.get(code="RO")
    )

    assert stp_role == Role.TEAM_LEADER
    assert ro_role == Role.TEAM_LEADER
    assert stp_user.email == "tl.rajesh@uwcpl.test"
    assert ro_user.email == "tl.suresh@uwcpl.test"
    assert stp_user.pk != ro_user.pk


@pytest.mark.django_db
@pytest.mark.parametrize(
    "code,expected_email",
    [
        ("STP", "tl.rajesh@uwcpl.test"),
        ("ETP", "tl.rajesh@uwcpl.test"),
        ("DM", "tl.suresh@uwcpl.test"),
        ("RO", "tl.suresh@uwcpl.test"),
        ("SOFTENER", "tl.suresh@uwcpl.test"),
        ("WTP", "tl.suresh@uwcpl.test"),
    ],
)
def test_all_six_plant_types_route_as_specified(roles, code, expected_email):
    _role, user = resolve_target(
        segment=Segment.PLANTS, plant_type=PlantType.objects.get(code=code)
    )
    assert user.email == expected_email


@pytest.mark.django_db
def test_specific_rule_beats_the_segment_fallback(roles):
    """Without a plant type, a Plants enquiry goes to the Design Manager — which
    is the brief's flow. With one, the specific row wins."""
    role, user = resolve_target(segment=Segment.PLANTS, plant_type=None)
    assert role == Role.DESIGN_MANAGER
    assert user is None

    role, user = resolve_target(
        segment=Segment.PLANTS, plant_type=PlantType.objects.get(code="STP")
    )
    assert role == Role.TEAM_LEADER
    assert user is not None


@pytest.mark.django_db
def test_chemicals_and_spares_fall_back_to_sales(roles):
    assert resolve_target(segment=Segment.CHEMICALS)[0] == Role.SALES
    assert resolve_target(segment=Segment.SPARES_SERVICES)[0] == Role.SALES


@pytest.mark.django_db
def test_missing_rule_raises_and_does_not_silently_default(roles):
    """An enquiry routed nowhere is worse than a 422 that names the gap."""
    RoutingRule.objects.filter(segment=Segment.CHEMICALS).update(is_active=False)
    with pytest.raises(NoRoutingRule) as exc:
        resolve_target(segment=Segment.CHEMICALS)
    assert "CHEMICALS" in str(exc.value)


@pytest.mark.django_db
def test_editing_one_rule_row_changes_routing_with_no_redeploy(roles):
    """The walkthrough's strongest demo, as a test.

    Reassign STP from Rajesh to Suresh and the next resolution follows — the
    post_save signal bumps the cache version, so there is no stale answer.
    """
    stp = PlantType.objects.get(code="STP")
    assert resolve_target(segment=Segment.PLANTS, plant_type=stp)[1].email == (
        "tl.rajesh@uwcpl.test"
    )

    rule = RoutingRule.objects.get(segment=Segment.PLANTS, plant_type=stp)
    rule.assign_to_user = roles["tl_suresh"]
    rule.save()  # one admin edit

    assert resolve_target(segment=Segment.PLANTS, plant_type=stp)[1].email == (
        "tl.suresh@uwcpl.test"
    )


@pytest.mark.django_db
def test_classify_then_assign_tl_lands_on_the_rule_derived_leader(roles, reference_data):
    """End to end through the services: a Plants/STP enquiry is routed to the
    Design Manager, who then assigns the team leader the table names."""
    sales, dm = roles[Role.SALES], roles[Role.DESIGN_MANAGER]
    enquiry = enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Routing Flow Ltd", "city": "Surat"}
        ),
        source=reference_data["source"],
        requirement="STP 50 KLD",
    )

    enquiry_services.classify_enquiry(
        enquiry=enquiry,
        actor=sales,
        enquiry_type=EnquiryType.SITE_VISIT,
        segment=Segment.PLANTS,
        plant_type=reference_data["stp"],
    )
    enquiry.refresh_from_db()
    assert enquiry.status == EnquiryStatus.ROUTED

    enquiry_services.assign_team_leader(enquiry=enquiry, actor=dm)
    enquiry.refresh_from_db()
    assert enquiry.status == EnquiryStatus.TL_ASSIGNED
    assert enquiry.assigned_tl.email == "tl.rajesh@uwcpl.test"


@pytest.mark.django_db
def test_assign_tl_refuses_a_user_who_is_not_a_team_leader(roles, reference_data):
    from core.exceptions import BusinessRuleViolation

    sales = roles[Role.SALES]
    enquiry = enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Wrong Role Ltd", "city": "Pune"}
        ),
        source=reference_data["source"],
        requirement="STP",
    )
    enquiry_services.classify_enquiry(
        enquiry=enquiry,
        actor=sales,
        enquiry_type=EnquiryType.SITE_VISIT,
        segment=Segment.PLANTS,
        plant_type=reference_data["stp"],
    )
    enquiry.refresh_from_db()

    with pytest.raises(BusinessRuleViolation):
        enquiry_services.assign_team_leader(
            enquiry=enquiry, actor=roles[Role.DESIGN_MANAGER], team_leader=roles[Role.TECHNICIAN]
        )
