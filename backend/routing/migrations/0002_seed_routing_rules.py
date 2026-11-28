"""Seed the nine routing rules.

A data migration rather than a fixture, so a bare `manage.py migrate` already
leaves the system able to route — a fresh clone does not need `seed_demo` just
to classify an enquiry.

The row definitions live in routing/seed.py and are shared with `seed_demo`,
which re-runs the same function after the demo users exist so the team-leader
rows can be linked to actual people. Both passes are idempotent.
"""

from django.db import migrations

from routing.seed import seed_routing_rules


def forwards(apps, _schema_editor) -> None:
    seed_routing_rules(
        apps.get_model("routing", "RoutingRule"),
        apps.get_model("catalog", "PlantType"),
        apps.get_model("accounts", "User"),
    )


def backwards(apps, _schema_editor) -> None:
    apps.get_model("routing", "RoutingRule").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("routing", "0001_initial"),
        # Plant types must exist before the plant-specific rules can point at them.
        ("catalog", "0002_seed_reference_data"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
