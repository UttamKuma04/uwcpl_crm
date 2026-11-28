"""Test 1 — the Enquiry ID requirement, proved rather than asserted.

The brief singles this out: two users creating enquiries at the same time must
never get the same ID. So this test actually runs concurrent creates.

`TransactionTestCase`, not `TestCase`: TestCase wraps each test in a single
transaction that is never committed, which hides exactly the behaviour under
test — the row lock taken by `INSERT ... ON CONFLICT DO UPDATE` is only
released at commit, and with no commits there is no contention to observe.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from django.db import connection
from django.test import TransactionTestCase

from accounts.models import Role, User
from catalog.models import LostReason, PlantType, SourceChannel
from catalog.seed import seed_reference_data
from enquiries.models import Customer, Enquiry
from enquiries.services import create_enquiry, next_enquiry_code

THREADS = 16
CREATES = 50


class EnquiryCodeConcurrencyTest(TransactionTestCase):
    reset_sequences = True

    def setUp(self) -> None:
        seed_reference_data(SourceChannel, PlantType, LostReason)
        self.source = SourceChannel.objects.get(code="EMAIL")
        self.actor = User.objects.create_user(
            email="sales@concurrency.test",
            password="test-password-123",
            full_name="Sales",
            role=Role.SALES,
        )
        self.customer = Customer.objects.create(name="Concurrency Test Ltd", city="Pune")

    def _make(self, index: int) -> str:
        # Each thread needs its own connection: Django connections are not
        # thread-safe, and a shared one would serialise the test into proving
        # nothing. Closing again at the end releases it, so the test database
        # can actually be dropped during teardown.
        connection.close()
        try:
            return create_enquiry(
                actor=self.actor,
                customer=self.customer,
                source=self.source,
                requirement=f"Concurrent requirement {index}",
            ).code
        finally:
            connection.close()

    def test_fifty_parallel_creates_yield_fifty_unique_gapless_codes(self) -> None:
        with ThreadPoolExecutor(max_workers=THREADS) as pool:
            codes = list(pool.map(self._make, range(CREATES)))

        self.assertEqual(len(codes), CREATES)
        # No duplicates: the whole point of the requirement.
        self.assertEqual(len(set(codes)), CREATES, "two concurrent creates produced the same code")

        # And no gaps, which is why a counter row was chosen over a sequence:
        # a rolled-back sequence burns its number, and a missing ENQ-2026-0042
        # in an audited document series is a question nobody wants to answer.
        numbers = sorted(int(code.split("-")[-1]) for code in codes)
        self.assertEqual(numbers, list(range(1, CREATES + 1)))

        # Every code is also persisted exactly once.
        self.assertEqual(Enquiry.objects.count(), CREATES)
        self.assertEqual(Enquiry.objects.values("code").distinct().count(), CREATES)

    def test_code_format_is_enq_year_sequence(self) -> None:
        from django.utils import timezone

        year = timezone.localdate().year
        self.assertEqual(next_enquiry_code(year), f"ENQ-{year}-0001")
        self.assertEqual(next_enquiry_code(year), f"ENQ-{year}-0002")
        # A new year starts its own counter row, with no deployment step.
        self.assertEqual(next_enquiry_code(year + 1), f"ENQ-{year + 1}-0001")
