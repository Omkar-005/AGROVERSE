"""Give every listing without a place name one, by reverse geocoding its map point.

    python manage.py name_listing_locations

One request a second (Nominatim public-server policy). Safe to re-run: only unnamed listings are
touched. A listing whose lookup fails stays unnamed and is reported.
"""

import time

from django.core.management.base import BaseCommand

from kisanmandi.models import Listing
from kisanmandi.placenames import reverse_name


class Command(BaseCommand):
    help = "Fill in Listing.location_name from the map point, for listings that have none."

    def handle(self, *args, **opts):
        named = failed = 0
        for listing in Listing.objects.filter(location_name="").order_by("created_at"):
            name = reverse_name(listing.location.y, listing.location.x)
            if name:
                listing.location_name = name
                listing.save(update_fields=["location_name", "updated_at"])
                named += 1
            else:
                failed += 1
            time.sleep(1.1)
        self.stdout.write(f"named {named}, could not name {failed}")
