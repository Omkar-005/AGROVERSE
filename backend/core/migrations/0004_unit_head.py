from django.db import migrations


def seed(apps, schema_editor):
    Unit = apps.get_model("core", "Unit")
    Unit.objects.get_or_create(
        code="head", defaults={"name": "Head (worker)", "dimension": "count", "to_base": "1"}
    )


class Migration(migrations.Migration):
    dependencies = [("core", "0003_idempotency")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
