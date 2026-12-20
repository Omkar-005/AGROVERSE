from django.core.management.base import BaseCommand

from core import notifications


class Command(BaseCommand):
    help = "Delete notifications that were read more than --days days ago (default 90)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=notifications.RETENTION_DAYS)

    def handle(self, *args, **opts):
        n = notifications.delete_old_read(opts["days"])
        self.stdout.write(f"deleted {n} read notifications older than {opts['days']} days")
