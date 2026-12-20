"""Demo marketplace data for kisanmandi, on top of `seed_demo`.

Lives in this module (not in core's seed_demo) because core must never import a module app.
Idempotent. Everything is flagged is_demo_data=True. Run after `seed_demo`:
    python manage.py seed_market
"""

import time
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import FPO, FPOMembership, Unit, User
from kisanmandi import services
from kisanmandi.models import Crop, Listing, ListingPhoto, ProcurementRequirement, SaleLot
from kisanmandi.placenames import reverse_name

TAG = "Demo listing"
# (quantity in quintal, price per quintal) for the FPO members who granted manage consent.
FPO_ONION = [
    ("12", "1780.00"),
    ("8", "1800.00"),
    ("15", "1760.00"),
    ("6", "1820.00"),
    ("10", "1790.00"),
]
# What each contributes to the demo lot (kept below the listing quantity so some stays unlocked).
LOT_SHARES = ["10", "6", "12", "5"]


def _demo_photo() -> bytes:
    """A plain green card that says DEMO PHOTO: it can never be mistaken for a real photo."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (480, 360), (47, 125, 50))
    ImageDraw.Draw(img).text((170, 170), "DEMO PHOTO", fill=(255, 255, 255))
    out = BytesIO()
    img.save(out, "JPEG", quality=70)
    return out.getvalue()


def ensure_demo_photo(listing: Listing) -> None:
    """Every open listing needs a photo (D-12); the seed path attaches a marked demo photo."""
    if listing.photos.exists():
        return
    photo = ListingPhoto(listing=listing, original_name="demo-photo.jpg", content_type="image/jpeg")
    photo.image.save("demo-photo.jpg", ContentFile(_demo_photo()), save=False)
    photo.save()


def ensure_place_name(listing: Listing) -> None:
    """Buyers see a place name, not coordinates. Best effort: no network means no name."""
    if listing.location_name:
        return
    name = reverse_name(listing.location.y, listing.location.x)
    time.sleep(1.1)  # Nominatim public-server policy: one request a second
    if name:
        listing.location_name = name
        listing.save(update_fields=["location_name", "updated_at"])


class Command(BaseCommand):
    help = "Seed demo listings, one open FPO sale lot with contributions, and one requirement."

    @transaction.atomic
    def handle(self, *args, **opts):
        fpo = FPO.objects.filter(registration_number="DEMO-FPO-0001").first()
        if not fpo:
            raise CommandError("Run `manage.py seed_demo` first.")
        onion, quintal = Crop.objects.get(code="onion"), Unit.objects.get(code="quintal")
        members = list(
            FPOMembership.objects.filter(
                fpo=fpo, consent_granted=True, scope=FPOMembership.SCOPE_MANAGE
            )
            .select_related("farmer__user")
            .order_by("created_at")[: len(FPO_ONION)]
        )
        listings = []
        for m, (qty, price) in zip(members, FPO_ONION, strict=False):
            farm = m.farmer.farms.first()
            listing = Listing.objects.filter(farmer=m.farmer, crop=onion, description=TAG).first()
            if not listing:
                listing = Listing.objects.create(
                    farmer=m.farmer, farm=farm, crop=onion, unit=quintal, grade="B",
                    quantity=Decimal(qty), price_per_unit=Decimal(price),
                    available_from=date.today(), location=farm.location if farm else fpo.location,
                    description=TAG, status=Listing.OPEN, is_demo_data=True,
                )  # fmt: skip
            ensure_demo_photo(listing)
            ensure_place_name(listing)
            listings.append(listing)

        lot = SaleLot.objects.filter(fpo=fpo, status=SaleLot.OPEN, title="Nashik onion lot").first()
        if not lot:
            lot = services.create_lot(fpo, onion, quintal, "Nashik onion lot", "1800.00")
            lot.is_demo_data = True
            lot.save(update_fields=["is_demo_data", "updated_at"])
            for listing, share in zip(listings, LOT_SHARES, strict=False):
                # Cap at what is still unsold, so re-running after orders were placed still works.
                listing.refresh_from_db()
                share = min(Decimal(share), listing.quantity - listing.committed_quantity)
                if share > 0:
                    services.contribute_to_lot(lot.pk, listing.pk, share, fpo.admin)

        buyer = User.objects.filter(role__code="agri_buyer").order_by("phone").first()
        if (
            buyer
            and not ProcurementRequirement.objects.filter(buyer=buyer, is_demo_data=True).exists()
        ):
            ProcurementRequirement.objects.create(
                buyer=buyer, crop=onion, quantity=Decimal("40"), unit=quintal,
                max_price_per_unit=Decimal("1850.00"), min_grade="C",
                needed_by=date.today() + timedelta(days=30),
                location=fpo.location, radius_km=100, is_demo_data=True,
            )  # fmt: skip
        self.stdout.write(f"seed_market: {len(listings)} listings, lot {lot.pk}")
