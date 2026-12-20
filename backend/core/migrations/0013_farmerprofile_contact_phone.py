from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0012_no_phone_no_otp")]

    operations = [
        migrations.AddField(
            model_name="farmerprofile",
            name="contact_phone",
            field=models.CharField(blank=True, default="", max_length=10),
        ),
        migrations.AddConstraint(
            model_name="farmerprofile",
            constraint=models.CheckConstraint(
                condition=models.Q(("contact_phone", ""), ("contact_phone__regex", "^[6-9][0-9]{9}$"), _connector="OR"),
                name="farmerprofile_contact_phone_mobile",
            ),
        ),
    ]
