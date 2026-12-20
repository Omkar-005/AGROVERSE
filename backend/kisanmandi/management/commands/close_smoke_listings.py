from django.core.management.base import BaseCommand
from django.db.models import Q

from kisanmandi import services
from kisanmandi.models import Listing

# scripts/smoke_prod.py publishes a listing with this description, as a farmer named "Smoke ...".
SMOKE_DESCRIPTION = "smoke test listing"
SMOKE_NAME_PREFIX = "Smoke "


def smoke_listings():
    return Listing.objects.filter(
        Q(description=SMOKE_DESCRIPTION) | Q(farmer__user__name__startswith=SMOKE_NAME_PREFIX)
    )


class Command(BaseCommand):
    help = (
        "Close the listings left behind by scripts/smoke_prod.py and mark them demo data, so a "
        "buyer never sees them as real produce. Uses the app's own close action. Safe to run "
        "again: a listing already closed and marked is left alone."
    )

    def handle(self, *args, **opts):
        closed = already = marked = skipped = 0
        for listing in smoke_listings():
            if listing.status == Listing.CLOSED:
                already += 1
            else:
                try:
                    services.close_listing(listing)
                    closed += 1
                except services.MarketConflict as exc:  # e.g. it sits in an open sale lot
                    skipped += 1
                    self.stderr.write(f"could not close {listing.pk}: {exc}")
            if not listing.is_demo_data:
                Listing.objects.filter(pk=listing.pk).update(is_demo_data=True)
                marked += 1
        self.stdout.write(
            f"closed {closed}, already closed {already}, marked demo {marked}, skipped {skipped}"
        )
