from django.db import migrations


def withdraw(apps, schema_editor):
    apps.get_model("core", "Role").objects.filter(code="industrial_buyer").update(self_service=False)


def restore(apps, schema_editor):
    apps.get_model("core", "Role").objects.filter(code="industrial_buyer").update(self_service=True)


class Migration(migrations.Migration):
    dependencies = [("core", "0008_farmerprofile_operational_area_and_more")]
    operations = [migrations.RunPython(withdraw, restore)]
