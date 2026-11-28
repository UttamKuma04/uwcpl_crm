"""Demo data, as a management command rather than a fixture.

A fixture is a wall of JSON that nobody reads and that breaks whenever a field
is added. This is readable, idempotent (re-running changes nothing), and it
builds the sample enquiries by calling the *real services*, so the seeded data
is reachable by the same code paths a user would take — audit events included.

    docker compose exec api python manage.py seed_demo
"""

from __future__ import annotations

import struct
import uuid
import zlib
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from catalog.models import LostReason, PlantType, PriceMaster, Segment, SourceChannel
from catalog.seed import seed_reference_data
from enquiries import services as enquiry_services
from enquiries.models import Enquiry, EnquiryType
from fieldwork import services as fieldwork_services
from fieldwork.models import SitePhoto
from followups.models import FollowUp
from quotations import services as quotation_services
from routing.models import RoutingRule
from routing.seed import seed_routing_rules

# --------------------------------------------------------------------------
# Reference data
# --------------------------------------------------------------------------
USERS = [
    ("sales@uwcpl.test", "Priya Sharma", Role.SALES, "+91 98200 11001", False),
    ("tl.rajesh@uwcpl.test", "Rajesh Kumar", Role.TEAM_LEADER, "+91 98200 11002", False),
    # A second team leader, because the routing requirement is that STP/ETP and
    # DM/RO/Softener/WTP land on *different* people.
    ("tl.suresh@uwcpl.test", "Suresh Patil", Role.TEAM_LEADER, "+91 98200 11003", False),
    ("dm@uwcpl.test", "Anita Desai", Role.DESIGN_MANAGER, "+91 98200 11004", False),
    ("accounts@uwcpl.test", "Vikram Mehta", Role.ACCOUNTS, "+91 98200 11005", False),
    ("tech@uwcpl.test", "Mohan Yadav", Role.TECHNICIAN, "+91 98200 11006", False),
    ("admin@uwcpl.test", "Asha Nair", Role.ADMIN, "+91 98200 11007", True),
]

# item_code, description, uom, unit_price, gst_rate, category
PRICE_ITEMS = [
    ("STP-50KLD", "STP 50 KLD — MBBR package plant", "NOS", "1850000.00", "18.00", "Plants"),
    ("ETP-25KLD", "ETP 25 KLD — chemical + biological", "NOS", "1425000.00", "18.00", "Plants"),
    ("RO-10KLH", "RO plant 10 KL/hr with membranes", "NOS", "975000.00", "18.00", "Plants"),
    ("SOFT-5KLH", "Water softener 5 KL/hr, FRP vessel", "NOS", "68000.00", "18.00", "Plants"),
    ("CHEM-ANTISCAL", "Antiscalant for RO membranes", "KG", "420.00", "18.00", "Chemicals"),
    # 5% GST items: the quotation total has to handle a mixed-rate document.
    ("CHEM-CHLORINE", "Chlorine tablets, 20 kg drum", "DRUM", "3150.00", "5.00", "Chemicals"),
    ("SPARE-DOSPUMP", "Dosing pump 6 LPH, spare", "NOS", "18500.00", "18.00", "Spares"),
    ("SERV-AMC-Q", "Quarterly AMC visit, 1 plant", "LOT", "24000.00", "5.00", "Services"),
]


