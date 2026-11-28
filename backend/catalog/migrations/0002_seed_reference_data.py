"""Seed the nine source channels, six plant types and five lost reasons.

Reference data belongs in a migration: it is part of the schema's meaning, and
a dropdown that is empty until someone remembers to run a seed command is a
broken form. Demo *business* data (users, prices, sample enquiries) stays in
`seed_demo`, which is a different kind of thing.
"""

from django.db import migrations

from catalog.seed import seed_reference_data


def forwards(apps, _schema_editor) -> None:
    seed_reference_data(
        apps.get_model("catalog", "SourceChannel"),
        apps.get_model("catalog", "PlantType"),
        apps.get_model("catalog", "LostReason"),
    )


def backwards(apps, _schema_editor) -> None:
    for model in ("SourceChannel", "PlantType", "LostReason"):
        apps.get_model("catalog", model).objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunPython(forwards, backwards)]
