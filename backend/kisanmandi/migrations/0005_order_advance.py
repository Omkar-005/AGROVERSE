from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kisanmandi", "0004_listing_location_name")]

    operations = [
        migrations.AddField(
            model_name="order",
            name="advance_percent",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="order",
            name="advance_amount",
            field=models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12),
        ),
        migrations.AddField(
            model_name="order",
            name="advance_received_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(("advance_percent__gte", 0), ("advance_percent__lte", 50)),
                name="order_advance_percent_0_50",
            ),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(("advance_amount__gte", 0)), name="order_advance_amount_nonneg"
            ),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(("advance_received_at__isnull", True), ("advance_amount__gt", 0), _connector="OR"),
                name="order_advance_received_needs_amount",
            ),
        ),
    ]
