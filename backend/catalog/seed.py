"""Reference data, defined once.

Same pattern as routing/seed.py: the rows live here, and both the data
migration and `seed_demo` call the same function. The dropdowns therefore work
after a bare `manage.py migrate`, and `seed_demo` can be re-run without
creating duplicates.
"""

from __future__ import annotations

# (code, label, sort_order) — the brief's nine enquiry sources.
SOURCE_CHANNELS: list[tuple[str, str, int]] = [
    ("EMAIL", "Email", 10),
    ("WHATSAPP", "WhatsApp", 20),
    ("PHONE", "Phone", 30),
    ("INDIAMART", "IndiaMART", 40),
    ("TRADEINDIA", "TradeIndia", 50),
    ("GMB", "Google My Business", 60),
    ("WEBSITE", "Website", 70),
    ("SOCIAL", "Social Media", 80),
    ("TENDER", "Tender", 90),
]

PLANT_TYPES: list[tuple[str, str]] = [
    ("STP", "Sewage Treatment Plant"),
    ("ETP", "Effluent Treatment Plant"),
    ("DM", "Demineralisation Plant"),
    ("RO", "Reverse Osmosis Plant"),
    ("SOFTENER", "Water Softener"),
    ("WTP", "Water Treatment Plant"),
]

LOST_REASONS: list[tuple[str, str]] = [
    ("PRICE", "Price too high"),
    ("COMPETITOR", "Lost to competitor"),
    ("BUDGET", "Budget withdrawn"),
    ("TIMELINE", "Timeline not acceptable"),
    ("NO_RESPONSE", "Customer stopped responding"),
]


def seed_reference_data(SourceChannel, PlantType, LostReason) -> None:
    """Create the lookup rows if they are absent, leaving edited labels alone.

    Model classes are arguments so the data migration can pass its historical
    models.
    """
    for code, label, order in SOURCE_CHANNELS:
        SourceChannel.objects.get_or_create(
            code=code, defaults={"label": label, "sort_order": order, "is_active": True}
        )
    for code, label in PLANT_TYPES:
        PlantType.objects.get_or_create(code=code, defaults={"label": label, "is_active": True})
    for code, label in LOST_REASONS:
        LostReason.objects.get_or_create(code=code, defaults={"label": label, "is_active": True})
