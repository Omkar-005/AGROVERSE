"""Add the missing ledger entry for orders whose advance was marked received before advances were
linked to the payment ledger. Safe to run again: an order that already has its advance entry is
left alone, and an order with no room for it is reported and skipped (never forced)."""

from django.core.management.base import BaseCommand

from kisanmandi import services
from kisanmandi.models import Order


class Command(BaseCommand):
    help = "Create the one payment-ledger entry for every advance already marked received."

    def handle(self, *args, **options):
        added = already = skipped = 0
        qs = Order.objects.filter(advance_received_at__isnull=False, advance_amount__gt=0)
        for order in qs.select_related("payable").prefetch_related("lines__listing__farmer__user"):
            farmers = {line.listing.farmer.user for line in order.lines.all()}
            if len(farmers) != 1:
                skipped += 1
                self.stderr.write(f"skipped {order.pk}: not a single farmer")
                continue
            try:
                from django.db import transaction

                with transaction.atomic():
                    locked = Order.objects.select_for_update().get(pk=order.pk)
                    _, created = services.ensure_advance_entry(locked, farmers.pop())
            except services.MarketConflict as exc:
                skipped += 1
                self.stderr.write(f"skipped {order.pk}: {exc}")
                continue
            added += created
            already += not created
        self.stdout.write(f"added {added}, already had it {already}, skipped {skipped}")
