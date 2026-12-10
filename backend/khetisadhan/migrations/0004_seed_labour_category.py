from django.db import migrations


def seed(apps, schema_editor):
    Category = apps.get_model("khetisadhan", "ResourceCategory")
    Category.objects.get_or_create(
        code="harvest_labour", defaults={"name": "Harvest labour crew", "kind": "labour"}
    )


class Migration(migrations.Migration):
    dependencies = [("khetisadhan", "0003_booking_needs_reconfirmation_and_more")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
