"""Test 5 — V2 keeps V1's prices after a Price Master edit.

This is the test that proves the snapshot design. If quotation_item held only a
foreign key to price_master, an Admin price change would retroactively rewrite
every quotation ever sent, and a customer would open their PDF to find a
different total from the one they were quoted.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from accounts.models import Role
from catalog.models import PriceHistory, Segment
from core.exceptions import BusinessRuleViolation
from enquiries import services as enquiry_services
from enquiries.models import EnquiryStatus, EnquiryType
from quotations.models import QuotationStatus
from quotations.services import create_revision, send_quotation


@pytest.fixture
def quoted_enquiry(roles, reference_data, prices):
    """A direct-quotation enquiry, classified and ready to quote."""
    sales = roles[Role.SALES]
    enquiry = enquiry_services.create_enquiry(
        actor=sales,
        customer=enquiry_services.get_or_create_customer(
            actor=sales, data={"name": "Quotation Test Ltd", "city": "Mumbai"}
        ),
        source=reference_data["source"],
        requirement="One STP plus an AMC",
    )
    enquiry_services.classify_enquiry(
        enquiry=enquiry,
        actor=sales,
        enquiry_type=EnquiryType.DIRECT_QUOTATION,
        segment=Segment.CHEMICALS,
    )
    enquiry.refresh_from_db()
    return enquiry


@pytest.mark.django_db
def test_v2_keeps_v1_prices_after_a_price_master_edit(quoted_enquiry, roles, prices):
    sales = roles[Role.SALES]

    v1 = create_revision(
        enquiry=quoted_enquiry,
        actor=sales,
        items=[{"item_code": "STP-50KLD", "qty": "1"}],
    )
    v1_total = v1.grand_total
    assert v1.subtotal == Decimal("1000000.00")
    assert v1.tax_total == Decimal("180000.00")  # 18%
    assert v1_total == Decimal("1180000.00")

    # The Admin raises the price by 20%.
    plant = prices["plant"]
    plant.unit_price = Decimal("1200000.00")
    plant.updated_by = roles[Role.ADMIN]
    plant.save()

    v2 = create_revision(
        enquiry=quoted_enquiry,
        actor=sales,
        items=[{"item_code": "STP-50KLD", "qty": "1"}],
    )

    v1.refresh_from_db()
    # V1 is untouched: same snapshot, same totals, same line price.
    assert v1.grand_total == v1_total
    assert v1.items.first().unit_price == Decimal("1000000.00")
    assert v1.status == QuotationStatus.SUPERSEDED

    # V2 picked up the new price, because it took its own snapshot.
    assert v2.items.first().unit_price == Decimal("1200000.00")
    assert v2.grand_total == Decimal("1416000.00")


@pytest.mark.django_db
def test_price_change_is_recorded_in_price_history(prices, roles):
    plant = prices["plant"]
    plant.unit_price = Decimal("1111111.00")
    plant.updated_by = roles[Role.ADMIN]
    plant.save()

    history = PriceHistory.objects.get(price_master=plant)
    assert history.old_price == Decimal("1000000.00")
    assert history.new_price == Decimal("1111111.00")
    assert history.changed_by_id == roles[Role.ADMIN].pk


@pytest.mark.django_db
def test_mixed_gst_rates_are_taxed_per_line(quoted_enquiry, roles, prices):
    """A quotation legitimately mixes 5% and 18% items, so one blended rate
    applied to the subtotal would be wrong."""
    quotation = create_revision(
        enquiry=quoted_enquiry,
        actor=roles[Role.SALES],
        items=[
            {"item_code": "STP-50KLD", "qty": "1"},  # 1,000,000 @ 18%
            {"item_code": "SERV-AMC-Q", "qty": "4"},  # 80,000 @ 5%
        ],
    )
    assert quotation.subtotal == Decimal("1080000.00")
    assert quotation.tax_total == Decimal("184000.00")  # 180,000 + 4,000
    assert quotation.grand_total == Decimal("1264000.00")


@pytest.mark.django_db
def test_discount_applies_to_the_line_not_the_total(quoted_enquiry, roles, prices):
    quotation = create_revision(
        enquiry=quoted_enquiry,
        actor=roles[Role.SALES],
        items=[{"item_code": "STP-50KLD", "qty": "2", "discount_pct": "10"}],
    )
    line = quotation.items.first()
    # The snapshot keeps the list price; the discount is recorded separately so
    # the document can show both.
    assert line.unit_price == Decimal("1000000.00")
    assert line.discount_pct == Decimal("10.00")
    assert line.line_total == Decimal("1800000.00")
    assert quotation.grand_total == Decimal("2124000.00")


@pytest.mark.django_db
def test_versions_are_capped_at_three(quoted_enquiry, roles, prices):
    sales = roles[Role.SALES]
    for expected_version in (1, 2, 3):
        quotation = create_revision(
            enquiry=quoted_enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "1"}]
        )
        assert quotation.version == expected_version

    with pytest.raises(BusinessRuleViolation) as exc:
        create_revision(
            enquiry=quoted_enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "1"}]
        )
    assert "Maximum 3" in str(exc.value)


@pytest.mark.django_db
def test_revision_supersedes_the_previous_version_and_keeps_its_lines(
    quoted_enquiry, roles, prices
):
    sales = roles[Role.SALES]
    v1 = create_revision(
        enquiry=quoted_enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "1"}]
    )
    create_revision(
        enquiry=quoted_enquiry, actor=sales, items=[{"item_code": "SERV-AMC-Q", "qty": "2"}]
    )

    v1.refresh_from_db()
    assert v1.status == QuotationStatus.SUPERSEDED
    # A revision is a new row, never an edit: V1 still has its own line.
    assert [item.item_code for item in v1.items.all()] == ["STP-50KLD"]
    assert quoted_enquiry.quotations.count() == 2


@pytest.mark.django_db
def test_quoting_moves_the_enquiry_to_quoted_with_an_audit_row(quoted_enquiry, roles, prices):
    create_revision(
        enquiry=quoted_enquiry,
        actor=roles[Role.SALES],
        items=[{"item_code": "STP-50KLD", "qty": "1"}],
    )
    quoted_enquiry.refresh_from_db()
    assert quoted_enquiry.status == EnquiryStatus.QUOTED
    assert quoted_enquiry.events.filter(to_status=EnquiryStatus.QUOTED).exists()


@pytest.mark.django_db
def test_unknown_item_code_is_refused(quoted_enquiry, roles, prices):
    with pytest.raises(BusinessRuleViolation) as exc:
        create_revision(
            enquiry=quoted_enquiry,
            actor=roles[Role.SALES],
            items=[{"item_code": "DOES-NOT-EXIST", "qty": "1"}],
        )
    assert "DOES-NOT-EXIST" in str(exc.value)


@pytest.mark.django_db
def test_a_sent_quotation_cannot_be_superseded_by_sending_it_again(quoted_enquiry, roles, prices):
    sales = roles[Role.SALES]
    v1 = create_revision(
        enquiry=quoted_enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "1"}]
    )
    send_quotation(quotation=v1, actor=sales)
    v1.refresh_from_db()
    assert v1.status == QuotationStatus.SENT
    assert v1.sent_at is not None

    # Superseded by a revision, and then not sendable.
    create_revision(
        enquiry=quoted_enquiry, actor=sales, items=[{"item_code": "STP-50KLD", "qty": "2"}]
    )
    v1.refresh_from_db()
    with pytest.raises(BusinessRuleViolation):
        send_quotation(quotation=v1, actor=sales)


@pytest.mark.django_db
def test_sales_cannot_supply_its_own_unit_price_through_the_api(
    quoted_enquiry, roles, client_for, prices
):
    """Price Master is read-only for Sales in the strongest sense: the
    serializer does not accept a price field at all, so a crafted request is
    silently priced from the master anyway."""
    response = client_for(roles[Role.SALES]).post(
        f"/api/v1/enquiries/{quoted_enquiry.pk}/quotations/",
        {"items": [{"item_code": "STP-50KLD", "qty": "1", "unit_price": "1.00"}]},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["items"][0]["unit_price"] == "1000000.00"
