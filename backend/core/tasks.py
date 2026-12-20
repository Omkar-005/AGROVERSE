from celery import shared_task

from . import notifications


@shared_task(name="core.tasks.delete_old_read_notifications")
def delete_old_read_notifications() -> int:
    """Delete notifications read more than 90 days ago. Unread ones are never deleted."""
    return notifications.delete_old_read()
