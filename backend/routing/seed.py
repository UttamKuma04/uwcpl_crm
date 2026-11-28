"""The nine routing rules, defined once.

Two callers share this definition so there is no second copy to drift:

* the data migration, so a bare `manage.py migrate` already has a routing
  table and a fresh clone routes correctly with no manual setup;
* `seed_demo`, which runs after the demo users exist and therefore can fill in
  `assign_to_user` on the team-leader rows.

Both are idempotent.
"""

from __future__ import annotations

TL_RAJESH = "tl.rajesh@uwcpl.test"
TL_SURESH = "tl.suresh@uwcpl.test"

# (segment, plant_type_code, assign_to_role, assign_to_user_email, priority)
#
# The two priority-50 rows with no plant type are the fallbacks. A Plants
# enquiry hits the DESIGN_MANAGER row at classification time (which asks
# without a plant type); the Design Manager's assign-TL step asks *with* the
# plant type and so hits the specific rows above.
ROUTING_RULES: list[tuple[str, str | None, str, str | None, int]] = [
    ("PLANTS", "STP", "TEAM_LEADER", TL_RAJESH, 100),
    ("PLANTS", "ETP", "TEAM_LEADER", TL_RAJESH, 100),
    ("PLANTS", "DM", "TEAM_LEADER", TL_SURESH, 100),
    ("PLANTS", "RO", "TEAM_LEADER", TL_SURESH, 100),
    ("PLANTS", "SOFTENER", "TEAM_LEADER", TL_SURESH, 100),
    ("PLANTS", "WTP", "TEAM_LEADER", TL_SURESH, 100),
    ("PLANTS", None, "DESIGN_MANAGER", None, 50),
    ("CHEMICALS", None, "SALES", None, 50),
    ("SPARES_SERVICES", None, "SALES", None, 50),
]


def seed_routing_rules(RoutingRule, PlantType, User) -> int:
    """Create or update the nine rules. Returns the number of rows touched.

    Model classes are arguments rather than imports so the data migration can
    pass its historical models.
    """
    plant_types = {pt.code: pt.pk for pt in PlantType.objects.all()}
    users = {u.email: u.pk for u in User.objects.all()}

    touched = 0
    for segment, plant_code, role, email, priority in ROUTING_RULES:
        plant_type_id = plant_types.get(plant_code) if plant_code else None
        if plant_code and plant_type_id is None:
            continue  # plant types are seeded first; skip rather than guess
        _, created = RoutingRule.objects.update_or_create(
            segment=segment,
            plant_type_id=plant_type_id,
            assign_to_role=role,
            defaults={
                "assign_to_user_id": users.get(email) if email else None,
                "priority": priority,
                "is_active": True,
            },
        )
        touched += 1 if created else 0
    return touched
