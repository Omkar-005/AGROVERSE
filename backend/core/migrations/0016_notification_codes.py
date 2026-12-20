import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def drop_old_rows(apps, schema_editor):
    """Old rows hold finished English text and the old kind codes. Keep only the scheme notices
    (the schemes banner reads them); the rest are stale and cannot be shown in mr/hi."""
    Notification = apps.get_model("core", "Notification")
    Notification.objects.exclude(kind="schemes.newly_eligible").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0015_payment_is_advance_db_default"),
    ]

    operations = [
        migrations.RunPython(drop_old_rows, migrations.RunPython.noop),
        migrations.RenameField("notification", "user", "recipient"),
        migrations.RenameField("notification", "payload", "params"),
        migrations.RemoveField("notification", "title"),
        migrations.RemoveField("notification", "body"),
        migrations.AddField(
            "notification",
            "link_type",
            models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            "notification",
            "link_id",
            models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            "notification",
            "source_event",
            models.UUIDField(blank=True, null=True),
        ),
        migrations.AlterField(
            "notification",
            "recipient",
            models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="notifications",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddIndex(
            "notification",
            models.Index(
                condition=models.Q(("read_at__isnull", True)),
                fields=["recipient", "created_at"],
                name="notif_unread_idx",
            ),
        ),
        migrations.AddConstraint(
            "notification",
            models.UniqueConstraint(
                condition=models.Q(("source_event__isnull", False)),
                fields=("source_event", "recipient"),
                name="notification_once_per_event",
            ),
        ),
    ]
