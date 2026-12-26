"""Enrich the existing AGROVERSE demo dataset with connected workflow records.

Run after seed_demo and seed_market. Safe to re-run: it never creates users, changes
credentials, deletes records, or modifies non-demo data. Every row it creates is demo-flagged.
"""

from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import FPO, FarmerProfile, Payment, User
from fasalmitra.models import CropPlan
from kisanmandi import services
from kisanmandi.models import (
    Crop,
    Listing,
    Offer,
    OfferRevision,
    Order,
    OrderEvent,
    OrderLine,
    ProcurementRequirement,
)


class Command(BaseCommand):
    help = "Add crop plans, buyer requirements, and sample paid orders to the demo dataset."

    @transaction.atomic
    def handle(self, *args, **options):
        farmers = list(
            FarmerProfile.objects.filter(is_demo_data=True)
            .select_related("user")
            .prefetch_related("farms")
            .order_by("user__username")
        )
        buyers = list(
            User.objects.filter(
                is_demo_data=True,
                is_active=True,
                role__code="agri_buyer",
                username__in=["demo_buyer_1", "demo_buyer_2"],
            ).order_by("username")
        )
        if not farmers or len(buyers) != 2:
            raise CommandError("Run seed_demo first; both demo agri buyers must exist.")

        onion = Crop.objects.filter(code="onion").first()
        if onion is None:
            raise CommandError("Run seed_market first; the onion crop catalogue is missing.")
        fpo = FPO.objects.filter(is_demo_data=True, registration_number="DEMO-FPO-0001").first()
        if fpo is None or fpo.location is None:
            raise CommandError("Run seed_demo first; the demo FPO location is missing.")

        today = timezone.localdate()
        plans_created = 0
        for farmer in farmers:
            farm = farmer.farms.order_by("created_at").first()
            if farm is None:
                continue
            plan = CropPlan.objects.filter(
                farmer=farmer, crop_code=onion.code, is_demo_data=True
            ).first()
            if plan is None:
                CropPlan.objects.create(
                    farmer=farmer,
                    farm=farm,
                    crop_code=onion.code,
                    name="Demo onion season",
                    sowing_date=today - timedelta(days=45),
                    harvest_date=today + timedelta(days=45),
                    status=CropPlan.ACTIVE,
                    source=CropPlan.FARMER,
                    is_demo_data=True,
                )
                plans_created += 1

        requirements_created = 0
        for buyer in buyers:
            if ProcurementRequirement.objects.filter(
                buyer=buyer, is_demo_data=True
            ).exists():
                continue
            ProcurementRequirement.objects.create(
                buyer=buyer,
                crop=onion,
                quantity=Decimal("25.000"),
                unit=onion_unit(),
                max_price_per_unit=Decimal("1900.00"),
                min_grade="C",
                needed_by=today + timedelta(days=30),
                location=fpo.location,
                radius_km=100,
                is_demo_data=True,
            )
            requirements_created += 1

        transactions_created = 0
        for index, farmer_username in enumerate(("demo_farmer_1", "demo_farmer_2"), start=1):
            farmer_user = User.objects.filter(
                username=farmer_username, is_demo_data=True, is_active=True
            ).first()
            buyer = next((b for b in buyers if b.username == f"demo_buyer_{index}"), None)
            if farmer_user is None or buyer is None:
                continue
            listing = (
                Listing.objects.filter(
                    farmer__user=farmer_user,
                    is_demo_data=True,
                    status=Listing.OPEN,
                    committed_quantity__lt=__import__("django.db.models", fromlist=["F"]).F("quantity"),
                )
                .order_by("created_at")
                .first()
            )
            if listing is None or listing.available_quantity <= 0:
                continue
            existing = Offer.objects.filter(
                listing=listing, buyer=buyer, is_demo_data=True
            ).first()
            if existing is not None:
                continue

            quantity = min(Decimal("1.000"), listing.available_quantity)
            offer = services.open_offer(
                buyer, listing.pk, quantity, listing.price_per_unit, "Demo sample purchase"
            )
            Offer.objects.filter(pk=offer.pk).update(is_demo_data=True)
            OfferRevision.objects.filter(offer=offer).update(is_demo_data=True)

            order = services.accept_offer(offer.pk, farmer_user)
            order.is_demo_data = True
            order.save(update_fields=["is_demo_data", "updated_at"])
            OrderLine.objects.filter(order=order).update(is_demo_data=True)
            OrderEvent.objects.filter(order=order).update(is_demo_data=True)

            services.transition(order.pk, "confirm", farmer_user)
            OrderEvent.objects.filter(order=order).update(is_demo_data=True)

            amount = (order.total_amount / Decimal("2")).quantize(Decimal("0.01"))
            if amount > 0:
                payment = services.declare_payment(order.pk, buyer, amount, "upi")
                payment.is_demo_data = True
                payment.save(update_fields=["is_demo_data", "updated_at"])
                payment.payable.is_demo_data = True
                payment.payable.save(update_fields=["is_demo_data", "updated_at"])
                services.acknowledge_payment(payment.pk, farmer_user)
            transactions_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                "seed_demo_enrichment: "
                f"{plans_created} crop plans, {requirements_created} buyer requirements, "
                f"{transactions_created} sample transactions created."
            )
        )


def onion_unit():
    from core.models import Unit

    return Unit.objects.get(code="quintal")
