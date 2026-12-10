from django.db import migrations


def seed(apps, schema_editor):
    Category = apps.get_model("khetisadhan", "ResourceCategory")
    Category.objects.get_or_create(
        code="transport_vehicle", defaults={"name": "Transport vehicle", "kind": "machinery"}
    )


class Migration(migrations.Migration):
    dependencies = [("khetisadhan", "0005_rate_unit_head_day")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
