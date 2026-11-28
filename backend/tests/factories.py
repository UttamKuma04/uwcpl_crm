"""factory_boy factories.

Kept thin on purpose: the tests that matter build their fixtures through the
*service layer*, so what they exercise is the real code path including audit
rows. Factories exist for the cases where only a row is needed.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import factory
from django.utils import timezone

from accounts.models import Role, User
from catalog.models import LostReason, PlantType, PriceMaster, SourceChannel
from enquiries.models import Customer, Enquiry, EnquiryStatus


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        django_get_or_create = ("email",)

    email = factory.Sequence(lambda n: f"user{n}@uwcpl.test")
    full_name = factory.Sequence(lambda n: f"User {n}")
    role = Role.SALES
    is_active = True

    @factory.post_generation
    def password(self, create, extracted, **_kwargs):
        if create:
            self.set_password(extracted or "test-password-123")
            self.save(update_fields=["password"])


class CustomerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Customer

    name = factory.Sequence(lambda n: f"Customer {n} Industries")
    contact_person = "Contact Person"
    phone = factory.Sequence(lambda n: f"+91 90000 {n:05d}")
    city = "Pune"
    state = "Maharashtra"


class SourceChannelFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SourceChannel
        django_get_or_create = ("code",)

    code = "EMAIL"
    label = "Email"


class PlantTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PlantType
        django_get_or_create = ("code",)

    code = "STP"
    label = "Sewage Treatment Plant"


class LostReasonFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = LostReason
        django_get_or_create = ("code",)

    code = "PRICE"
    label = "Price too high"


class PriceMasterFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PriceMaster
        django_get_or_create = ("item_code",)

    item_code = factory.Sequence(lambda n: f"ITEM-{n:04d}")
    description = factory.Sequence(lambda n: f"Test item {n}")
    uom = "NOS"
    unit_price = Decimal("1000.00")
    gst_rate = Decimal("18.00")
    category = "Plants"
    is_active = True
    effective_from = factory.LazyFunction(date.today)


class EnquiryFactory(factory.django.DjangoModelFactory):
    """Writes the row directly.

    Only for tests that need many enquiries cheaply (the query-budget test).
    Anything asserting on behaviour goes through enquiries.services instead.
    """

    class Meta:
        model = Enquiry

    code = factory.Sequence(lambda n: f"ENQ-{timezone.localdate().year}-{n + 9000:04d}")
    customer = factory.SubFactory(CustomerFactory)
    source = factory.SubFactory(SourceChannelFactory)
    requirement = "Test requirement"
    status = EnquiryStatus.NEW
    owner = factory.SubFactory(UserFactory)
