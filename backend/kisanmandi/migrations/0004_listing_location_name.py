from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kisanmandi", "0003_order_payable_delete_paymentrecord")]

    operations = [
        migrations.AddField(
            model_name="listing",
            name="location_name",
            field=models.CharField(blank=True, default="", max_length=160),
        ),
    ]
