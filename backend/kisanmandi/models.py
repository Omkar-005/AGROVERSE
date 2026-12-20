"""kisanmandi: farmer-buyer marketplace.

Money is DECIMAL(12,2), quantities DECIMAL(12,3) with a unit FK. Never floats.

Invariants enforced in PostgreSQL (constraints below; tests/test_invariants_kisanmandi.py):
  1. A listing can never be committed beyond its quantity: CHECK (committed_quantity <= quantity).
     Available quantity is derived (quantity - committed_quantity), never stored.
  3. A listing can never be contributed to two open sale lots: unique partial index on
     SaleLotContribution(listing) WHERE lot_open.
"""

from decimal import Decimal

from django.contrib.gis.db import models as gis
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Mod
from django.db.models.lookups import Exact

from core.models import FPO, BaseModel, Farm, FarmerProfile, Unit, User, private_storage


class Crop(BaseModel):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=80)

    def __str__(self):
        return self.code


GRADES = [("A", "Grade A"), ("B", "Grade B"), ("C", "Grade C")]


class BuyerProfile(BaseModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="buyer_profile")
    business_name = models.CharField(max_length=160, blank=True)
    district = models.CharField(max_length=100, blank=True)
    location = gis.PointField(geography=True, srid=4326, null=True, blank=True)


class Listing(BaseModel):
    DRAFT, OPEN, CLOSED = "draft", "open", "closed"
    STATUSES = [(DRAFT, "Draft"), (OPEN, "Open"), (CLOSED, "Closed")]

    farmer = models.ForeignKey(FarmerProfile, on_delete=models.CASCADE, related_name="listings")
    farm = models.ForeignKey(Farm, on_delete=models.SET_NULL, null=True, blank=True)
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT)
    grade = models.CharField(max_length=1, choices=GRADES, default="B")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    committed_quantity = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0"))
    price_per_unit = models.DecimalField(max_digits=12, decimal_places=2)
    available_from = models.DateField()
    harvest_date = models.DateField(null=True, blank=True)
    location = gis.PointField(geography=True, srid=4326)
    # Place name shown to buyers instead of coordinates ("Village, Taluka, District").
    location_name = models.CharField(max_length=160, blank=True, default="")
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="listing_quantity_positive"),
            models.CheckConstraint(
                condition=Q(committed_quantity__gte=0), name="listing_committed_nonneg"
            ),
            # INVARIANT 1: never committed beyond quantity, whatever the application does.
            models.CheckConstraint(
                condition=Q(committed_quantity__lte=F("quantity")),
                name="listing_committed_lte_quantity",
            ),
            models.CheckConstraint(condition=Q(price_per_unit__gte=0), name="listing_price_nonneg"),
        ]
        indexes = [models.Index(fields=["crop", "status"])]

    @property
    def available_quantity(self) -> Decimal:
        return self.quantity - self.committed_quantity


class ListingPhoto(BaseModel):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="photos")
    image = models.FileField(storage=private_storage, upload_to="listing_photos/%Y/%m/")
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)


class ProcurementRequirement(BaseModel):
    OPEN, FULFILLED, CANCELLED = "open", "fulfilled", "cancelled"
    STATUSES = [(OPEN, "Open"), (FULFILLED, "Fulfilled"), (CANCELLED, "Cancelled")]

    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="requirements")
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    max_price_per_unit = models.DecimalField(max_digits=12, decimal_places=2)
    min_grade = models.CharField(max_length=1, choices=GRADES, default="C")
    needed_by = models.DateField()
    location = gis.PointField(geography=True, srid=4326)
    radius_km = models.PositiveIntegerField(default=100)
    status = models.CharField(max_length=10, choices=STATUSES, default=OPEN)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="requirement_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(max_price_per_unit__gte=0), name="requirement_price_nonneg"
            ),
        ]


class Offer(BaseModel):
    """A negotiation on one listing. Revisions alternate buyer, seller, buyer, ..."""

    OPEN, ACCEPTED, REJECTED, WITHDRAWN = "open", "accepted", "rejected", "withdrawn"
    STATUSES = [
        (OPEN, "Open"),
        (ACCEPTED, "Accepted"),
        (REJECTED, "Rejected"),
        (WITHDRAWN, "Withdrawn"),
    ]

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="offers")
    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="offers")
    status = models.CharField(max_length=10, choices=STATUSES, default=OPEN)

    class Meta:
        constraints = [
            # One live negotiation per buyer per listing.
            models.UniqueConstraint(
                fields=["listing", "buyer"],
                condition=Q(status="open"),
                name="offer_one_open_per_buyer_listing",
            )
        ]


