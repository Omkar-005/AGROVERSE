"""Reference crops (ordinary produce names, not government data). Deterministic ids."""

import uuid

from django.db import migrations

NAMESPACE = uuid.UUID("5d0e6c0e-8a52-4a4e-9b7e-0a6f6e1c1a01")
CROPS = [
    ("onion", "Onion"),
    ("tomato", "Tomato"),
    ("potato", "Potato"),
    ("grapes", "Grapes"),
    ("pomegranate", "Pomegranate"),
    ("banana", "Banana"),
    ("wheat", "Wheat"),
    ("maize", "Maize"),
    ("soybean", "Soybean"),
    ("sugarcane", "Sugarcane"),
]


def seed(apps, schema_editor):
    Crop = apps.get_model("kisanmandi", "Crop")
    for code, name in CROPS:
        Crop.objects.update_or_create(
            code=code, defaults={"id": uuid.uuid5(NAMESPACE, f"crop:{code}"), "name": name}
        )


class Migration(migrations.Migration):
    dependencies = [("kisanmandi", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
