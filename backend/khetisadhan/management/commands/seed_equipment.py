"""Demo machinery and storage around Nashik, owned by the seeded demo providers.

Run after `seed_demo`. Idempotent. Everything is flagged is_demo_data=True. Rates are illustrative
demo numbers, not market prices.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.management.commands.seed_demo import TALUKAS
from core.models import Unit, User
from khetisadhan.models import AvailabilityWindow, Resource, ResourceCategory

# (category, name, rate, rate_unit, capacity in tonne or None)
CATALOGUE = [
    ("tractor", "Mahindra 575 tractor", "600.00", "hour", None),
    ("tractor", "Sonalika 60 tractor", "550.00", "hour", None),
    ("harvester", "Combine harvester (wheat)", "1800.00", "hour", None),
    ("rotavator", "Rotavator 7 ft", "450.00", "hour", None),
    ("sprayer", "Boom sprayer 600 L", "350.00", "hour", None),
    ("drone", "Spraying drone 10 L", "900.00", "hour", None),
    ("thresher", "Multi-crop thresher", "500.00", "hour", None),
    ("transport_vehicle", "Pickup truck (1.5 t)", "900.00", "day", None),
    ("cold_storage", "Cold room, Nashik MIDC", "40.00", "day", "120"),
    ("warehouse", "Dry warehouse, Sinnar", "25.00", "day", "300"),
    # A crew of 15: capacity is the crew size, priced per worker per day, owned by labour.
    ("harvest_labour", "Harvest crew of 15", "400.00", "head_day", "15"),
    ("harvest_labour", "Demo harvest crew, Sinnar", "420.00", "head_day", "12"),
    ("harvest_labour", "Demo harvest crew, Niphad", "410.00", "head_day", "10"),
    ("harvest_labour", "Demo harvest crew, Dindori", "430.00", "head_day", "14"),
]


class Command(BaseCommand):
    help = "Seed demo machinery and storage with a week of availability."

    @transaction.atomic
    def handle(self, *args, **opts):
        providers = list(User.objects.filter(role__code="machinery_provider").order_by("phone"))
        crews = list(User.objects.filter(role__code="labour_provider").order_by("phone"))
        if not providers or not crews:
            raise CommandError("Run `manage.py seed_demo` first.")
        tonne, head = Unit.objects.get(code="tonne"), Unit.objects.get(code="head")
        talukas = list(TALUKAS.values())
        made = 0
        for i, (cat, name, rate, rate_unit, cap) in enumerate(CATALOGUE):
            labour = cat == "harvest_labour"
            owner = crews[i % len(crews)] if labour else providers[i % len(providers)]
            lng, lat = talukas[i % len(talukas)]
            resource, created = Resource.objects.get_or_create(
                owner=owner,
                name=name,
                defaults=dict(
                    category=ResourceCategory.objects.get(code=cat),
                    location=Point(lng + 0.01 * (i % 3), lat + 0.01 * (i % 2), srid=4326),
                    district="Nashik",
                    rate=Decimal(rate),
                    rate_unit=rate_unit,
                    capacity_quantity=Decimal(cap) if cap else None,
                    capacity_unit=(head if labour else tonne) if cap else None,
                    description="Demo resource. Not a real listing.",
                    is_demo_data=True,
                ),
            )
            made += created
            if created:  # bookable every day for the next 14 days, 06:00 to 18:00 local
                day = timezone.localtime().replace(hour=6, minute=0, second=0, microsecond=0)
                for d in range(1, 15):
                    AvailabilityWindow.objects.create(
                        resource=resource,
                        starts_at=day + timedelta(days=d),
                        ends_at=day + timedelta(days=d, hours=12),
                        is_demo_data=True,
                    )
        self.stdout.write(f"seed_equipment: {made} new resources")