class OfferRevision(BaseModel):
    BUYER, SELLER = "buyer", "seller"

    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="revisions")
    round = models.PositiveSmallIntegerField()  # 1 = the buyer's opening offer
    by = models.CharField(max_length=6, choices=[(BUYER, "Buyer"), (SELLER, "Seller")])
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    price_per_unit = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["round"]
        constraints = [
            models.UniqueConstraint(fields=["offer", "round"], name="revision_unique_round"),
            # Alternation is a database rule: odd rounds are the buyer's, even rounds the seller's.
            models.CheckConstraint(
                condition=Q(round__gte=1)
                & (
                    (Exact(Mod(F("round"), 2), 1) & Q(by="buyer"))
                    | (Exact(Mod(F("round"), 2), 0) & Q(by="seller"))
                ),
                name="revision_alternates_buyer_seller",
            ),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="revision_quantity_positive"),
            models.CheckConstraint(
                condition=Q(price_per_unit__gte=0), name="revision_price_nonneg"
            ),
        ]


class SaleLot(BaseModel):
    """An FPO aggregates several farmers' listings into one lot a buyer can purchase."""

    OPEN, CLOSED, ORDERED, CANCELLED = "open", "closed", "ordered", "cancelled"
    STATUSES = [(OPEN, "Open"), (CLOSED, "Closed"), (ORDERED, "Ordered"), (CANCELLED, "Cancelled")]

    fpo = models.ForeignKey(FPO, on_delete=models.CASCADE, related_name="sale_lots")
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    price_per_unit = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUSES, default=OPEN)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(price_per_unit__gte=0), name="lot_price_nonneg")
        ]


class SaleLotContribution(BaseModel):
    lot = models.ForeignKey(SaleLot, on_delete=models.CASCADE, related_name="contributions")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="contributions")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    # Denormalised from lot.status so the database can enforce invariant 3 with a partial index.
    # Cleared in the same transaction that closes, cancels or orders the lot.
    lot_open = models.BooleanField(default=True)

    class Meta:
        constraints = [
            # INVARIANT 3: a listing is in at most one open sale lot.
            models.UniqueConstraint(
                fields=["listing"], condition=Q(lot_open=True), name="contribution_one_open_lot"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="contribution_quantity_positive"
            ),
        ]


class Order(BaseModel):
    PENDING, CONFIRMED, DISPATCHED, DELIVERED, COMPLETED, CANCELLED = (
        "pending", "confirmed", "dispatched", "delivered", "completed", "cancelled",
    )  # fmt: skip
    STATUSES = [
        (s, s.title()) for s in (PENDING, CONFIRMED, DISPATCHED, DELIVERED, COMPLETED, CANCELLED)
    ]

    buyer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="orders")
    sale_lot = models.ForeignKey(SaleLot, on_delete=models.PROTECT, null=True, blank=True)
    offer = models.OneToOneField(Offer, on_delete=models.PROTECT, null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    # The shared instalment ledger header, created when the first payment is declared.
    payable = models.OneToOneField(
        "core.Payable", on_delete=models.PROTECT, null=True, blank=True, related_name="order"
    )
    # Advance the buyer pays the farmer directly. The farmer picks the percentage (0-50) when
    # confirming; the server computes the amount once, in DECIMAL, and stores both.
    advance_percent = models.PositiveSmallIntegerField(default=0)
    advance_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    advance_received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="order_total_nonneg"),
            models.CheckConstraint(
                condition=Q(advance_percent__gte=0, advance_percent__lte=50),
                name="order_advance_percent_0_50",
            ),
            models.CheckConstraint(
                condition=Q(advance_amount__gte=0), name="order_advance_amount_nonneg"
            ),
            models.CheckConstraint(
                condition=Q(advance_received_at__isnull=True) | Q(advance_amount__gt=0),
                name="order_advance_received_needs_amount",
            ),
        ]


class OrderLine(BaseModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="order_lines")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    price_per_unit = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    # True while this line's quantity is counted in listing.committed_quantity.
    committed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="orderline_quantity_positive"),
            models.CheckConstraint(
                condition=Q(price_per_unit__gte=0), name="orderline_price_nonneg"
            ),
        ]


class OrderEvent(BaseModel):
    """Append-only history that drives the order timeline."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    action = models.CharField(max_length=20)
    from_status = models.CharField(max_length=10, blank=True)
    to_status = models.CharField(max_length=10)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)

    class Meta:
        ordering = ["created_at"]


class Delivery(BaseModel):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="delivery")
    transporter = models.CharField(max_length=120, blank=True)
    vehicle_number = models.CharField(max_length=30, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=300, blank=True)