def _png(width: int, height: int, rgb: tuple[int, int, int], band: tuple[int, int, int]) -> bytes:
    """A real PNG, built without an imaging library.

    The site-report review screen is only convincing with actual photos in it,
    and generating two here keeps the seed self-contained — no binary blobs
    committed to the repo.
    """
    rows = []
    for y in range(height):
        colour = band if (y // 40) % 2 == 0 else rgb
        rows.append(b"\x00" + bytes(colour) * width)
    raw = b"".join(rows)

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return (
            struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


class Command(BaseCommand):
    help = "Create the demo users, reference data, routing rules and sample enquiries."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--password",
            default=settings.SEED_DEFAULT_PASSWORD,
            help="Password for every seeded user (default: SEED_DEFAULT_PASSWORD).",
        )

    def handle(self, *args, **options) -> None:
        password = options["password"]

        with transaction.atomic():
            users = self._seed_users(password)
            channels = self._seed_lookups()
            self._seed_prices(users["admin@uwcpl.test"])
            created_rules = seed_routing_rules(RoutingRule, PlantType, User)

        # Sample enquiries run outside the block above so each one commits on
        # its own: the services use on_commit hooks for notifications.
        made = self._seed_enquiries(users, channels)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Seed complete."))
        self.stdout.write(
            f"  reference data : {SourceChannel.objects.count()} source channels, "
            f"{PlantType.objects.count()} plant types, {LostReason.objects.count()} lost reasons"
        )
        self.stdout.write(
            f"  price master   : {PriceMaster.objects.count()} items "
            f"(GST rates: {sorted({str(p.gst_rate) for p in PriceMaster.objects.all()})})"
        )
        self.stdout.write(
            f"  routing rules  : {RoutingRule.objects.count()} ({created_rules} created this run)"
        )
        self.stdout.write(f"  enquiries      : {Enquiry.objects.count()} ({made} created this run)")
        self._print_credentials(password)

    # ----------------------------------------------------------------- users
    def _seed_users(self, password: str) -> dict[str, User]:
        users: dict[str, User] = {}
        for email, full_name, role, phone, is_admin in USERS:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "role": role,
                    "phone": phone,
                    # is_staff gates the Django admin, which is where Price
                    # Master and routing rules are edited. Admin only.
                    "is_staff": is_admin,
                    "is_superuser": is_admin,
                },
            )
            if created:
                user.set_password(password)
                user.save(update_fields=["password"])
            users[email] = user
        return users

    def _seed_lookups(self) -> dict[str, SourceChannel]:
        """Reference data comes from catalog/seed.py — the same rows the data
        migration inserts, so there is no second copy to drift."""
        seed_reference_data(SourceChannel, PlantType, LostReason)
        return {channel.code: channel for channel in SourceChannel.objects.all()}

    def _seed_prices(self, admin: User) -> None:
        today = timezone.localdate()
        for code, description, uom, price, gst, category in PRICE_ITEMS:
            PriceMaster.objects.get_or_create(
                item_code=code,
                defaults={
                    "description": description,
                    "uom": uom,
                    "unit_price": Decimal(price),
                    "gst_rate": Decimal(gst),
                    "category": category,
                    "effective_from": today,
                    "updated_by": admin,
                },
            )

    # ------------------------------------------------------------- enquiries
    def _seed_enquiries(self, users: dict[str, User], channels: dict[str, SourceChannel]) -> int:
        """Five enquiries, each at a different point in the workflow.

        Three are the brief's requirement — one new, one awaiting a site
        report, one already quoted — so a reviewer can open every screen
        without clicking through the whole flow first. The Won and the Lost one
        exist so the dashboard and the Win/Lost lists are not empty on arrival,
        and the created dates are spread so all three ageing buckets appear.
        """
        sales = users["sales@uwcpl.test"]
        dm = users["dm@uwcpl.test"]
        tech = users["tech@uwcpl.test"]
        made = 0

        # 1. NEW and critical, 95 days old -> the 90+ ageing bucket.
        if self._new_customer("Sterling Pharma Pvt. Ltd."):
            enquiry = self._create(
                sales,
                channels["INDIAMART"],
                customer={
                    "name": "Sterling Pharma Pvt. Ltd.",
                    "contact_person": "Ravi Iyer",
                    "phone": "+91 99300 44001",
                    "email": "ravi@sterlingpharma.test",
                    "city": "Pune",
                    "state": "Maharashtra",
                },
                requirement="ETP for a new formulation block, approx 25 KLD. Site survey needed.",
                is_critical=True,
                age_days=95,
            )
            self._backdate_followup(
                enquiry, sales, days_overdue=6, remark="Called, awaiting drawings."
            )
            made += 1

        # 2. Awaiting site-report review, 45 days old -> the 31-90 bucket.
        if self._new_customer("Greenfield Textiles Ltd."):
            enquiry = self._create(
                sales,
                channels["WEBSITE"],
                customer={
                    "name": "Greenfield Textiles Ltd.",
                    "contact_person": "Meera Joshi",
                    "phone": "+91 99300 44002",
                    "email": "meera@greenfieldtex.test",
                    "city": "Surat",
                    "state": "Gujarat",
                },
                requirement="STP 50 KLD for staff quarters. Space is tight; need layout advice.",
                age_days=45,
            )
            stp = PlantType.objects.get(code="STP")
            enquiry_services.classify_enquiry(
                enquiry=enquiry,
                actor=sales,
                enquiry_type=EnquiryType.SITE_VISIT,
                segment=Segment.PLANTS,
                plant_type=stp,
            )
            # No explicit team leader: the routing table picks Rajesh for STP.
            enquiry_services.assign_team_leader(enquiry=enquiry, actor=dm)
            enquiry.refresh_from_db()

            task = fieldwork_services.assign_site_visit(
                enquiry=enquiry,
                actor=enquiry.assigned_tl,
                technician=tech,
                due_date=timezone.localdate() + timedelta(days=2),
                instructions="Measure the pump room and check the discharge point.",
            )
            fieldwork_services.start_task(task=task, actor=tech)
            report = fieldwork_services.create_site_report(
                task=task,
                actor=tech,
                client_uuid=uuid.uuid4(),
                height=Decimal("3.20"),
                width=Decimal("12.50"),
                unit="M",
                erection_location="Behind the boiler house, north-east corner",
                layout_notes=(
                    "Existing drain runs along the west wall. Recommend the equalisation tank "
                    "on the far side to keep the service path clear."
                ),
                water_sample_id="WS-2026-0188",
                captured_at=timezone.now() - timedelta(days=3),
                gps_lat=Decimal("21.170240"),
                gps_lng=Decimal("72.831061"),
            )
            self._attach_photos(report)
            fieldwork_services.submit_report(report=report, actor=tech)
            self._backdate_followup(
                enquiry, sales, days_overdue=1, remark="Survey done, report with TL."
            )
            made += 1

        # 3. Already quoted (direct quotation), 10 days old -> the 0-30 bucket.
        if self._new_customer("Harbour Hotels Group"):
            enquiry = self._create(
                sales,
                channels["WHATSAPP"],
                customer={
                    "name": "Harbour Hotels Group",
                    "contact_person": "Sanjay Rao",
                    "phone": "+91 99300 44003",
                    "email": "sanjay@harbourhotels.test",
                    "city": "Mumbai",
                    "state": "Maharashtra",
                },
                requirement="Softener for the laundry plus a quarterly AMC. Repeat customer.",
                age_days=10,
            )
            enquiry_services.classify_enquiry(
                enquiry=enquiry,
                actor=sales,
                enquiry_type=EnquiryType.DIRECT_QUOTATION,
                segment=Segment.SPARES_SERVICES,
            )
            quotation_services.create_revision(
                enquiry=enquiry,
                actor=sales,
                items=[
                    {"item_code": "SOFT-5KLH", "qty": "2", "discount_pct": "5"},
                    {"item_code": "SERV-AMC-Q", "qty": "4"},
                    {"item_code": "CHEM-CHLORINE", "qty": "6"},
                ],
                valid_until=timezone.localdate() + timedelta(days=21),
                terms="50% advance, balance against delivery. Freight extra.",
            )
            self._backdate_followup(enquiry, sales, days_overdue=0, remark="Quotation V1 emailed.")
            made += 1

        # 4. Won — so the Win list and the dashboard are populated on arrival.
        if self._new_customer("Deccan Sugar Mills"):
            enquiry = self._create(
                sales,
                channels["PHONE"],
                customer={
                    "name": "Deccan Sugar Mills",
                    "contact_person": "Prakash Shetty",
                    "phone": "+91 99300 44004",
                    "city": "Belgaum",
                    "state": "Karnataka",
                },
                requirement="RO plant 10 KL/hr for the boiler feed line.",
                age_days=60,
            )
            enquiry_services.classify_enquiry(
                enquiry=enquiry,
                actor=sales,
                enquiry_type=EnquiryType.DIRECT_QUOTATION,
                segment=Segment.PLANTS,
                plant_type=PlantType.objects.get(code="RO"),
            )
            quotation_services.create_revision(
                enquiry=enquiry,
                actor=sales,
                items=[{"item_code": "RO-10KLH", "qty": "1", "discount_pct": "3"}],
                valid_until=timezone.localdate() + timedelta(days=15),
            )
            enquiry_services.mark_won(
                enquiry=enquiry,
                actor=sales,
                po_amount=Decimal("1115325.00"),
                order_date=timezone.localdate() - timedelta(days=12),
            )
            made += 1

        # 5. Lost — so the Lost list and the conversion rate are meaningful.
        if self._new_customer("Konkan Beverages LLP"):
            enquiry = self._create(
                sales,
                channels["TRADEINDIA"],
                customer={
                    "name": "Konkan Beverages LLP",
                    "contact_person": "Nilesh Kadam",
                    "phone": "+91 99300 44005",
                    "city": "Ratnagiri",
                    "state": "Maharashtra",
                },
                requirement="Antiscalant supply contract for the year.",
                age_days=40,
            )
            enquiry_services.classify_enquiry(
                enquiry=enquiry,
                actor=sales,
                enquiry_type=EnquiryType.DIRECT_QUOTATION,
                segment=Segment.CHEMICALS,
            )
            quotation_services.create_revision(
                enquiry=enquiry,
                actor=sales,
                items=[{"item_code": "CHEM-ANTISCAL", "qty": "1200"}],
            )
            enquiry_services.mark_lost(
                enquiry=enquiry,
                actor=sales,
                lost_reason=LostReason.objects.get(code="PRICE"),
                comment="Competitor quoted 8% lower on the annual contract.",
            )
            made += 1

        return made

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _new_customer(name: str) -> bool:
        """Idempotency guard: skip an enquiry whose demo customer already has one."""
        return not Enquiry.objects.filter(customer__name=name).exists()

    def _create(self, sales, channel, *, customer, requirement, age_days, is_critical=False):
        enquiry = enquiry_services.create_enquiry(
            actor=sales,
            customer=enquiry_services.get_or_create_customer(actor=sales, data=customer),
            source=channel,
            requirement=requirement,
            is_critical=is_critical,
        )
        # created_at is auto_now_add, so backdating has to be an UPDATE. Only
        # the seed does this; the ageing buckets need a spread of dates.
        created = timezone.now() - timedelta(days=age_days)
        Enquiry.objects.filter(pk=enquiry.pk).update(created_at=created)
        enquiry.created_at = created
        return enquiry

    @staticmethod
    def _backdate_followup(enquiry, actor, *, days_overdue: int, remark: str) -> None:
        """Seed an overdue follow-up.

        log_followup() refuses a past next date — correctly, since a user
        should never schedule one. The seed writes the row directly so the
        follow-up screen has genuinely overdue items to show.
        """
        due = timezone.localdate() - timedelta(days=days_overdue)
        FollowUp.objects.create(
            enquiry=enquiry, remark=remark, next_follow_up_date=due, created_by=actor
        )
        Enquiry.objects.filter(pk=enquiry.pk).update(next_follow_up_date=due)

    def _attach_photos(self, report) -> None:
        palettes = [
            ((38, 70, 83), (42, 157, 143)),
            ((233, 196, 106), (231, 111, 81)),
        ]
        for index, (base, band) in enumerate(palettes):
            key = f"site-photos/{report.task.enquiry.code}/seed-{index + 1}.png"
            if not default_storage.exists(key):
                default_storage.save(key, ContentFile(_png(640, 400, base, band)))
            SitePhoto.objects.get_or_create(
                report=report,
                sort_order=index,
                defaults={
                    "client_uuid": uuid.uuid4(),
                    "storage_key": key,
                    "taken_at": timezone.now() - timedelta(days=3),
                    "gps_lat": Decimal("21.170240"),
                    "gps_lng": Decimal("72.831061"),
                },
            )

    def _print_credentials(self, password: str) -> None:
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Demo logins (all share one password)"))
        self.stdout.write(f"  {'email':<26}{'role':<16}name")
        self.stdout.write(f"  {'-' * 24:<26}{'-' * 14:<16}{'-' * 16}")
        for email, full_name, role, _phone, _is_admin in USERS:
            self.stdout.write(f"  {email:<26}{role:<16}{full_name}")
        self.stdout.write("")
        self.stdout.write(self.style.WARNING(f"  password: {password}"))
        self.stdout.write("  web app:  http://localhost:5173")
        self.stdout.write("  api docs: http://localhost:8000/api/docs/")
        self.stdout.write("  admin:    http://localhost:8000/admin/  (admin@uwcpl.test only)")
