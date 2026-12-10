from django.db import migrations

# Catalogue categories (reference data, not demo data). Names are English fallbacks; the UI
# translates by `code` (resourceCategories.<code>).
CATEGORIES = [
    ("tractor", "Tractor", "machinery"),
    ("harvester", "Combine harvester", "machinery"),
    ("rotavator", "Rotavator", "machinery"),
    ("sprayer", "Sprayer", "machinery"),
    ("thresher", "Thresher", "machinery"),
    ("drone", "Spraying drone", "machinery"),
    ("cold_storage", "Cold storage", "storage"),
    ("warehouse", "Warehouse", "storage"),
]


def seed(apps, schema_editor):
    Category = apps.get_model("khetisadhan", "ResourceCategory")
    for code, name, kind in CATEGORIES:
        Category.objects.get_or_create(code=code, defaults={"name": name, "kind": kind})


class Migration(migrations.Migration):
    dependencies = [("khetisadhan", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
