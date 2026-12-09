"""Reference data every environment needs: the eight roles and the measurement units.

Ids are uuid5 of the code so they are identical on every database. These rows are reference
data, not demo data, so is_demo_data stays False.
"""

import uuid
from decimal import Decimal

from django.db import migrations

NAMESPACE = uuid.UUID("5d0e6c0e-8a52-4a4e-9b7e-0a6f6e1c1a01")

# Duplicated from core.constants on purpose: a migration must not change when constants do.
ROLES = [
    ("farmer", "Farmer", True),
    ("fpo", "Farmer Producer Organisation", True),
    ("agri_buyer", "Agricultural buyer", True),
    ("industrial_buyer", "Industrial buyer", True),
    ("machinery_provider", "Machinery provider", True),
    ("labour_provider", "Labour provider", True),
    ("scheme_admin", "Scheme administrator", False),
    ("platform_admin", "Platform administrator", False),
]
UNITS = [
    ("kg", "Kilogram", "mass", "1"),
    ("quintal", "Quintal", "mass", "100"),
    ("tonne", "Tonne", "mass", "1000"),
    ("litre", "Litre", "volume", "1"),
    ("piece", "Piece", "count", "1"),
    ("acre", "Acre", "area", "4046.856422"),
    ("hectare", "Hectare", "area", "10000"),
    ("hour", "Hour", "time", "1"),
    ("day", "Day", "time", "24"),
]


def seed(apps, schema_editor):
    Role = apps.get_model("core", "Role")
    Unit = apps.get_model("core", "Unit")
    for code, name, self_service in ROLES:
        Role.objects.update_or_create(
            code=code,
            defaults={"id": uuid.uuid5(NAMESPACE, f"role:{code}"), "name": name, "self_service": self_service},
        )
    for code, name, dimension, factor in UNITS:
        Unit.objects.update_or_create(
            code=code,
            defaults={
                "id": uuid.uuid5(NAMESPACE, f"unit:{code}"),
                "name": name,
                "dimension": dimension,
                "to_base": Decimal(factor),
            },
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    # Reverse is a no-op: deleting roles would orphan users (PROTECT).
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
