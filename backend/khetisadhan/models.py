"""khetisadhan: shared machinery and storage.

Invariant 2 (enforced in PostgreSQL): a resource never holds two confirmed bookings over
overlapping times. EXCLUDE USING gist (resource WITH =, tstzrange(starts_at, ends_at) WITH &&)
WHERE status = 'confirmed' AND exclusive. Needs the btree_gist extension (created in core's first
migration). Ranges are half-open [start, end), so back-to-back bookings are fine.

`exclusive` is False only for storage bookings, which share a room and are limited by capacity
instead (checked under a row lock on the resource: see services.approve_booking).
"""

from django.contrib.gis.db import models as gis
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import F, Func, Q

from core.models import BaseModel, Unit, User


class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class ResourceCategory(BaseModel):
    MACHINERY, STORAGE, LABOUR = "machinery", "storage", "labour"
    KINDS = [(MACHINERY, "Machinery"), (STORAGE, "Storage"), (LABOUR, "Labour")]

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=KINDS)

    def __str__(self):
        return self.code


class Resource(BaseModel):
    HOUR, DAY, HEAD_DAY = "hour", "day", "head_day"
    RATE_UNITS = [(HOUR, "per hour"), (DAY, "per day"), (HEAD_DAY, "per head per day")]

    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name="resources")
    category = models.ForeignKey(
        ResourceCategory, on_delete=models.PROTECT, related_name="resources"
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    location = gis.PointField(geography=True, srid=4326)
    district = models.CharField(max_length=100, blank=True)
    rate = models.DecimalField(max_digits=12, decimal_places=2)
    rate_unit = models.CharField(max_length=12, choices=RATE_UNITS, default=HOUR)
    # Storage only: total capacity, in `capacity_unit`.
    capacity_quantity = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    capacity_unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(rate__gte=0), name="resource_rate_nonneg"),
            models.CheckConstraint(
                condition=(
                    Q(capacity_quantity__isnull=True, capacity_unit__isnull=True)
                    | Q(capacity_quantity__gt=0, capacity_unit__isnull=False)
                ),
                name="resource_capacity_pair",
            ),
        ]

    def __str__(self):
        return self.name


class AvailabilityWindow(BaseModel):
    """A period the provider says the resource can be booked. No windows = always bookable."""

    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="windows")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    class Meta:
        ordering = ["starts_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="window_ends_after_start"
            ),
        ]


class Booking(BaseModel):
    REQUESTED, CONFIRMED, REJECTED, CANCELLED, COMPLETED = (
        "requested", "confirmed", "rejected", "cancelled", "completed",
    )  # fmt: skip
    STATUSES = [(s, s.title()) for s in (REQUESTED, CONFIRMED, REJECTED, CANCELLED, COMPLETED)]

    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="bookings")
    requester = models.ForeignKey(User, on_delete=models.PROTECT, related_name="resource_bookings")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    quantity = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    exclusive = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=REQUESTED)
    note = models.CharField(max_length=300, blank=True)
    total_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)
    # Set by another module (via services.flag_for_reconfirmation) when what this booking was made
    # for has moved, e.g. a harvest date. The times and status are never changed by that: the
    # provider reconfirms, or either side cancels.
    needs_reconfirmation = models.BooleanField(default=False)
    reconfirmation_reason = models.CharField(max_length=60, blank=True)
    # What the price was computed on: whole billing units (days or hours), rounded UP at request
    # time and kept so the total is checkable arithmetic: rate x units (x heads).
    billed_units = models.PositiveIntegerField(null=True, blank=True)
    billing_unit = models.CharField(max_length=5, blank=True)
    payable = models.OneToOneField(
        "core.Payable", on_delete=models.PROTECT, null=True, blank=True, related_name="booking"
    )

    class Meta:
        indexes = [models.Index(fields=["resource", "status", "starts_at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="booking_ends_after_start"
            ),
            models.CheckConstraint(
                condition=Q(quantity__isnull=True) | Q(quantity__gt=0),
                name="booking_quantity_positive",
            ),
            # INVARIANT 2: never two confirmed exclusive bookings on one resource at once.
            ExclusionConstraint(
                name="booking_no_overlap_when_confirmed",
                expressions=[
                    ("resource", RangeOperators.EQUAL),
                    (TsTzRange("starts_at", "ends_at", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=Q(status="confirmed", exclusive=True),
            ),
        ]
