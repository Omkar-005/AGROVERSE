from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("core", "0013_farmerprofile_contact_phone")]

    operations = [
        migrations.AddField(
            model_name="payment",
            name="is_advance",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name="payment",
            name="method",
            field=models.CharField(
                choices=[
                    ("upi", "UPI"), ("cash", "Cash"), ("bank", "Bank transfer"),
                    ("direct", "Paid directly"),
                ],
                max_length=10,
            ),
        ),
        migrations.AddConstraint(
            model_name="payment",
            constraint=models.UniqueConstraint(
                condition=Q(is_advance=True), fields=("payable",), name="payment_one_advance"
            ),
        ),
    ]
