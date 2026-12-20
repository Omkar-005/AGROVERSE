"""Seed the Nashik demo dataset. Every record is flagged is_demo_data=True.

Names are generic ("Demo Farmer 007") on purpose: no real person or company is imitated.
Idempotent: re-running changes nothing. `--reset` removes all demo data first.
"""

import random
from decimal import Decimal

from django.contrib.gis.geos import LinearRing, Point, Polygon
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import (
    FPO,
    Farm,
    FarmerProfile,
    FPOMembership,
    MembershipConsentLog,
    Role,
    Unit,
    User,
)

# Approximate centres of Nashik district talukas (lng, lat). Public geographic facts.
TALUKAS = {
    "Nashik": (73.7898, 19.9975),
    "Sinnar": (74.0003, 19.8467),
    "Niphad": (74.1167, 20.0833),
    "Dindori": (73.8333, 20.2000),
    "Igatpuri": (73.5600, 19.6954),
    "Trimbakeshwar": (73.5309, 19.9326),
}
IRRIGATION = ["drip", "canal", "well", "borewell", "rainfed"]

PHONE_BASE = {
    "farmer": 9000000000,
    "fpo": 9100000000,
    "agri_buyer": 9200000000,
    "industrial_buyer": 9300000000,
    "machinery_provider": 9400000000,
    "labour_provider": 9500000000,
    "platform_admin": 9600000000,
}
LABELS = {
    "farmer": "Demo Farmer",
    "fpo": "Demo FPO Admin",
    "agri_buyer": "Demo Agri Buyer",
    "industrial_buyer": "Demo Industrial Buyer",
    "machinery_provider": "Demo Machinery Provider",
    "labour_provider": "Demo Labour Group",
    "platform_admin": "Demo Platform Admin",
}
# Short role names so "demo_<role>_<n>" stays within the 20 character username limit.
USERNAME_ROLE = {
    "farmer": "farmer",
    "fpo": "fpo",
    "agri_buyer": "buyer",
    "industrial_buyer": "industry",
    "machinery_provider": "machine",
    "labour_provider": "labour",
    "platform_admin": "admin",
}
COUNTS = {
    "farmer": 100,
    "fpo": 1,
    "agri_buyer": 3,
    "industrial_buyer": 2,
    "machinery_provider": 5,
    "labour_provider": 4,
    "platform_admin": 1,
}


class Command(BaseCommand):
    help = "Create the Nashik demo dataset (all records flagged is_demo_data)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="delete existing demo data first")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            FPO.objects.filter(is_demo_data=True).delete()
            User.objects.filter(is_demo_data=True).delete()
        rng = random.Random(20260101)  # deterministic
        roles = {r.code: r for r in Role.objects.all()}
        acre = Unit.objects.get(code="acre")

        users: dict[str, list[User]] = {}
        for code, n in COUNTS.items():
            users[code] = [self._user(roles[code], code, i) for i in range(1, n + 1)]

        farmers = []
        for i, user in enumerate(users["farmer"]):
            taluka = list(TALUKAS)[i % len(TALUKAS)]
            profile, _ = FarmerProfile.objects.get_or_create(
                user=user, defaults={"is_demo_data": True}
            )
            if profile.farms.exists():
                farmers.append(profile)
                continue
            total = Decimal("0")
            for f in range(1 + (i % 3 == 0)):
                area = Decimal(rng.randint(5, 100)) / 10  # 0.5 - 10.0 acres
                total += area
                lng0, lat0 = TALUKAS[taluka]
                lng = round(lng0 + rng.uniform(-0.05, 0.05), 6)
                lat = round(lat0 + rng.uniform(-0.05, 0.05), 6)
                boundary = None
                if rng.random() < 0.3:
                    d = 0.0015
                    boundary = Polygon(
                        LinearRing(
                            (lng - d, lat - d),
                            (lng + d, lat - d),
                            (lng + d, lat + d),
                            (lng - d, lat + d),
                            (lng - d, lat - d),
                            srid=4326,
                        ),
                        srid=4326,
                    )
                Farm.objects.create(
                    owner=profile,
                    name=f"Demo plot {f + 1}",
                    location=Point(lng, lat, srid=4326),
                    boundary=boundary,
                    area=area,
                    area_unit=acre,
                    irrigation_source=rng.choice(IRRIGATION),
                    is_demo_data=True,
                )
            profile.village = taluka
            profile.district = "Nashik"
            profile.land_area = total
            profile.land_area_unit = acre
            profile.save()
            farmers.append(profile)

        self._seed_fpo(users["fpo"][0], farmers)

        self.stdout.write(self.style.SUCCESS("Demo data ready:"))
        for code in COUNTS:
            n = User.objects.filter(role__code=code, is_demo_data=True).count()
            self.stdout.write(f"  {code:20s} {n}")
        self.stdout.write(f"  {'farms':20s} {Farm.objects.filter(is_demo_data=True).count()}")

    def _user(self, role, code, i) -> User:
        phone = f"+91{PHONE_BASE[code] + i}"
        user, created = User.objects.get_or_create(
            phone=phone,
            defaults={
                "role": role,
                "name": f"{LABELS[code]} {i:03d}" if code == "farmer" else f"{LABELS[code]} {i}",
                "is_demo_data": True,
                "preferred_language": "mr" if code == "farmer" else "en",
                "username": f"demo_{USERNAME_ROLE[code]}_{i}",
            },
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        elif user.username is None:
            user.username = f"demo_{USERNAME_ROLE[code]}_{i}"
            user.save(update_fields=["username"])
        return user

    def _seed_fpo(self, admin: User, farmers: list[FarmerProfile]) -> None:
        fpo, _ = FPO.objects.get_or_create(
            registration_number="DEMO-FPO-0001",
            defaults={
                "name": "Demo Nashik Farmers' FPO",
                "admin": admin,
                "location": Point(*TALUKAS["Nashik"], srid=4326),
                "is_demo_data": True,
            },
        )
        now = timezone.now()
        for i, farmer in enumerate(farmers):
            m, created = FPOMembership.objects.get_or_create(
                fpo=fpo, farmer=farmer, defaults={"is_demo_data": True}
            )
            if not created:
                continue
            self._log(m, "invited", admin)
            if i < 60:  # consent granted: 40 read, 20 manage
                m.scope = FPOMembership.SCOPE_MANAGE if i < 20 else FPOMembership.SCOPE_READ
                m.consent_granted, m.consent_granted_at = True, now
                m.save()
                self._log(m, "granted", farmer.user)
            if 60 <= i < 65:  # granted, then revoked: shows preserved history
                m.consent_granted, m.consent_granted_at = True, now
                m.save()
                self._log(m, "granted", farmer.user)
                m.consent_granted, m.consent_revoked_at = False, now
                m.save()
                self._log(m, "revoked", farmer.user)
            # the rest stay invited, consent pending

    @staticmethod
    def _log(m, action, actor):
        MembershipConsentLog.objects.create(
            membership=m, action=action, scope=m.scope, actor=actor, is_demo_data=True
        )
