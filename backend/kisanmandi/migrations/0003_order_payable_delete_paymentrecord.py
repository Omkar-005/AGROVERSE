"""Move order payments onto the shared core ledger, then drop the old table.

Each order that has payment records gets a Payable whose total is the order total; the records are
copied with their ids and timestamps. `amount_paid` is not set here: the trigger from core 0006
maintains it as the rows are inserted, and the CHECK would refuse legacy data that overpays."""

import django.db.models.deletion
from django.db import migrations, models


def copy_payments(apps, schema_editor):
    Order = apps.get_model("kisanmandi", "Order")
    Old = apps.get_model("kisanmandi", "PaymentRecord")
    Payable = apps.get_model("core", "Payable")
    New = apps.get_model("core", "Payment")
    for order in Order.objects.filter(payments__isnull=False).distinct():
        payable = Payable.objects.create(
            kind="order", total_amount=order.total_amount, is_demo_data=order.is_demo_data
        )
        Order.objects.filter(pk=order.pk).update(payable=payable)
        for p in Old.objects.filter(order=order).order_by("created_at"):
            row = New.objects.create(
                id=p.id, payable=payable, amount=p.amount, method=p.method,
                upi_reference=p.upi_reference, declared_by_id=p.declared_by_id,
                acknowledged_at=p.acknowledged_at, acknowledged_by_id=p.acknowledged_by_id,
                is_demo_data=p.is_demo_data,
            )  # fmt: skip
            New.objects.filter(pk=row.pk).update(created_at=p.created_at, updated_at=p.updated_at)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_payment_trigger"),
        ("kisanmandi", "0002_seed_crops"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="payable",
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="order", to="core.payable",
            ),
        ),
        migrations.RunPython(copy_payments, noop),
        migrations.DeleteModel(name="PaymentRecord"),
    ]
